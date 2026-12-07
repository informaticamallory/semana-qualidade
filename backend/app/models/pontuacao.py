"""Ledger de pontos e historico de ranking.

O ranking e sempre derivado da soma de ``lancamentos_pontos``. Nenhum ponto e
armazenado como total mutavel: correcoes entram como lancamento de AJUSTE, com
valor positivo ou negativo. Assim nada e sobrescrito e nada e contado duas
vezes (secoes 13.5, 15.5 e 15.6).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, Pontos, coluna_enum
from app.models.enums import OrigemPonto

# Um unico lancamento por resposta e por sugestao. Lancamentos de AJUSTE e
# CONQUISTA ficam de fora: podem repetir a mesma referencia varias vezes.
_ORIGENS_UNICAS = text("origem IN ('QUESTAO', 'SUGESTAO')")


class LancamentoPonto(Base):
    __tablename__ = "lancamentos_pontos"
    __table_args__ = (
        Index(
            "uq_lancamento_origem",
            "campanha_id",
            "usuario_id",
            "origem",
            "referencia_id",
            unique=True,
            postgresql_where=_ORIGENS_UNICAS,
            sqlite_where=_ORIGENS_UNICAS,
        ),
        Index("ix_lancamentos_campanha_usuario", "campanha_id", "usuario_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    origem: Mapped[OrigemPonto] = mapped_column(coluna_enum(OrigemPonto), nullable=False)
    referencia_id: Mapped[int | None] = mapped_column(Integer)

    pontos: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    descricao: Mapped[str] = mapped_column(String(255), nullable=False)
    observacao: Mapped[str | None] = mapped_column(Text)

    resposta_id: Mapped[int | None] = mapped_column(ForeignKey("respostas.id", ondelete="SET NULL"))
    sugestao_id: Mapped[int | None] = mapped_column(ForeignKey("sugestoes.id", ondelete="SET NULL"))
    estacao_id: Mapped[int | None] = mapped_column(ForeignKey("estacoes.id", ondelete="SET NULL"))

    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False, index=True)

    # A tabela tem duas chaves para usuarios (titular e autor do lancamento),
    # por isso a origem do vinculo precisa ser explicita.
    usuario = relationship("Usuario", foreign_keys=[usuario_id], lazy="joined")
    criado_por = relationship("Usuario", foreign_keys=[criado_por_id])


class HistoricoRanking(Base):
    """Fotografia periodica do ranking, usada para mostrar a evolucao."""

    __tablename__ = "historico_ranking"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", "capturado_em", name="uq_historico_ranking"),
        Index("ix_historico_ranking_campanha", "campanha_id", "capturado_em"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    posicao: Mapped[int] = mapped_column(Integer, nullable=False)
    pontos: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    capturado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)


class RankingHomologado(Base):
    """Classificacao congelada apos a homologacao da campanha (secao 15.2)."""

    __tablename__ = "ranking_homologado"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", name="uq_ranking_homologado"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    posicao: Mapped[int] = mapped_column(Integer, nullable=False)
    pontos_total: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    pontos_objetivos: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    pontos_sugestoes: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    concluido_em: Mapped[datetime | None] = mapped_column(DataHora)

    # Critérios de desempate do dossiê SDQ26, gravados como estavam na
    # homologação: a classificação congelada precisa ser explicável depois.
    estacoes_concluidas: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    notas_maximas: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    itens_afetados: Mapped[Decimal | None] = mapped_column(Pontos)
    # Tempo somado nas estações com tempo (segundos); vazio se nenhuma tinha.
    tempo_segundos: Mapped[Decimal | None] = mapped_column(Pontos)
    # Empate no pódio decidido pelo sorteio registrado na homologação.
    desempate_por_sorteio: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    homologado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
