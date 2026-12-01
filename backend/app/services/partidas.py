"""Partida única por estação (dossiê SDQ26, regras 6 e seção 4).

* Cada participante tem no máximo uma partida por estação — garantido pela
  restrição única da tabela, não só pela tela.
* Começar a partida é o que conta como "estação iniciada": é o critério dos
  brindes do dia e do desempate por estações concluídas.
* Atualizar a página não cria outra partida: volta para a mesma, do ponto em
  que parou.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models.campanha import Campanha, Estacao
from app.models.enums import AtitudeEstacao, StatusConteudo
from app.models.partida import Partida
from app.models.questao import Questao
from app.models.resposta import Resposta
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario

MOTIVO_CONCLUIDA = "concluida"
MOTIVO_ABANDONADA = "abandonada"


def obter(db: Session, campanha_id: int, usuario_id: int, estacao_id: int) -> Partida | None:
    return db.scalar(
        select(Partida).where(
            Partida.campanha_id == campanha_id,
            Partida.usuario_id == usuario_id,
            Partida.estacao_id == estacao_id,
        )
    )


def comecar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    estacao: Estacao,
    questao_id: int | None = None,
    estado: dict | None = None,
    agora: datetime | None = None,
) -> tuple[Partida, bool]:
    """Começa a partida, ou devolve a que já existe (e diz se é nova).

    Dois cliques ao mesmo tempo não criam duas partidas: a segunda inserção
    esbarra na restrição única e devolve a primeira.
    """
    existente = obter(db, campanha.id, usuario.id, estacao.id)
    if existente is not None:
        return existente, False

    instante = agora or agora_utc()
    partida = Partida(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        estacao_id=estacao.id,
        questao_id=questao_id,
        iniciada_em=instante,
        atualizada_em=instante,
        estado=estado or {},
        eventos=[],
    )
    try:
        with db.begin_nested():
            db.add(partida)
            db.flush()
    except IntegrityError:
        concorrente = obter(db, campanha.id, usuario.id, estacao.id)
        if concorrente is None:  # pragma: no cover - violação de outra restrição
            raise
        return concorrente, False
    return partida, True


def encerrar(partida: Partida, motivo: str, agora: datetime | None = None) -> None:
    if partida.encerrada_em is not None:
        return
    instante = agora or agora_utc()
    partida.encerrada_em = instante
    partida.atualizada_em = instante
    partida.motivo_fim = motivo


def inicios(
    db: Session, campanha_id: int, estacao_ids: set[int] | None = None
) -> dict[tuple[int, int], datetime]:
    """Quando cada (participante, estação) passou a contar como iniciada.

    Em regra é o começo da partida. Na Melhoria em Cadeia as duas partes são
    obrigatórias, então ela só conta com as duas: o jogo começado (ou uma
    resposta, se a estação não for jogo) e a Ideia que Vale enviada. A partida
    sozinha não basta, porque mandar a ideia também a abre. Sem pergunta
    obrigatória publicada, a ideia é a única parte. A hora é a da
    segunda parte; quando a ideia veio antes do jogo, a partida não guarda a
    hora do jogo e vale a da ideia.
    """
    consulta = select(
        Partida.usuario_id, Partida.estacao_id, Partida.iniciada_em, Partida.questao_id
    ).where(Partida.campanha_id == campanha_id)
    if estacao_ids is not None:
        consulta = consulta.where(Partida.estacao_id.in_(estacao_ids or {0}))
    linhas = db.execute(consulta).all()

    melhoria = set(
        db.scalars(
            select(Estacao.id).where(
                Estacao.campanha_id == campanha_id,
                Estacao.atitude == AtitudeEstacao.MELHORAR,
            )
        )
    )
    ideias: dict[int, datetime] = {}
    respondeu: set[tuple[int, int]] = set()
    # Estação de melhoria sem pergunta obrigatória: a ideia é a única parte.
    com_parte_1: set[int] = set()
    if melhoria and any(estacao_id in melhoria for _, estacao_id, _, _ in linhas):
        com_parte_1 = set(
            db.scalars(
                select(Questao.estacao_id)
                .where(
                    Questao.estacao_id.in_(melhoria),
                    Questao.status == StatusConteudo.PUBLICADA,
                    Questao.obrigatoria.is_(True),
                )
                .distinct()
            )
        )
        ideias = dict(
            db.execute(
                select(Sugestao.usuario_id, func.min(Sugestao.enviado_em))
                .where(Sugestao.campanha_id == campanha_id)
                .group_by(Sugestao.usuario_id)
            ).all()
        )
        respondeu = set(
            db.execute(
                select(Resposta.usuario_id, Resposta.estacao_id)
                .where(Resposta.campanha_id == campanha_id, Resposta.estacao_id.in_(melhoria))
                .distinct()
            ).all()
        )

    resultado: dict[tuple[int, int], datetime] = {}
    for usuario_id, estacao_id, iniciada_em, questao_id in linhas:
        quando = iniciada_em
        if estacao_id in melhoria:
            ideia = ideias.get(usuario_id)
            jogo = (
                estacao_id not in com_parte_1
                or questao_id is not None
                or (usuario_id, estacao_id) in respondeu
            )
            if ideia is None or not jogo:
                continue
            quando = max(iniciada_em, ideia)
        resultado[(usuario_id, estacao_id)] = quando
    return resultado


def estacoes_iniciadas(db: Session, campanha_id: int) -> set[tuple[int, int]]:
    """Pares (participante, estação) que contam como iniciados (ver ``inicios``)."""
    return set(inicios(db, campanha_id))
