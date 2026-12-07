"""Sugestões de melhoria e sua avaliação pelo gestor SGQ (seções 12 e 13).

Dois pontos definem este módulo:

* **Quem decide o valor de uma sugestão é o gestor.** Não há nota automática,
  nem classificação por inteligência artificial (seção 13.3).
* A mesma regra de atraso das respostas vale aqui, mas a pontuação de origem é
  a nota que o gestor atribui, não um gabarito (seção 9.4).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.core.tempo import agora_utc, data_local, hoje_local
from app.models.campanha import Campanha, Estacao
from app.models.enums import (
    AtitudeEstacao,
    OrigemPonto,
    StatusCampanha,
    StatusSugestao,
    TipoNotificacao,
)
from app.models.pontuacao import LancamentoPonto
from app.models.sugestao import (
    BENEFICIOS_ANTERIORES,
    BENEFICIOS_PADRAO,
    AvaliacaoSugestao,
    Sugestao,
)
from app.models.usuario import Usuario
from app.services import calendario, conquistas, notificacoes
from app.services.avaliacao import garantir_que_nao_decide_sobre_si_mesmo
from app.services.permissoes import garantir_participante
from app.services.pontuacao import aplicar_atraso
from app.services.respostas import obter_desafio

MIN_CARACTERES_DESCRICAO = 10
MAX_CARACTERES_DESCRICAO = 4000

# Rótulos dos benefícios previstos na estação 6 (seção 12). Ficam aqui, e não
# na camada da API, porque relatórios e exportações também precisam deles.
ROTULO_BENEFICIO = {
    "QUALIDADE": "Qualidade",
    "SEGURANCA": "Segurança",
    "MENOS_TEMPO": "Menos tempo",
    "MENOS_CUSTO": "Menos custo",
    "ORGANIZACAO": "Organização",
    "SATISFACAO_CLIENTE": "Satisfação do cliente",
    "EVITAR_ERROS": "Evitar erros",
    "REDUZIR_RETRABALHO": "Reduzir retrabalho",
    "ECONOMIZAR_TEMPO": "Economizar tempo",
    "MELHORAR_RESULTADO": "Melhorar o resultado",
    "MELHORAR_EXPERIENCIA_CLIENTE": "Melhorar a experiência do cliente",
    "AUMENTAR_SEGURANCA": "Aumentar a segurança ou confiabilidade do processo",
}

# Status que o gestor pode atribuir sem avaliar com nota.
STATUS_SEM_NOTA = frozenset(
    {
        StatusSugestao.RECEBIDA,
        StatusSugestao.EM_ANALISE,
        StatusSugestao.APROVADA,
        StatusSugestao.IMPLEMENTADA,
    }
)


@dataclass(frozen=True, slots=True)
class EfeitoAvaliacao:
    pontos_antes: Decimal
    pontos_depois: Decimal
    delta: Decimal
    primeira_avaliacao: bool


# --------------------------------------------------------------------------
# Estação Melhorar
# --------------------------------------------------------------------------
def estacao_de_melhoria(db: Session, campanha_id: int) -> Estacao | None:
    """A estação cuja atividade é a sugestão (atitude MELHORAR)."""
    return db.scalar(
        select(Estacao).where(
            Estacao.campanha_id == campanha_id,
            Estacao.atitude == AtitudeEstacao.MELHORAR,
            Estacao.ativa.is_(True),
        )
    )


def prazo_encerrado(campanha: Campanha, hoje: date | None = None) -> bool:
    """Passou o último dia de envio de ideias (``Campanha.sugestoes_ate``)?

    O dia é o de Brasília e vale inteiro, até 23h59. Sem prazo definido, só
    valem as regras da estação (liberação, encerramento, atraso).
    """
    if campanha.sugestoes_ate is None:
        return False
    return (hoje or hoje_local()) > campanha.sugestoes_ate


def abertura_para_avaliadores(campanha: Campanha) -> date:
    """Primeiro dia em que o avaliador de ideias pode dar nota.

    O dia seguinte ao prazo das ideias: enquanto ainda dá para enviar, quem
    avalia também concorre e não pode ler as ideias dos colegas. Sem prazo
    definido, o dia seguinte ao fim da campanha.
    """
    ultimo_dia = campanha.sugestoes_ate or campanha.data_fim
    return ultimo_dia + timedelta(days=1)


def avaliacao_aberta_para_avaliadores(campanha: Campanha, hoje: date | None = None) -> bool:
    return (hoje or hoje_local()) >= abertura_para_avaliadores(campanha)


def exige_sugestao(estacao: Estacao) -> bool:
    """A estação MELHORAR só fecha quando a sugestão é enviada (seção 12)."""
    return estacao.atitude is AtitudeEstacao.MELHORAR


# --------------------------------------------------------------------------
# Envio
# --------------------------------------------------------------------------
def validar_beneficios(beneficios: list[str]) -> list[str]:
    """Ganhos marcados pela pessoa. Na Ideia que Vale, marcar é opcional."""
    limpos = [item.strip().upper() for item in beneficios if item and item.strip()]
    desconhecidos = [
        item for item in limpos if item not in BENEFICIOS_PADRAO + BENEFICIOS_ANTERIORES
    ]
    if desconhecidos:
        raise Conflito("Há benefício não reconhecido na sua seleção.")

    return sorted(set(limpos))


def ja_enviou(db: Session, campanha_id: int, usuario_id: int) -> bool:
    return bool(
        db.scalar(
            select(func.count(Sugestao.id)).where(
                Sugestao.campanha_id == campanha_id, Sugestao.usuario_id == usuario_id
            )
        )
    )


def enviar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    descricao: str,
    beneficios: list[str],
    onde: str | None = None,
    problema: str | None = None,
) -> Sugestao:
    """Registra uma sugestão de melhoria.

    O colaborador pode enviar mais de uma, mas só a **primeira** da campanha
    é pontuável: sem esse limite a pontuação por sugestões seria ilimitada e
    quebraria a equidade do ranking (seção 15).
    """
    if campanha.status is not StatusCampanha.PUBLICADA:
        raise Conflito("Esta campanha não está aberta para envios.")
    if prazo_encerrado(campanha):
        raise Conflito(
            f"O prazo para enviar ideias terminou em {campanha.sugestoes_ate:%d/%m/%Y}. "
            "Agora a equipe está avaliando as ideias."
        )

    texto = (descricao or "").strip()
    if len(texto) < MIN_CARACTERES_DESCRICAO:
        raise Conflito(
            f"Descreva sua ideia com pelo menos {MIN_CARACTERES_DESCRICAO} caracteres."
        )
    if len(texto) > MAX_CARACTERES_DESCRICAO:
        raise Conflito("A descrição está longa demais.")

    escolhidos = validar_beneficios(beneficios)

    agora = agora_utc()
    if data_local(agora) > campanha.data_fim:
        raise Conflito("A campanha terminou: o envio de ideias está encerrado.")

    estacao = estacao_de_melhoria(db, campanha.id)
    liberado_em = None
    atraso = 0

    # A ideia vale a qualquer momento da campanha (decisão do cliente,
    # 07/12/2026), mesmo com a estação Melhorar ainda fechada. Só com a estação
    # aberta ela tem referência de atraso; antes disso fica sem (liberado_em
    # nulo), e quem chama não mexe na partida nem no progresso da estação.
    desafio = obter_desafio(db, estacao.id) if estacao is not None else None
    if desafio is not None:
        estado = calendario.estado(desafio, campanha, agora)
        if estado.liberado:
            if not estado.aceita_resposta:
                raise Conflito("O prazo de envio de ideias foi encerrado.")
            # Referência do atraso, como nas respostas (ver calendario.prazo_desde).
            liberado_em = estado.prazo_desde or estado.liberado_em
            atraso = estado.dias_atraso
    primeira = not ja_enviou(db, campanha.id, usuario.id)

    sugestao = Sugestao(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        estacao_id=estacao.id if estacao else None,
        descricao=texto,
        onde=" ".join((onde or "").split())[:200] or None,
        problema=(problema or "").strip()[:MAX_CARACTERES_DESCRICAO] or None,
        beneficios=escolhidos,
        enviado_em=agora,
        liberado_em=liberado_em,
        dias_atraso=atraso if liberado_em else 0,
        pontuavel=primeira,
        status=StatusSugestao.RECEBIDA,
    )
    db.add(sugestao)
    db.flush()
    return sugestao


def minhas(db: Session, campanha_id: int, usuario_id: int) -> list[Sugestao]:
    return list(
        db.scalars(
            select(Sugestao)
            .where(Sugestao.campanha_id == campanha_id, Sugestao.usuario_id == usuario_id)
            .order_by(Sugestao.enviado_em.desc())
        )
    )


# --------------------------------------------------------------------------
# Consulta pelo gestor
# --------------------------------------------------------------------------
def _de_participantes(campanha_id: int):
    """Só ideias de participantes: a do gestor no modo colaborador fica fora
    da lista, da contagem e da escolha das melhores."""
    from app.services.campanhas import ids_participantes

    return Sugestao.usuario_id.in_(ids_participantes(campanha_id))


def obter(db: Session, campanha: Campanha, sugestao_id: int) -> Sugestao:
    """Ideia para a gestão ler, avaliar ou escolher entre as melhores."""
    sugestao = db.scalar(
        select(Sugestao).where(
            Sugestao.id == sugestao_id,
            Sugestao.campanha_id == campanha.id,
            _de_participantes(campanha.id),
        )
    )
    if sugestao is None:
        raise NaoEncontrado("Ideia não encontrada nesta campanha.")
    return sugestao


def avaliacao_vigente(db: Session, sugestao_id: int) -> AvaliacaoSugestao | None:
    return db.scalar(
        select(AvaliacaoSugestao).where(
            AvaliacaoSugestao.sugestao_id == sugestao_id,
            AvaliacaoSugestao.vigente.is_(True),
        )
    )


def historico(db: Session, sugestao_id: int) -> list[AvaliacaoSugestao]:
    return list(
        db.scalars(
            select(AvaliacaoSugestao)
            .where(AvaliacaoSugestao.sugestao_id == sugestao_id)
            .order_by(AvaliacaoSugestao.criado_em)
        )
    )


# --------------------------------------------------------------------------
# Pontuação
# --------------------------------------------------------------------------
def saldo_da_sugestao(db: Session, campanha_id: int, usuario_id: int, sugestao_id: int) -> Decimal:
    """Soma de tudo que já foi lançado por causa desta sugestão.

    Precisa incluir os ajustes: considerar só o lançamento original faria cada
    reavaliação recomeçar do valor inicial e inflar o saldo.
    """
    total = db.scalar(
        select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
            LancamentoPonto.campanha_id == campanha_id,
            LancamentoPonto.usuario_id == usuario_id,
            LancamentoPonto.sugestao_id == sugestao_id,
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))


def _sincronizar_pontos(
    db: Session,
    *,
    campanha: Campanha,
    sugestao: Sugestao,
    autor: Usuario,
) -> EfeitoAvaliacao:
    """Faz o ledger refletir a pontuação final da sugestão."""
    original = db.scalar(
        select(LancamentoPonto).where(
            LancamentoPonto.campanha_id == campanha.id,
            LancamentoPonto.usuario_id == sugestao.usuario_id,
            LancamentoPonto.origem == OrigemPonto.SUGESTAO,
            LancamentoPonto.referencia_id == sugestao.id,
        )
    )
    antes = saldo_da_sugestao(db, campanha.id, sugestao.usuario_id, sugestao.id)
    depois = sugestao.pontuacao_final or Decimal("0.00")

    if not sugestao.pontuavel:
        depois = Decimal("0.00")

    delta = (depois - antes).quantize(Decimal("0.01"))
    if delta == 0:
        return EfeitoAvaliacao(antes, depois, delta, original is None)

    agora = agora_utc()
    if original is None:
        db.add(
            LancamentoPonto(
                campanha_id=campanha.id,
                usuario_id=sugestao.usuario_id,
                origem=OrigemPonto.SUGESTAO,
                referencia_id=sugestao.id,
                pontos=depois,
                descricao="Ideia de melhoria",
                sugestao_id=sugestao.id,
                estacao_id=sugestao.estacao_id,
                criado_por_id=autor.id,
                criado_em=agora,
            )
        )
    else:
        db.add(
            LancamentoPonto(
                campanha_id=campanha.id,
                usuario_id=sugestao.usuario_id,
                origem=OrigemPonto.AJUSTE,
                referencia_id=sugestao.id,
                pontos=delta,
                descricao="Ajuste: ideia de melhoria reavaliada",
                observacao=f"De {antes} para {depois} pontos.",
                sugestao_id=sugestao.id,
                estacao_id=sugestao.estacao_id,
                criado_por_id=autor.id,
                criado_em=agora,
            )
        )

    db.flush()
    return EfeitoAvaliacao(antes, depois, delta, original is None)


def avaliar(
    db: Session,
    *,
    campanha: Campanha,
    sugestao: Sugestao,
    autor: Usuario,
    nota: Decimal,
    justificativa: str | None,
    status: StatusSugestao,
    destaque: bool,
    observacao_interna: str | None = None,
    motivo_revisao: str | None = None,
) -> EfeitoAvaliacao:
    """Registra a avaliação do gestor e acerta o ledger.

    Cada avaliação vira uma linha nova em ``avaliacoes_sugestao``; a anterior
    deixa de ser vigente, mas continua gravada (seção 13.5). Os pontos só
    entram no ranking depois desta confirmação (seção 13.4).
    """
    garantir_que_nao_decide_sobre_si_mesmo(autor, sugestao.usuario_id, "avaliar esta ideia")
    proponente = db.get(Usuario, sugestao.usuario_id)
    if proponente is not None:
        garantir_participante(proponente, "avaliar esta ideia", campanha)

    teto = campanha.pontuacao_maxima_sugestao
    if nota < 0:
        raise Conflito("A nota não pode ser negativa.")
    if nota > teto:
        raise Conflito(f"A nota máxima configurada para esta campanha é {teto} pontos.")

    anterior = avaliacao_vigente(db, sugestao.id)
    if anterior is not None and not (motivo_revisao or "").strip():
        raise Conflito("Informe o motivo da revisão desta avaliação.")

    # A redução usa o atraso do envio, não a data da avaliação (seção 9.3).
    calculo = aplicar_atraso(nota, sugestao.dias_atraso, campanha.politica_atraso)

    if anterior is not None:
        anterior.vigente = False
        anterior.motivo_revisao = motivo_revisao

    db.add(
        AvaliacaoSugestao(
            sugestao_id=sugestao.id,
            avaliador_id=autor.id,
            nota_original=calculo.pontuacao_bruta,
            dias_atraso=sugestao.dias_atraso,
            fator_reducao=calculo.fator_reducao,
            pontuacao_final=calculo.pontuacao_final,
            justificativa=justificativa,
            status_atribuido=status,
            destaque=destaque,
            observacao_interna=observacao_interna,
            vigente=True,
            criado_em=agora_utc(),
        )
    )

    sugestao.nota_original = calculo.pontuacao_bruta
    sugestao.fator_reducao = calculo.fator_reducao
    sugestao.pontuacao_final = calculo.pontuacao_final
    sugestao.status = status
    sugestao.destaque = destaque
    sugestao.avaliado_em = agora_utc()

    efeito = _sincronizar_pontos(db, campanha=campanha, sugestao=sugestao, autor=autor)

    pontos_creditados = sugestao.pontuacao_final if sugestao.pontuavel else Decimal("0.00")
    notificacoes.criar(
        db,
        usuario_id=sugestao.usuario_id,
        campanha_id=campanha.id,
        tipo=TipoNotificacao.SUGESTAO_AVALIADA,
        titulo="Sua ideia foi avaliada",
        mensagem=(
            f"Você recebeu {pontos_creditados} ponto(s) pela sua ideia de melhoria."
            if pontos_creditados > 0
            else "Sua ideia de melhoria foi avaliada pela gestão da qualidade."
        ),
        link="/sugestoes",
    )

    autor_sugestao = db.get(Usuario, sugestao.usuario_id)
    if autor_sugestao is not None:
        # A medalha "Ideia em Destaque" depende do destaque recém-atribuído.
        conquistas.avaliar(db, campanha, autor_sugestao)

    db.flush()
    return efeito


def escolher_como_melhor(
    db: Session, *, campanha: Campanha, sugestao: Sugestao, autor: Usuario
) -> None:
    """Marca a ideia como uma das melhores (destaque), sem refazer a avaliação.

    Com teto de pontos, a ideia precisa ter nota antes: escolher a melhor é
    comparar ideias já avaliadas. Sem teto (ideia sem pontos), escolher basta.
    A medalha "Ideia em Destaque" é concedida aqui, como na avaliação.
    """
    garantir_que_nao_decide_sobre_si_mesmo(
        autor, sugestao.usuario_id, "escolher esta ideia"
    )
    if campanha.pontuacao_maxima_sugestao > 0 and sugestao.avaliado_em is None:
        raise Conflito("Dê a nota desta ideia antes de escolhê-la entre as melhores.")
    if sugestao.destaque:
        raise Conflito("Esta ideia já está entre as escolhidas.")

    sugestao.destaque = True
    if sugestao.status in (
        StatusSugestao.RECEBIDA,
        StatusSugestao.EM_ANALISE,
        StatusSugestao.AVALIADA,
        StatusSugestao.NAO_SELECIONADA,
    ):
        sugestao.status = StatusSugestao.SELECIONADA

    autor_sugestao = db.get(Usuario, sugestao.usuario_id)
    if autor_sugestao is not None:
        conquistas.avaliar(db, campanha, autor_sugestao)
    db.flush()


def mudar_status(
    db: Session, *, sugestao: Sugestao, status: StatusSugestao, autor: Usuario
) -> None:
    """Move a sugestão no fluxo sem atribuir nota (seção 13.2)."""
    garantir_que_nao_decide_sobre_si_mesmo(
        autor, sugestao.usuario_id, "mudar a situação desta ideia"
    )
    if status not in STATUS_SEM_NOTA:
        raise Conflito(
            "Este status depende de avaliação com nota. Use a tela de avaliação."
        )
    sugestao.status = status


def excluir(
    db: Session, *, campanha: Campanha, sugestao: Sugestao, autor: Usuario
) -> dict[str, object]:
    """Apaga a ideia de vez (só o Superadmin; pedido de 07/12/2026).

    Saem a ideia, as avaliações e os pontos que ela lançou. Se era a ideia que
    valia nota (a primeira da pessoa), a seguinte passa a valer, e a nota que
    ela já tinha volta ao ranking. A "Ideia em Destaque" sai se a pessoa não
    tiver outra escolhida. A partida e o progresso da estação ficam: a ideia é
    opcional e a estação concluída continua concluída.

    Devolve o que existia, para o Histórico Administrativo guardar.
    """
    from app.models.enums import CriterioConquista
    from app.services.recomecar_estacao import _retirar_medalhas_sem_criterio

    lancamentos = db.scalars(
        select(LancamentoPonto)
        .where(LancamentoPonto.sugestao_id == sugestao.id)
        .order_by(LancamentoPonto.id)
    ).all()
    registro: dict[str, object] = {
        "participante_id": sugestao.usuario_id,
        "enviado_em": sugestao.enviado_em.isoformat(),
        "onde": sugestao.onde,
        "problema": sugestao.problema,
        "descricao": sugestao.descricao,
        "beneficios": list(sugestao.beneficios or []),
        "status": sugestao.status.value,
        "destaque": sugestao.destaque,
        "pontuavel": sugestao.pontuavel,
        "nota": str(sugestao.nota_original) if sugestao.nota_original is not None else None,
        # O arquivo do anexo é apagado junto; fica só o registro de que havia.
        "anexo": sugestao.anexo_nome,
        "avaliacoes": len(historico(db, sugestao.id)),
        "lancamentos": [
            {"id": item.id, "origem": item.origem.value, "pontos": str(item.pontos)}
            for item in lancamentos
        ],
    }
    pontos_retirados = sum((item.pontos for item in lancamentos), Decimal("0"))

    usuario_id = sugestao.usuario_id
    era_pontuavel = sugestao.pontuavel
    if lancamentos:
        for item in lancamentos:
            db.delete(item)
    db.delete(sugestao)  # as avaliações vão junto (cascade)
    db.flush()

    if era_pontuavel:
        proxima = db.scalar(
            select(Sugestao)
            .where(Sugestao.campanha_id == campanha.id, Sugestao.usuario_id == usuario_id)
            .order_by(Sugestao.enviado_em, Sugestao.id)
            .limit(1)
        )
        if proxima is not None:
            proxima.pontuavel = True
            registro["passou_a_valer"] = proxima.id
            if proxima.avaliado_em is not None:
                _sincronizar_pontos(db, campanha=campanha, sugestao=proxima, autor=autor)

    medalhas, lancamentos_medalha = _retirar_medalhas_sem_criterio(
        db, campanha, usuario_id, so_criterios=(CriterioConquista.SUGESTAO_DESTAQUE,)
    )
    pontos_retirados += sum((item.pontos for item in lancamentos_medalha), Decimal("0"))
    registro["medalhas_retiradas"] = medalhas
    registro["pontos_retirados"] = str(pontos_retirados.quantize(Decimal("0.01")))
    db.flush()
    return registro


def contar_por_status(db: Session, campanha_id: int) -> dict[str, int]:
    linhas = db.execute(
        select(Sugestao.status, func.count(Sugestao.id))
        .where(Sugestao.campanha_id == campanha_id, _de_participantes(campanha_id))
        .group_by(Sugestao.status)
    ).all()
    return {status.value: quantidade for status, quantidade in linhas}
