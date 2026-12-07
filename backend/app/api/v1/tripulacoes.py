"""Ajuste das tripulações: nomes e setores. Só a gestão (Superadmin e Gestor).

O ranking das tripulações fica em ``relatorios`` (por campanha); aqui é a
configuração, que vale para todas as campanhas.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import IpCliente, SessaoDB, UsuarioGestao
from app.models.campanha import Campanha
from app.schemas.tripulacao import (
    ConfiguracaoTripulacoes,
    LinhaTripulacaoSaida,
    NomeTripulacaoEntrada,
    ParametrosTripulacoesEntrada,
    ParametrosTripulacoesSaida,
    QuadroTripulacoes,
    RegistroTripulacaoEntrada,
    TripulacaoDoSetorEntrada,
)
from app.services import campanhas, pontuacao_tripulacoes, tripulacoes

router = APIRouter(prefix="/tripulacoes", tags=["Tripulacoes"])


@router.get("/configuracao", response_model=ConfiguracaoTripulacoes)
def ver_configuracao(db: SessaoDB, usuario: UsuarioGestao) -> ConfiguracaoTripulacoes:
    return ConfiguracaoTripulacoes.model_validate(tripulacoes.configuracao(db))


@router.patch("/{codigo}", response_model=ConfiguracaoTripulacoes)
def renomear(
    codigo: str,
    dados: NomeTripulacaoEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> ConfiguracaoTripulacoes:
    tripulacoes.renomear(db, codigo=codigo.upper(), nome=dados.nome, autor_id=autor.id, ip=ip)
    db.commit()
    return ConfiguracaoTripulacoes.model_validate(tripulacoes.configuracao(db))


@router.put("/setores/{setor_id}", response_model=ConfiguracaoTripulacoes)
def definir_do_setor(
    setor_id: int,
    dados: TripulacaoDoSetorEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> ConfiguracaoTripulacoes:
    tripulacoes.definir_do_setor(
        db,
        setor_id=setor_id,
        destino=dados.tripulacao.strip().upper(),
        autor_id=autor.id,
        ip=ip,
    )
    db.commit()
    return ConfiguracaoTripulacoes.model_validate(tripulacoes.configuracao(db))


# --------------------------------------------------------------------------
# Pontuação das tripulações, por campanha (pedido de 07/12/2026)
# --------------------------------------------------------------------------
def _campanha_gerida(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> Campanha:
    return campanhas.obter_para_gestao(db, campanha_id, autor)


CampanhaGerida = Annotated[Campanha, Depends(_campanha_gerida)]

pontuacao = APIRouter(
    prefix="/campanhas/{campanha_id}/tripulacoes", tags=["Pontuação das tripulações"]
)


def _quadro(db: SessaoDB, campanha: Campanha) -> QuadroTripulacoes:
    parametros, linhas = pontuacao_tripulacoes.quadro(db, campanha)
    return QuadroTripulacoes(
        parametros=ParametrosTripulacoesSaida.model_validate(parametros),
        tripulacoes=[LinhaTripulacaoSaida.model_validate(linha) for linha in linhas],
    )


@pontuacao.get("/pontuacao", response_model=QuadroTripulacoes)
def ver_pontuacao(db: SessaoDB, campanha: CampanhaGerida) -> QuadroTripulacoes:
    """As 19 tripulações com status, pontos e ranking calculados no servidor."""
    return _quadro(db, campanha)


@pontuacao.put("/parametros", response_model=QuadroTripulacoes)
def salvar_parametros(
    dados: ParametrosTripulacoesEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuadroTripulacoes:
    pontuacao_tripulacoes.salvar_parametros(
        db, campanha, dados.model_dump(), autor_id=autor.id, ip=ip
    )
    db.commit()
    return _quadro(db, campanha)


@pontuacao.put("/pontuacao/{codigo}", response_model=QuadroTripulacoes)
def salvar_registro(
    codigo: str,
    dados: RegistroTripulacaoEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuadroTripulacoes:
    pontuacao_tripulacoes.salvar_registro(
        db, campanha, codigo, dados.model_dump(), autor_id=autor.id, ip=ip
    )
    db.commit()
    return _quadro(db, campanha)
