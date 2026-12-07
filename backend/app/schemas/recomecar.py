"""Recomeçar a estação de um participante (gestão: Superadmin e Gestor)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class TentativaNaEstacaoSaida(BaseModel):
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


class RecomecoEntrada(BaseModel):
    motivo: str = Field(min_length=5, max_length=500)
