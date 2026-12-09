"""Avaliação manual e ajustes de pontuação (seções 9.3, 13.5 e 15).

O ledger ``lancamentos_pontos`` é **append-only**. Nenhum lançamento é alterado
ou apagado: uma reavaliação entra como lançamento de AJUSTE com a diferença.
Assim a soma continua certa, nada é contado duas vezes e o histórico sobrevive.

A regra de atraso usa sempre os ``dias_atraso`` gravados na resposta, da data
do envio. A data em que o gestor avalia não entra na conta (seção 9.3).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.tempo import agora_utc
from app.models.campanha import Campanha, Estacao
from app.models.enums import OrigemPonto, TipoQuestao
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Questao
from app.models.resposta import Resposta
from app.models.usuario import Usuario
from app.services.permissoes import garantir_participante
from app.services.pontuacao import aplicar_atraso


def garantir_que_nao_decide_sobre_si_mesmo(
    autor: Usuario, avaliado_id: int, o_que: str
) -> None:
    """Ninguém decide sobre a própria participação (seção 26, regra 22).

    Perfis de gestão não participam mais da jornada, então isto só seria
    alcançado por respostas antigas de quem foi promovido. A barreira fica
    como defesa: vale para nota, reavaliação, ajuste — inclusive negativo — e
    para a situação da própria sugestão.
    """
    if autor.id == avaliado_id:
        raise SemPermissao(
            f"Você não pode {o_que} em causa própria. "
            "Peça a outro gestor da campanha ou a um administrador."
        )


@dataclass(frozen=True, slots=True)
class EfeitoNoLedger:
    """O que a operação produziu no ledger."""

    pontos_antes: Decimal
    pontos_depois: Decimal
    delta: Decimal
    lancamento: LancamentoPonto | None

    @property
    def houve_mudanca(self) -> bool:
        return self.delta != 0


# --------------------------------------------------------------------------
# Ledger
# --------------------------------------------------------------------------
def lancamento_da_resposta(
    db: Session, campanha_id: int, usuario_id: int, resposta_id: int
) -> LancamentoPonto | None:
    return db.scalar(
        select(LancamentoPonto).where(
            LancamentoPonto.campanha_id == campanha_id,
            LancamentoPonto.usuario_id == usuario_id,
            LancamentoPonto.origem == OrigemPonto.QUESTAO,
            LancamentoPonto.referencia_id == resposta_id,
        )
    )


def saldo_da_resposta(
    db: Session, campanha_id: int, usuario_id: int, resposta_id: int
) -> Decimal:
    """Quanto esta resposta vale hoje, somando lançamento e ajustes.

    Precisa somar **tudo** que aponta para a resposta: considerar apenas o
    lançamento original faria cada reavaliação recomeçar do valor inicial e
    inflar o saldo a cada revisão.
    """
    total = db.scalar(
        select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
            LancamentoPonto.campanha_id == campanha_id,
            LancamentoPonto.usuario_id == usuario_id,
            LancamentoPonto.resposta_id == resposta_id,
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def sincronizar_pontos_da_resposta(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    resposta: Resposta,
    autor: Usuario,
    motivo: str,
) -> EfeitoNoLedger:
    """Faz o ledger refletir ``resposta.pontuacao_final``.

    Primeira pontuação cria o lançamento de origem QUESTAO. Uma mudança
    posterior **não** mexe nele: entra um AJUSTE com a diferença, positiva ou
    negativa (seção 13.5).
    """
    existente = lancamento_da_resposta(db, campanha.id, usuario.id, resposta.id)
    antes = saldo_da_resposta(db, campanha.id, usuario.id, resposta.id)
    depois = resposta.pontuacao_final
    delta = (depois - antes).quantize(Decimal("0.01"))

    if delta == 0:
        return EfeitoNoLedger(antes, depois, delta, None)

    if existente is None:
        lancamento = LancamentoPonto(
            campanha_id=campanha.id,
            usuario_id=usuario.id,
            origem=OrigemPonto.QUESTAO,
            referencia_id=resposta.id,
            pontos=depois,
            descricao=motivo,
            resposta_id=resposta.id,
            estacao_id=resposta.estacao_id,
            criado_por_id=autor.id,
            criado_em=agora_utc(),
        )
    else:
        lancamento = LancamentoPonto(
            campanha_id=campanha.id,
            usuario_id=usuario.id,
            origem=OrigemPonto.AJUSTE,
            referencia_id=resposta.id,
            pontos=delta,
            descricao=f"Ajuste: {motivo}",
            observacao=f"De {antes} para {depois} pontos.",
            resposta_id=resposta.id,
            estacao_id=resposta.estacao_id,
            criado_por_id=autor.id,
            criado_em=agora_utc(),
        )

    db.add(lancamento)
    db.flush()
    return EfeitoNoLedger(antes, depois, delta, lancamento)


def lancar_ajuste(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    autor: Usuario,
    pontos: Decimal,
    motivo: str,
) -> LancamentoPonto:
    """Ajuste administrativo avulso, sempre com motivo registrado."""
    garantir_que_nao_decide_sobre_si_mesmo(autor, usuario.id, "lançar ajuste")
    garantir_participante(usuario, "lançar pontos", campanha)
    if pontos == 0:
        raise Conflito("Informe uma quantidade de pontos diferente de zero.")
    if not motivo.strip():
        raise Conflito("Descreva o motivo do ajuste.")

    lancamento = LancamentoPonto(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        origem=OrigemPonto.AJUSTE,
        referencia_id=None,
        pontos=pontos.quantize(Decimal("0.01")),
        descricao="Ajuste administrativo",
        observacao=motivo.strip(),
        criado_por_id=autor.id,
        criado_em=agora_utc(),
    )
    db.add(lancamento)
    db.flush()
    return lancamento


# --------------------------------------------------------------------------
# Avaliação de respostas descritivas
# --------------------------------------------------------------------------
def respostas_pendentes(db: Session, campanha_id: int) -> list[Resposta]:
    """Respostas descritivas aguardando nota do gestor."""
    return list(
        db.scalars(
            select(Resposta)
            .where(
                Resposta.campanha_id == campanha_id,
                Resposta.avaliacao_pendente.is_(True),
            )
            .order_by(Resposta.enviado_em)
        )
    )


def obter_resposta(db: Session, campanha: Campanha, resposta_id: int) -> Resposta:
    resposta = db.get(Resposta, resposta_id)
    if resposta is None or resposta.campanha_id != campanha.id:
        raise NaoEncontrado("Resposta não encontrada nesta campanha.")
    return resposta


def avaliar_resposta(
    db: Session,
    *,
    campanha: Campanha,
    resposta: Resposta,
    autor: Usuario,
    nota: Decimal,
    feedback: str | None = None,
) -> EfeitoNoLedger:
    """Atribui nota a uma resposta descritiva e acerta o ledger.

    A nota é a pontuação **bruta**. A redução por atraso usa os dias já
    gravados na resposta: avaliar tarde não penaliza o participante de novo
    (seção 9.3).
    """
    garantir_que_nao_decide_sobre_si_mesmo(autor, resposta.usuario_id, "avaliar esta resposta")
    respondente = db.get(Usuario, resposta.usuario_id)
    if respondente is not None:
        garantir_participante(respondente, "avaliar esta resposta", campanha)

    questao = db.get(Questao, resposta.questao_id)
    if questao is None:
        raise NaoEncontrado("Pergunta da resposta não encontrada.")
    if questao.tipo is not TipoQuestao.DESCRITIVA:
        raise Conflito("Apenas respostas descritivas recebem avaliação manual.")

    if nota < 0:
        raise Conflito("A nota não pode ser negativa.")
    if nota > resposta.pontuacao_maxima:
        raise Conflito(
            f"A nota máxima desta pergunta é {resposta.pontuacao_maxima} pontos."
        )

    calculo = aplicar_atraso(nota, resposta.dias_atraso, resposta.politica_atraso)

    resposta.pontuacao_bruta = calculo.pontuacao_bruta
    resposta.pontuacao_final = calculo.pontuacao_final
    resposta.fator_reducao = calculo.fator_reducao
    resposta.avaliacao_pendente = False
    resposta.avaliado_por_id = autor.id
    resposta.avaliado_em = agora_utc()
    resposta.feedback_avaliador = feedback

    usuario = db.get(Usuario, resposta.usuario_id)
    if usuario is None:
        raise NaoEncontrado("Participante da resposta não encontrado.")

    estacao = db.get(Estacao, resposta.estacao_id) if resposta.estacao_id else None
    descricao = f"{estacao.nome} — {questao.titulo}" if estacao else questao.titulo

    efeito = sincronizar_pontos_da_resposta(
        db,
        campanha=campanha,
        usuario=usuario,
        resposta=resposta,
        autor=autor,
        motivo=descricao,
    )
    db.flush()
    return efeito


# --------------------------------------------------------------------------
# Extrato
# --------------------------------------------------------------------------
def total_confirmado(
    db: Session, campanha_id: int, usuario_id: int, *, com_ocultos: bool = False
) -> Decimal:
    """Soma do ledger. Para o participante (padrão), sem os pontos das
    estações com resultado só depois do fechamento; a gestão passa
    ``com_ocultos=True``."""
    from app.services import resultado_oculto

    ocultas = set() if com_ocultos else resultado_oculto.estacoes_ocultas(db, campanha_id)
    total = db.scalar(
        select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
            LancamentoPonto.campanha_id == campanha_id,
            LancamentoPonto.usuario_id == usuario_id,
            resultado_oculto.condicao_lancamento(ocultas),
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def pontos_perdidos_por_atraso(db: Session, campanha_id: int, usuario_id: int) -> Decimal:
    """Quanto a regra de atraso tirou das respostas já pontuadas."""
    total = db.scalar(
        select(
            func.coalesce(
                func.sum(Resposta.pontuacao_bruta - Resposta.pontuacao_final), 0
            )
        ).where(
            Resposta.campanha_id == campanha_id,
            Resposta.usuario_id == usuario_id,
            Resposta.avaliacao_pendente.is_(False),
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def pendencias_do_participante(
    db: Session, campanha_id: int, usuario_id: int
) -> tuple[int, Decimal]:
    """Quantas respostas aguardam avaliação e quanto elas podem valer.

    O valor possível é informativo: pontos pendentes **não** entram no
    ranking (seção 14.6).
    """
    linha = db.execute(
        select(
            func.count(Resposta.id),
            func.coalesce(func.sum(Resposta.pontuacao_maxima), 0),
        ).where(
            Resposta.campanha_id == campanha_id,
            Resposta.usuario_id == usuario_id,
            Resposta.avaliacao_pendente.is_(True),
        )
    ).one()

    return int(linha[0] or 0), Decimal(str(linha[1] or 0)).quantize(Decimal("0.01"))


def extrato(
    db: Session, campanha_id: int, usuario_id: int, *, com_ocultos: bool = False
) -> list[LancamentoPonto]:
    from app.services import resultado_oculto

    ocultas = set() if com_ocultos else resultado_oculto.estacoes_ocultas(db, campanha_id)
    return list(
        db.scalars(
            select(LancamentoPonto)
            .where(
                LancamentoPonto.campanha_id == campanha_id,
                LancamentoPonto.usuario_id == usuario_id,
                resultado_oculto.condicao_lancamento(ocultas),
            )
            .order_by(LancamentoPonto.criado_em.desc(), LancamentoPonto.id.desc())
        )
    )
