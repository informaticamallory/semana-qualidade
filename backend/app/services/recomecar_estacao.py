"""Recomeçar a estação de um participante (gestão: Superadmin e Gestor).

A regra da campanha é a partida única: quem começa uma estação não joga de
novo. Na prática, já houve quem clicasse sem querer e perdesse a estação. Para
esses casos a gestão (Superadmin e Gestor da Qualidade, pedido de 07/12/2026)
pode devolver a estação ao participante, sempre com motivo.

O que sai é só a tentativa daquela estação: a partida, as respostas (com as
revisões e os rascunhos), os pontos lançados por elas, o progresso e o carimbo.
A Ideia que Vale fica: é um envio à parte, que a gestão pode já ter avaliado.

Antes de apagar, a tentativa inteira é devolvida para o chamador gravar no
Histórico Administrativo — o registro do que existia não se perde.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.models.campanha import Campanha, Estacao, Passaporte
from app.models.enums import CriterioConquista, OrigemPonto, StatusCampanha
from app.models.gamificacao import Conquista, ConquistaUsuario
from app.models.partida import Partida
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Questao
from app.models.resposta import (
    ProgressoEstacao,
    RascunhoResposta,
    Resposta,
    RespostaRevisao,
)
from app.models.usuario import LogAuditoria, Usuario
from app.services import calendario, campanhas, conquistas
from app.services.respostas import obter_desafio

# Ação do Histórico Administrativo gravada a cada recomeço (api/v1/recomecar).
ACAO_RECOMECO = "ESTACAO_RECOMECADA"


@dataclass
class TentativaNaEstacao:
    """O que o participante já fez numa estação, para a tela da gestão."""

    estacao_id: int
    ordem: int
    nome: str
    iniciada_em: datetime | None
    encerrada_em: datetime | None
    motivo_fim: str | None
    respostas: int
    pontos: Decimal
    concluida: bool
    pode_recomecar: bool
    bloqueio: str | None


def cenas_ja_jogadas(db: Session, campanha_id: int, usuario_id: int, estacao_id: int) -> list[str]:
    """Cenas do Olhar de Qualidade que a pessoa jogou em partidas recomeçadas.

    A partida recomeçada é apagada; o que sobra dela é o registro no Histórico
    Administrativo (``ESTACAO_RECOMECADA``), que guarda a cena. Em ordem, da
    primeira à última. Pedido de 07/12/2026: quem recomeça não joga de novo a
    cena cujos erros já viu.
    """
    cenas: list[str] = []
    for dados in db.scalars(
        select(LogAuditoria.dados_anteriores)
        .where(
            LogAuditoria.acao == ACAO_RECOMECO,
            LogAuditoria.campanha_id == campanha_id,
        )
        .order_by(LogAuditoria.id)
    ):
        dados = dados or {}
        if dados.get("participante_id") != usuario_id:
            continue
        if (dados.get("estacao") or {}).get("id") != estacao_id:
            continue
        cena = (dados.get("partida") or {}).get("cena")
        if cena:
            cenas.append(str(cena))
    return cenas


def _questoes_da_estacao(db: Session, estacao_id: int) -> list[int]:
    return list(db.scalars(select(Questao.id).where(Questao.estacao_id == estacao_id)))


def _filtro_respostas(campanha_id: int, usuario_id: int, estacao_id: int, questoes: list[int]):
    # A estação da resposta pode ter ficado vazia (chave SET NULL): a pergunta
    # da estação também identifica a resposta.
    return (
        Resposta.campanha_id == campanha_id,
        Resposta.usuario_id == usuario_id,
        or_(Resposta.estacao_id == estacao_id, Resposta.questao_id.in_(questoes or [0])),
    )


def _bloqueio_da_campanha(campanha: Campanha) -> str | None:
    if campanha.homologada:
        return "O ranking desta campanha já foi homologado."
    if campanha.status in (StatusCampanha.ENCERRADA, StatusCampanha.ARQUIVADA):
        return f"A campanha está {campanha.status.value.lower()}."
    return None


def _bloqueio_do_prazo(db: Session, campanha: Campanha, estacao: Estacao) -> str | None:
    """Recomeçar só faz sentido se a pessoa ainda puder jogar a estação."""
    desafio = obter_desafio(db, estacao.id)
    if desafio is None:
        return "A estação não tem data de liberação."
    estado = calendario.estado(desafio, campanha)
    if not estado.liberado:
        return "A estação não está liberada agora."
    if not estado.aceita_resposta:
        return (
            "O prazo da estação acabou: a pessoa não conseguiria jogar de novo. "
            "Prorrogue a estação antes de recomeçar."
        )
    return None


def _garantir_participante(db: Session, campanha: Campanha, usuario_id: int) -> None:
    if usuario_id not in set(db.scalars(campanhas.ids_participantes(campanha.id))):
        raise NaoEncontrado("Participante não encontrado nesta campanha.")


def tentativas(db: Session, campanha: Campanha, usuario_id: int) -> list[TentativaNaEstacao]:
    """Situação de cada estação ativa para um participante."""
    _garantir_participante(db, campanha, usuario_id)
    bloqueio_campanha = _bloqueio_da_campanha(campanha)

    estacoes = db.scalars(
        select(Estacao)
        .where(Estacao.campanha_id == campanha.id, Estacao.ativa.is_(True))
        .order_by(Estacao.ordem)
    ).all()

    saida: list[TentativaNaEstacao] = []
    for estacao in estacoes:
        questoes = _questoes_da_estacao(db, estacao.id)
        partida = db.scalar(
            select(Partida).where(
                Partida.campanha_id == campanha.id,
                Partida.usuario_id == usuario_id,
                Partida.estacao_id == estacao.id,
            )
        )
        ids_respostas = list(
            db.scalars(
                select(Resposta.id).where(*_filtro_respostas(campanha.id, usuario_id, estacao.id, questoes))
            )
        )
        pontos = (
            db.scalar(
                select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
                    LancamentoPonto.resposta_id.in_(ids_respostas or [0])
                )
            )
            or 0
        )
        progresso = db.scalar(
            select(ProgressoEstacao).where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.usuario_id == usuario_id,
                ProgressoEstacao.estacao_id == estacao.id,
            )
        )
        tem_tentativa = partida is not None or bool(ids_respostas) or progresso is not None

        bloqueio = bloqueio_campanha
        if bloqueio is None and not tem_tentativa:
            bloqueio = "Ainda não começou esta estação."
        if bloqueio is None:
            bloqueio = _bloqueio_do_prazo(db, campanha, estacao)

        saida.append(
            TentativaNaEstacao(
                estacao_id=estacao.id,
                ordem=estacao.ordem,
                nome=estacao.nome,
                iniciada_em=partida.iniciada_em if partida else None,
                encerrada_em=partida.encerrada_em if partida else None,
                motivo_fim=partida.motivo_fim if partida else None,
                respostas=len(ids_respostas),
                pontos=Decimal(str(pontos)).quantize(Decimal("0.01")),
                concluida=bool(progresso and progresso.concluido_em),
                pode_recomecar=bloqueio is None,
                bloqueio=bloqueio,
            )
        )
    return saida


def _texto(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    if hasattr(valor, "value"):
        return valor.value
    return valor


def recomecar(db: Session, campanha: Campanha, usuario_id: int, estacao_id: int) -> dict[str, Any]:
    """Apaga a tentativa do participante na estação e devolve o que existia.

    Levanta ``Conflito`` quando a campanha já virou histórico, quando a
    estação não aceita mais resposta ou quando não há nada a recomeçar.
    """
    _garantir_participante(db, campanha, usuario_id)
    estacao = db.get(Estacao, estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")

    bloqueio = _bloqueio_da_campanha(campanha) or _bloqueio_do_prazo(db, campanha, estacao)
    if bloqueio:
        raise Conflito(f"Não é possível recomeçar: {bloqueio[0].lower()}{bloqueio[1:]}")

    questoes = _questoes_da_estacao(db, estacao.id)
    partida = db.scalar(
        select(Partida).where(
            Partida.campanha_id == campanha.id,
            Partida.usuario_id == usuario_id,
            Partida.estacao_id == estacao.id,
        )
    )
    respostas = db.scalars(
        select(Resposta)
        .where(*_filtro_respostas(campanha.id, usuario_id, estacao.id, questoes))
        .order_by(Resposta.enviado_em)
    ).all()
    progresso = db.scalar(
        select(ProgressoEstacao).where(
            ProgressoEstacao.campanha_id == campanha.id,
            ProgressoEstacao.usuario_id == usuario_id,
            ProgressoEstacao.estacao_id == estacao.id,
        )
    )
    if partida is None and not respostas and progresso is None:
        raise Conflito("Não há nada a recomeçar: a pessoa ainda não começou esta estação.")

    ids_respostas = [item.id for item in respostas]
    lancamentos = (
        db.scalars(
            select(LancamentoPonto)
            .where(
                LancamentoPonto.campanha_id == campanha.id,
                LancamentoPonto.usuario_id == usuario_id,
                LancamentoPonto.resposta_id.in_(ids_respostas),
            )
            .order_by(LancamentoPonto.id)
        ).all()
        if ids_respostas
        else []
    )

    passaporte = db.scalar(
        select(Passaporte).where(Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario_id)
    )

    tentativa: dict[str, Any] = {
        # O id da pessoa e a cena jogada servem a ``cenas_ja_jogadas``.
        "participante_id": usuario_id,
        "estacao": {"id": estacao.id, "ordem": estacao.ordem, "nome": estacao.nome},
        "partida": (
            {
                "id": partida.id,
                "iniciada_em": _texto(partida.iniciada_em),
                "encerrada_em": _texto(partida.encerrada_em),
                "motivo_fim": partida.motivo_fim,
                # Só o código da cena do Olhar de Qualidade; o resto do estado
                # (que tem o gabarito) não sai daqui.
                "cena": (partida.estado or {}).get("cena"),
                "eventos": partida.eventos or [],
            }
            if partida is not None
            else None
        ),
        "respostas": [
            {
                "id": item.id,
                "questao_id": item.questao_id,
                "conteudo": item.conteudo,
                "enviado_em": _texto(item.enviado_em),
                "correta": item.correta,
                "dias_atraso": item.dias_atraso,
                "pontuacao_final": _texto(item.pontuacao_final),
            }
            for item in respostas
        ],
        "lancamentos": [_lancamento(item) for item in lancamentos],
        "progresso": (
            {
                "iniciado_em": _texto(progresso.iniciado_em),
                "concluido_em": _texto(progresso.concluido_em),
                "questoes_respondidas": progresso.questoes_respondidas,
            }
            if progresso is not None
            else None
        ),
        "jornada_concluida_em": _texto(passaporte.concluido_em) if passaporte else None,
    }

    # Ordem das chaves: o ledger antes das respostas que ele cita.
    if lancamentos:
        db.execute(delete(LancamentoPonto).where(LancamentoPonto.id.in_([item.id for item in lancamentos])))
    if ids_respostas:
        db.execute(delete(RespostaRevisao).where(RespostaRevisao.resposta_id.in_(ids_respostas)))
        db.execute(delete(Resposta).where(Resposta.id.in_(ids_respostas)))
    if questoes:
        db.execute(
            delete(RascunhoResposta).where(
                RascunhoResposta.campanha_id == campanha.id,
                RascunhoResposta.usuario_id == usuario_id,
                RascunhoResposta.questao_id.in_(questoes),
            )
        )
    if partida is not None:
        db.execute(delete(Partida).where(Partida.id == partida.id))
    if progresso is not None:
        db.execute(delete(ProgressoEstacao).where(ProgressoEstacao.id == progresso.id))

    # Com uma estação aberta de novo, a jornada deixa de estar completa. O
    # selo volta quando ela terminar (``respostas.atualizar_passaporte``).
    if passaporte is not None and passaporte.concluido_em is not None:
        passaporte.concluido_em = None
        passaporte.selo_emitido_em = None
    db.flush()

    medalhas, lancamentos_medalha = _retirar_medalhas_sem_criterio(db, campanha, usuario_id)
    tentativa["medalhas"] = medalhas
    tentativa["lancamentos"] += [_lancamento(item) for item in lancamentos_medalha]
    pontos_retirados = sum((item.pontos for item in [*lancamentos, *lancamentos_medalha]), Decimal("0"))
    tentativa["pontos_retirados"] = str(pontos_retirados.quantize(Decimal("0.01")))

    db.flush()
    db.expire_all()
    return tentativa


def _lancamento(item: LancamentoPonto) -> dict[str, Any]:
    return {
        "id": item.id,
        "origem": _texto(item.origem),
        "pontos": _texto(item.pontos),
        "descricao": item.descricao,
    }


def _retirar_medalhas_sem_criterio(
    db: Session,
    campanha: Campanha,
    usuario_id: int,
    so_criterios: tuple[CriterioConquista, ...] | None = None,
) -> tuple[list[str], list[LancamentoPonto]]:
    """Tira as medalhas automáticas que deixaram de ter critério.

    É o caso do carimbo da estação recomeçada (e de "primeiro passo" ou
    "jornada concluída", se ativas). Elas voltam sozinhas quando a pessoa
    concluir de novo: ``conquistas.avaliar`` é idempotente. Medalha manual e
    ideia em destaque não dependem da estação e ficam. Com ``so_criterios``,
    confere só as medalhas desses critérios (a exclusão de uma ideia olha só
    a "Ideia em Destaque").
    """
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:  # pragma: no cover - conferido antes
        return [], []
    filtro_criterio = (
        Conquista.criterio.in_(so_criterios)
        if so_criterios is not None
        else Conquista.criterio.notin_([CriterioConquista.MANUAL, CriterioConquista.SUGESTAO_DESTAQUE])
    )
    nomes: list[str] = []
    lancamentos: list[LancamentoPonto] = []
    for medalha, conquista in db.execute(
        select(ConquistaUsuario, Conquista)
        .join(Conquista, Conquista.id == ConquistaUsuario.conquista_id)
        .where(
            ConquistaUsuario.campanha_id == campanha.id,
            ConquistaUsuario.usuario_id == usuario_id,
            filtro_criterio,
        )
    ).all():
        if conquistas._criterio_atendido(db, campanha, usuario, conquista):
            continue
        nomes.append(conquista.nome)
        lancamentos += db.scalars(
            select(LancamentoPonto).where(
                LancamentoPonto.campanha_id == campanha.id,
                LancamentoPonto.usuario_id == usuario_id,
                LancamentoPonto.origem == OrigemPonto.CONQUISTA,
                LancamentoPonto.referencia_id == conquista.id,
            )
        ).all()
        db.delete(medalha)
    if lancamentos:
        db.execute(delete(LancamentoPonto).where(LancamentoPonto.id.in_([item.id for item in lancamentos])))
    return nomes, lancamentos
