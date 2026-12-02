"""Ajuste das tripulações: nomes e setores. Só a gestão (Superadmin e Gestor).

O ranking das tripulações fica em ``relatorios`` (por campanha); aqui é a
configuração, que vale para todas as campanhas.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import IpCliente, SessaoDB, UsuarioGestao
from app.schemas.tripulacao import (
    ConfiguracaoTripulacoes,
    NomeTripulacaoEntrada,
    TripulacaoDoSetorEntrada,
)
from app.services import tripulacoes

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
