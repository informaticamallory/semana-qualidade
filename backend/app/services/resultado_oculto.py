"""Resultado só depois do fechamento da estação (pedido de 09/12/2026).

Algumas pessoas passavam as respostas do Fato ou Achismo umas para as outras.
Numa estação marcada assim, durante o jogo a pessoa só responde e segue:
acerto, explicação e pontos aparecem quando o desafio fecha
(``DesafioDiario.encerrar_em``).

A marca fica na configuração das perguntas da estação
(``config.resultado_apos_encerrar``), sem coluna nova no banco: o comando
``python -m app.cli ocultar-resultado-ate-fechar`` liga numa campanha
publicada.

Enquanto a estação não fecha, os pontos dela ficam fora de tudo o que é
calculado a partir do ledger (ranking, telão, painel do participante,
passaporte, extrato): ver ``condicao_lancamento``. O ledger guarda os pontos
normalmente; só a soma espera. Sem ``encerrar_em``, espera até o fim da
campanha.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, or_, select, true
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.core.tempo import FUSO_LOCAL, agora_utc, data_local, garantir_utc
from app.models.campanha import Campanha, DesafioDiario, Estacao
from app.models.enums import AtitudeEstacao, StatusCampanha, StatusConteudo
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Questao

CHAVE = "resultado_apos_encerrar"
MENSAGEM = "Resposta registrada. O resultado e a explicação aparecem quando a estação fechar."


def estacoes_marcadas(db: Session, campanha_id: int) -> set[int]:
    """Estações com alguma pergunta marcada (poucas perguntas por campanha)."""
    return {
        estacao_id
        for estacao_id, config in db.execute(
            select(Questao.estacao_id, Questao.config).where(
                Questao.campanha_id == campanha_id, Questao.estacao_id.isnot(None)
            )
        ).all()
        if (config or {}).get(CHAVE)
    }


def libera_em(db: Session, estacao_id: int) -> datetime | None:
    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao_id))
    if desafio is None or desafio.encerrar_em is None:
        return None
    return garantir_utc(desafio.encerrar_em)


def _ainda_oculta(db: Session, campanha: Campanha, estacao_id: int, instante: datetime) -> bool:
    fim = libera_em(db, estacao_id)
    if fim is None:
        return data_local(instante) <= campanha.data_fim
    return instante < fim


def estacoes_ocultas(
    db: Session, campanha_id: int, agora: datetime | None = None
) -> set[int]:
    """Estações marcadas que ainda não fecharam."""
    marcadas = estacoes_marcadas(db, campanha_id)
    if not marcadas:
        return set()
    campanha = db.get(Campanha, campanha_id)
    if campanha is None:
        return set()
    instante = garantir_utc(agora) if agora is not None else agora_utc()
    return {
        estacao_id
        for estacao_id in marcadas
        if _ainda_oculta(db, campanha, estacao_id, instante)
    }


def esta_oculta(db: Session, campanha_id: int, estacao_id: int | None) -> bool:
    return estacao_id is not None and estacao_id in estacoes_ocultas(db, campanha_id)


def condicao_lancamento(ocultas: set[int]) -> ColumnElement[bool]:
    """Filtro do ledger: deixa de fora os pontos das estações ainda ocultas."""
    if not ocultas:
        return true()
    return or_(
        LancamentoPonto.estacao_id.is_(None),
        LancamentoPonto.estacao_id.notin_(ocultas),
    )


# --------------------------------------------------------------------------
# Ligar numa campanha (comando no servidor)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Marcacao:
    estacao: str
    perguntas: int
    embaralhadas_fase2: int
    encerrar_em: datetime | None
    encerrar_antes: datetime | None


def marcar(
    db: Session,
    campanha: Campanha,
    atitude: AtitudeEstacao,
    encerrar_em_local: datetime | None,
) -> Marcacao:
    """Liga o "resultado só depois do fechamento" numa estação.

    Também embaralha por pessoa as perguntas de comparação (a fase 2 do Fato
    ou Achismo; a fase 1 já vinha embaralhada) e, com ``encerrar_em_local``
    (horário de São Paulo), fecha a estação nesse instante **sem resposta
    atrasada**: depois de o gabarito aparecer, ninguém mais responde.
    """
    if campanha.status is StatusCampanha.ARQUIVADA:
        raise Conflito("Campanha arquivada não muda.")
    estacao = db.scalar(
        select(Estacao).where(Estacao.campanha_id == campanha.id, Estacao.atitude == atitude)
    )
    if estacao is None:
        raise NaoEncontrado("A campanha não tem estação desta atitude.")
    questoes = list(
        db.scalars(
            select(Questao).where(
                Questao.estacao_id == estacao.id, Questao.status != StatusConteudo.ARQUIVADA
            )
        )
    )
    if not questoes:
        raise NaoEncontrado("A estação não tem perguntas.")

    fase2 = 0
    for questao in questoes:
        config = dict(questao.config or {})
        config[CHAVE] = True
        if config.get("comparacao") and not config.get("grupo_embaralhar"):
            config["grupo_embaralhar"] = "fase2"
            fase2 += 1
        # Atribuir um dict novo: o SQLAlchemy não percebe mudança dentro do JSON.
        questao.config = config

    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    antes = garantir_utc(desafio.encerrar_em) if desafio and desafio.encerrar_em else None
    novo: datetime | None = antes
    if encerrar_em_local is not None:
        if desafio is None:
            raise Conflito("A estação não tem calendário: programe a liberação antes.")
        novo = encerrar_em_local.replace(tzinfo=FUSO_LOCAL).astimezone(UTC)
        if novo <= garantir_utc(desafio.liberar_em):
            raise Conflito("O fechamento precisa ser depois da liberação da estação.")
        desafio.encerrar_em = novo
        desafio.aceita_resposta_atrasada = False

    db.flush()
    return Marcacao(
        estacao=f"{estacao.ordem} · {estacao.nome}",
        perguntas=len(questoes),
        embaralhadas_fase2=fase2,
        encerrar_em=novo,
        encerrar_antes=antes,
    )
