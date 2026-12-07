"""Ajuste das tripulações pela gestão (nomes e setores)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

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


# --------------------------------------------------------------------------
# Pontuação das tripulações (a planilha da #SDQ26 na plataforma, 07/12/2026)
# --------------------------------------------------------------------------
class ParametrosTripulacoesSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    prazo_segundou: date | None
    inicio_dinamica: date | None
    prazo_dinamica: date | None
    peso_participacao: Decimal
    pontos_dinamica: Decimal
    pontos_segundou: Decimal
    estacoes_por_colaborador: int
    salvos: bool


class ParametrosTripulacoesEntrada(BaseModel):
    prazo_segundou: date | None = None
    inicio_dinamica: date | None = None
    prazo_dinamica: date | None = None
    peso_participacao: Decimal = Field(ge=0, le=1000, max_digits=6, decimal_places=2)
    pontos_dinamica: Decimal = Field(ge=0, le=1000, max_digits=6, decimal_places=2)
    pontos_segundou: Decimal = Field(ge=0, le=1000, max_digits=6, decimal_places=2)
    estacoes_por_colaborador: int = Field(ge=1, le=100)


class RegistroTripulacaoEntrada(BaseModel):
    """O que a gestão digita numa linha. Vazio = ainda não preenchido."""

    colaboradores: int | None = Field(default=None, ge=0, le=100000)
    estacoes_realizadas: int | None = Field(default=None, ge=0, le=10000000)
    soma_pontos: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    segundou_postou: bool | None = None
    segundou_data: date | None = None
    segundou_metade: bool | None = None
    dinamica_postou: bool | None = None
    dinamica_data: date | None = None
    dinamica_metade: bool | None = None
    observacoes: str | None = Field(default=None, max_length=1000)


class LinhaTripulacaoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    nome: str
    colaboradores: int | None
    estacoes_realizadas: int | None
    soma_pontos: Decimal | None
    segundou_postou: bool | None
    segundou_data: date | None
    segundou_metade: bool | None
    dinamica_postou: bool | None
    dinamica_data: date | None
    dinamica_metade: bool | None
    observacoes: str | None
    atualizado_em: datetime | None
    participacao: Decimal | None
    pontos_participacao: Decimal
    segundou_status: str
    pontos_segundou: Decimal
    dinamica_status: str
    pontos_dinamica: Decimal
    total: Decimal
    media_pontos: Decimal | None
    posicao: int


class QuadroTripulacoes(BaseModel):
    parametros: ParametrosTripulacoesSaida
    tripulacoes: list[LinhaTripulacaoSaida]
