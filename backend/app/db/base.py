"""Declarative base, mixins e tipos portaveis entre PostgreSQL e SQLite.

O mesmo mapeamento roda em PostgreSQL (producao) e SQLite (testes). Por isso:

* enums sao gravados como VARCHAR com CHECK (``native_enum=False``), evitando
  os tipos ENUM nativos do PostgreSQL, que o SQLite nao possui;
* ``JSONPortavel`` e um TypeDecorator nomeado, que vira JSONB no PostgreSQL e
  JSON nos demais dialetos. Ser uma classe (e nao uma variante anonima) e o
  que permite ao Alembic renderiza-lo corretamente nas migracoes;
* valores de pontuacao usam ``Numeric(12, 2)``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum as PyEnum
from typing import Any, TypeVar

from sqlalchemy import JSON, DateTime, Numeric
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.core.tempo import agora_utc

TEnum = TypeVar("TEnum", bound=PyEnum)


class JSONPortavel(TypeDecorator):
    """JSONB no PostgreSQL, JSON em qualquer outro dialeto."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect):  # noqa: ANN201
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class DataHoraUTC(TypeDecorator):
    """DateTime que sempre entra e sai do banco em UTC, com tzinfo.

    O PostgreSQL devolve datetimes com fuso; o SQLite, não. Sem isto, o mesmo
    código serializaria "2026-11-03T03:01:00" em um banco e
    "2026-11-03T03:01:00+00:00" no outro — e o navegador leria o primeiro como
    horário local, exibindo a hora errada.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


# Pontuacao sempre com duas casas decimais (secao 9.3 do escopo).
Pontos = Numeric(12, 2)

# Fator de reducao com precisao suficiente para 1/7 e divisores maiores.
Fator = Numeric(12, 6)

DataHora = DataHoraUTC()


def coluna_enum(enum_cls: type[TEnum], **kwargs: Any) -> SAEnum:
    """Cria uma coluna de enum portavel, gravando o *valor* do membro."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=48,
        validate_strings=True,
        values_callable=lambda cls: [membro.value for membro in cls],
        **kwargs,
    )


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: DataHora,
        Decimal: Pontos,
        dict[str, Any]: JSONPortavel,
        list[Any]: JSONPortavel,
    }


class TimestampMixin:
    """Carimbos de criacao e atualizacao, sempre em UTC."""

    criado_em: Mapped[datetime] = mapped_column(DataHora, default=agora_utc, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(
        DataHora, default=agora_utc, onupdate=agora_utc, nullable=False
    )
