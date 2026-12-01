"""Schemas compartilhados."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class SchemaBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Mensagem(BaseModel):
    mensagem: str


class Pagina(BaseModel, Generic[T]):
    itens: list[T]
    total: int
    pagina: int = Field(ge=1)
    tamanho: int = Field(ge=1)

    @property
    def total_paginas(self) -> int:
        return max(1, -(-self.total // self.tamanho))
