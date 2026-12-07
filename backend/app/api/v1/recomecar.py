"""Recomeçar a estação de um participante — exclusivo do Superadmin.

A partida única continua valendo para todos; esta é a saída para quem clicou
sem querer e perdeu a estação. Cada recomeço exige motivo e fica no Histórico
Administrativo com a tentativa anterior inteira.
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from app.api.deps import IpCliente, SessaoDB, UsuarioSuperadmin
from app.models.enums import TipoNotificacao
from app.schemas.comum import Mensagem
from app.schemas.recomecar import RecomecoEntrada, TentativaNaEstacaoSaida
from app.services import auditoria, campanhas, notificacoes
from app.services import recomecar_estacao as servico
from app.services.usuarios import obter_ou_404

router = APIRouter(
    prefix="/campanhas/{campanha_id}/participantes/{usuario_id}/estacoes",
    tags=["Recomeçar estação"],
)


@router.get("", response_model=list[TentativaNaEstacaoSaida])
def listar(
    campanha_id: int, usuario_id: int, db: SessaoDB, autor: UsuarioSuperadmin
) -> list[TentativaNaEstacaoSaida]:
    """O que o participante já fez em cada estação e se dá para recomeçar."""
    campanha = campanhas.obter_para_gestao(db, campanha_id, autor)
    return [TentativaNaEstacaoSaida(**asdict(item)) for item in servico.tentativas(db, campanha, usuario_id)]


@router.post("/{estacao_id}/recomecar", response_model=Mensagem)
def recomecar(
    campanha_id: int,
    usuario_id: int,
    estacao_id: int,
    dados: RecomecoEntrada,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> Mensagem:
    """Apaga a tentativa da estação para a pessoa jogar de novo, do zero."""
    campanha = campanhas.obter_para_gestao(db, campanha_id, autor)
    participante = obter_ou_404(db, usuario_id)
    tentativa = servico.recomecar(db, campanha, participante.id, estacao_id)
    estacao = tentativa["estacao"]

    auditoria.registrar(
        db,
        acao=servico.ACAO_RECOMECO,
        entidade="partidas",
        entidade_id=(tentativa["partida"] or {}).get("id"),
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=(
            f"{estacao['nome']} recomeçada para {participante.nome_completo} "
            f"({tentativa['pontos_retirados']} ponto(s) retirados). "
            f"Motivo: {dados.motivo.strip()}"
        ),
        dados_anteriores={
            "participante": participante.matricula,
            **tentativa,
        },
        dados_novos={"motivo": dados.motivo.strip()},
        ip=ip,
    )
    notificacoes.criar(
        db,
        usuario_id=participante.id,
        campanha_id=campanha.id,
        tipo=TipoNotificacao.DESAFIO_DISPONIVEL,
        titulo="Estação liberada de novo",
        mensagem=(
            f"A gestão liberou a estação {estacao['nome']} para você jogar de novo, "
            "do começo. Vale a nova partida."
        ),
        link=f"/jornada/estacoes/{estacao['id']}",
    )
    db.commit()
    return Mensagem(
        mensagem=(
            f"{estacao['nome']} recomeçada para {participante.nome_completo}. A pessoa já pode jogar de novo."
        )
    )
