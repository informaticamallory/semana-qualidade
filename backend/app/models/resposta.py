"""Respostas, revisoes de aprendizado e progresso por estacao."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, Fator, JSONPortavel, Pontos, TimestampMixin, coluna_enum
from app.models.enums import PoliticaAtraso


class Resposta(Base, TimestampMixin):
    """Primeira resposta valida de um colaborador a uma questao.

    A restricao unica (campanha, usuario, questao) garante a regra 15.2: a
    primeira resposta e a que vale para o ranking e nunca e sobrescrita.

    Todos os componentes do calculo ficam gravados aqui, de modo que o
    historico sobrevive a mudancas futuras de politica (secao 9.3 e 9.5).
    """

    __tablename__ = "respostas"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", "questao_id", name="uq_resposta_primeira"),
        Index("ix_respostas_campanha_usuario", "campanha_id", "usuario_id"),
        Index("ix_respostas_pendentes", "campanha_id", "avaliacao_pendente"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    questao_id: Mapped[int] = mapped_column(
        ForeignKey("questoes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    estacao_id: Mapped[int | None] = mapped_column(ForeignKey("estacoes.id", ondelete="SET NULL"))
    questao_versao: Mapped[int] = mapped_column(Integer, nullable=False)

    # Conteudo enviado, no formato do tipo da questao. Exemplos:
    #   MULTIPLA_ESCOLHA -> {"alternativa_id": 12}
    #   CHECKBOX         -> {"alternativas_ids": [12, 14]}
    #   DESCRITIVA       -> {"texto": "..."}
    #   ENCONTRE_ERROS   -> {"cliques": [{"x": 0.32, "y": 0.41}, ...]}
    #   ORDENAR_ETAPAS   -> {"ordem": [4, 1, 3, 2]}
    #   ASSOCIACAO       -> {"pares": [{"a": 1, "b": 7}, ...]}
    conteudo: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, nullable=False)

    # Instante da primeira resposta: a unica data usada no calculo de atraso.
    enviado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    liberado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    # Memoria do calculo
    politica_atraso: Mapped[PoliticaAtraso] = mapped_column(
        coluna_enum(PoliticaAtraso), nullable=False
    )
    dias_atraso: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fator_reducao: Mapped[Decimal] = mapped_column(Fator, default=Decimal("1.000000"), nullable=False)
    pontuacao_maxima: Mapped[Decimal] = mapped_column(Pontos, nullable=False)
    pontuacao_bruta: Mapped[Decimal] = mapped_column(Pontos, default=Decimal("0.00"), nullable=False)
    pontuacao_final: Mapped[Decimal] = mapped_column(Pontos, default=Decimal("0.00"), nullable=False)

    correta: Mapped[bool | None] = mapped_column(Boolean)
    detalhe_correcao: Mapped[dict[str, Any] | None] = mapped_column(JSONPortavel)

    # Avaliacao manual (questoes descritivas)
    avaliacao_pendente: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    avaliado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    avaliado_em: Mapped[datetime | None] = mapped_column(DataHora)
    feedback_avaliador: Mapped[str | None] = mapped_column(Text)


class RespostaRevisao(Base):
    """Tentativa posterior, feita apenas para aprendizado.

    Nunca gera pontos e nunca sobrescreve a resposta original (secao 11).
    """

    __tablename__ = "respostas_revisao"
    __table_args__ = (Index("ix_revisao_usuario_questao", "usuario_id", "questao_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resposta_id: Mapped[int] = mapped_column(
        ForeignKey("respostas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    questao_id: Mapped[int] = mapped_column(
        ForeignKey("questoes.id", ondelete="CASCADE"), nullable=False
    )
    conteudo: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, nullable=False)
    correta: Mapped[bool | None] = mapped_column(Boolean)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)


class RascunhoResposta(Base):
    """Resposta iniciada e ainda nao enviada (secao 8.3: retomar atividades)."""

    __tablename__ = "rascunhos_resposta"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", "questao_id", name="uq_rascunho"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    questao_id: Mapped[int] = mapped_column(
        ForeignKey("questoes.id", ondelete="CASCADE"), nullable=False
    )
    conteudo: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)


class ProgressoEstacao(Base):
    """Progresso de um colaborador em uma estacao."""

    __tablename__ = "progresso_estacoes"
    __table_args__ = (
        UniqueConstraint("campanha_id", "usuario_id", "estacao_id", name="uq_progresso_estacao"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estacao_id: Mapped[int] = mapped_column(
        ForeignKey("estacoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    iniciado_em: Mapped[datetime | None] = mapped_column(DataHora)
    concluido_em: Mapped[datetime | None] = mapped_column(DataHora)
    questoes_respondidas: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    questoes_obrigatorias: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    estacao = relationship("Estacao", lazy="joined")

    @property
    def concluida(self) -> bool:
        return self.concluido_em is not None
