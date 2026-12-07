"""Sugestoes de melhoria e sua avaliacao manual pelo gestor SGQ."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, Fator, JSONPortavel, Pontos, TimestampMixin, coluna_enum
from app.models.enums import StatusSugestao

# Ganhos oferecidos na Ideia que Vale (dossiê SDQ26, Melhoria em Cadeia).
BENEFICIOS_PADRAO = (
    "QUALIDADE",
    "SEGURANCA",
    "MENOS_TEMPO",
    "MENOS_CUSTO",
    "ORGANIZACAO",
    "SATISFACAO_CLIENTE",
)
# Benefícios da versão anterior: continuam reconhecidos nas sugestões já
# enviadas e nos relatórios, mas não são mais oferecidos.
BENEFICIOS_ANTERIORES = (
    "EVITAR_ERROS",
    "REDUZIR_RETRABALHO",
    "ECONOMIZAR_TEMPO",
    "MELHORAR_RESULTADO",
    "MELHORAR_EXPERIENCIA_CLIENTE",
    "AUMENTAR_SEGURANCA",
)


class Sugestao(Base, TimestampMixin):
    """Sugestao de melhoria enviada por um colaborador.

    O colaborador pode enviar varias sugestoes, mas apenas a primeira da
    campanha e ``pontuavel``. Sem isso a pontuacao por sugestoes seria
    ilimitada e quebraria a equidade do ranking (secao 15).
    """

    __tablename__ = "sugestoes"
    __table_args__ = (
        Index("ix_sugestoes_campanha_status", "campanha_id", "status"),
        Index("ix_sugestoes_campanha_usuario", "campanha_id", "usuario_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estacao_id: Mapped[int | None] = mapped_column(ForeignKey("estacoes.id", ondelete="SET NULL"))

    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    beneficios: Mapped[list[Any]] = mapped_column(JSONPortavel, nullable=False)
    # Campos da Ideia que Vale (dossiê SDQ26): onde é o problema e qual é ele.
    # ``descricao`` guarda a sugestão em si. Sugestões antigas ficam sem eles.
    onde: Mapped[str | None] = mapped_column(String(200))
    problema: Mapped[str | None] = mapped_column(Text)

    enviado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    liberado_em: Mapped[datetime | None] = mapped_column(DataHora)
    dias_atraso: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    pontuavel: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[StatusSugestao] = mapped_column(
        coluna_enum(StatusSugestao), default=StatusSugestao.RECEBIDA, nullable=False
    )
    destaque: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Resultado da avaliacao vigente, desnormalizado para listagem e ranking.
    nota_original: Mapped[Decimal | None] = mapped_column(Pontos)
    fator_reducao: Mapped[Decimal | None] = mapped_column(Fator)
    pontuacao_final: Mapped[Decimal | None] = mapped_column(Pontos)
    avaliado_em: Mapped[datetime | None] = mapped_column(DataHora)

    # Anexo opcional: uma imagem ou um PDF para sugerir um projeto (pedido de
    # 07/12/2026). Só o autor, a gestão e os avaliadores recebem o link
    # assinado (services.anexos_ideia).
    anexo_path: Mapped[str | None] = mapped_column(String(255))
    anexo_nome: Mapped[str | None] = mapped_column(String(160))
    anexo_tipo: Mapped[str | None] = mapped_column(String(10))
    anexo_tamanho: Mapped[int | None] = mapped_column(Integer)

    usuario = relationship("Usuario", lazy="joined")
    avaliacoes = relationship(
        "AvaliacaoSugestao",
        back_populates="sugestao",
        cascade="all, delete-orphan",
        order_by="AvaliacaoSugestao.criado_em",
    )

    @property
    def avaliada(self) -> bool:
        return self.avaliado_em is not None


class AvaliacaoSugestao(Base):
    """Uma avaliacao do gestor SGQ.

    Revisar uma sugestao cria uma **nova linha** e marca a anterior como nao
    vigente. O historico completo fica preservado (secao 13.5).
    """

    __tablename__ = "avaliacoes_sugestao"
    __table_args__ = (Index("ix_avaliacoes_sugestao_vigente", "sugestao_id", "vigente"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sugestao_id: Mapped[int] = mapped_column(
        ForeignKey("sugestoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    avaliador_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))

    nota_original: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    dias_atraso: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fator_reducao: Mapped[Decimal] = mapped_column(Fator, nullable=False)
    pontuacao_final: Mapped[Decimal] = mapped_column(Pontos, nullable=False)

    justificativa: Mapped[str | None] = mapped_column(Text)
    status_atribuido: Mapped[StatusSugestao] = mapped_column(
        coluna_enum(StatusSugestao), nullable=False
    )
    destaque: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    observacao_interna: Mapped[str | None] = mapped_column(Text)

    vigente: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    motivo_revisao: Mapped[str | None] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    sugestao = relationship("Sugestao", back_populates="avaliacoes")
    avaliador = relationship("Usuario", lazy="joined")
