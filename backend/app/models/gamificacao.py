"""Conquistas, notificacoes e elegibilidade para premiacao."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, JSONPortavel, Pontos, TimestampMixin, coluna_enum
from app.models.enums import CriterioConquista, TipoNotificacao


class Conquista(Base, TimestampMixin):
    """Medalha configuravel.

    Por padrao as medalhas sao reconhecimento visual e nao somam pontos
    (secao 14.7). ``pontos_extras`` fica em zero salvo configuracao explicita.
    """

    __tablename__ = "conquistas"
    __table_args__ = (UniqueConstraint("campanha_id", "codigo", name="uq_conquista_codigo"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    codigo: Mapped[str] = mapped_column(String(60), nullable=False)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    icone: Mapped[str] = mapped_column(String(60), default="award", nullable=False)
    cor: Mapped[str] = mapped_column(String(9), default="#F07B22", nullable=False)

    criterio: Mapped[CriterioConquista] = mapped_column(
        coluna_enum(CriterioConquista), nullable=False
    )
    # Parametros do criterio, por exemplo {"estacao_ordem": 1}.
    config: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, default=dict, nullable=False)

    pontos_extras: Mapped[Decimal] = mapped_column(Pontos, default=0, nullable=False)
    ordem: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ConquistaUsuario(Base):
    __tablename__ = "conquistas_usuario"
    __table_args__ = (
        UniqueConstraint("conquista_id", "usuario_id", name="uq_conquista_usuario"),
        Index("ix_conquistas_usuario_campanha", "campanha_id", "usuario_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conquista_id: Mapped[int] = mapped_column(
        ForeignKey("conquistas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False
    )
    conquistado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    conquista = relationship("Conquista", lazy="joined")


class Notificacao(Base):
    __tablename__ = "notificacoes"
    __table_args__ = (Index("ix_notificacoes_usuario_lida", "usuario_id", "lida_em"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campanha_id: Mapped[int | None] = mapped_column(ForeignKey("campanhas.id", ondelete="CASCADE"))
    tipo: Mapped[TipoNotificacao] = mapped_column(coluna_enum(TipoNotificacao), nullable=False)
    titulo: Mapped[str] = mapped_column(String(160), nullable=False)
    mensagem: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(255))
    lida_em: Mapped[datetime | None] = mapped_column(DataHora)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False, index=True)


class ElegibilidadePremiacao(Base):
    """Elegibilidade para premiacao, independente do ranking (secao 21)."""

    __tablename__ = "elegibilidade_premiacao"
    __table_args__ = (UniqueConstraint("campanha_id", "usuario_id", name="uq_elegibilidade"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    elegivel: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(255))
    apurado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    usuario = relationship("Usuario", lazy="joined")
