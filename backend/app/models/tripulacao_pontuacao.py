"""Pontuação das tripulações (pedido de 07/12/2026).

A planilha "Pontuação das Tripulações · #SDQ26" passou para a plataforma.
A gestão digita tudo, como na planilha (decisão do cliente): os números da
plataforma (colaboradores, estações realizadas, soma dos pontos) e o que se
confere no Feedz (SEGUNDOU e a dinâmica). Status, pontos, total e ranking
são calculados no servidor (``services.pontuacao_tripulacoes``).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Pontos, TimestampMixin


class ParametrosTripulacoes(Base, TimestampMixin):
    """Prazos e pesos da pontuação, por campanha (coluna PARÂMETROS da planilha)."""

    __tablename__ = "tripulacoes_parametros"

    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), primary_key=True
    )
    prazo_segundou: Mapped[date | None] = mapped_column(Date)
    inicio_dinamica: Mapped[date | None] = mapped_column(Date)
    prazo_dinamica: Mapped[date | None] = mapped_column(Date)
    peso_participacao: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    pontos_dinamica: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    pontos_segundou: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    estacoes_por_colaborador: Mapped[int] = mapped_column(Integer, nullable=False)
    atualizado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL")
    )


class RegistroTripulacao(Base, TimestampMixin):
    """Uma linha da planilha: o que a gestão preencheu para uma tripulação."""

    __tablename__ = "tripulacoes_registros"
    __table_args__ = (UniqueConstraint("campanha_id", "codigo", name="uq_tripulacao_registro"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), index=True, nullable=False
    )
    codigo: Mapped[str] = mapped_column(String(10), nullable=False)

    # Participação na plataforma (lista do RH e relatório da plataforma).
    colaboradores: Mapped[int | None] = mapped_column(Integer)
    estacoes_realizadas: Mapped[int | None] = mapped_column(Integer)
    soma_pontos: Mapped[Decimal | None] = mapped_column(Pontos)

    # SEGUNDOU (Diálogo + Mural) e a dinâmica, conferidos no Feedz.
    # None = ainda não preenchido ("Pendente" / "Falta conferir 50%").
    segundou_postou: Mapped[bool | None] = mapped_column(Boolean)
    segundou_data: Mapped[date | None] = mapped_column(Date)
    segundou_metade: Mapped[bool | None] = mapped_column(Boolean)
    dinamica_postou: Mapped[bool | None] = mapped_column(Boolean)
    dinamica_data: Mapped[date | None] = mapped_column(Date)
    dinamica_metade: Mapped[bool | None] = mapped_column(Boolean)

    observacoes: Mapped[str | None] = mapped_column(Text)
    atualizado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL")
    )
