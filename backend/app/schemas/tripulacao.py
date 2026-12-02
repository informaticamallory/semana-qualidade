"""Ajuste das tripulações pela gestão (nomes e setores)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class TripulacaoConfigurada(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    nome: str
    nome_da_arte: str
    setores: list[str]


class SetorConfigurado(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    integrantes: int
    por_turno: bool
    padrao: str | None
    escolha: str | None
    efetiva: str | None


class ConfiguracaoTripulacoes(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tripulacoes: list[TripulacaoConfigurada]
    setores: list[SetorConfigurado]


class NomeTripulacaoEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=160)


class TripulacaoDoSetorEntrada(BaseModel):
    """Código da tripulação (TRIP01…TRIP19), ``FORA`` ou ``PADRAO`` (seguir a arte)."""

    tripulacao: str = Field(min_length=4, max_length=10)
