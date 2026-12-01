"""Banco de questoes, alternativas e regioes interativas.

Versionamento (secao 19.1): editar estruturalmente uma questao ja respondida
nao altera a linha existente. Cria-se uma nova linha com ``versao`` incrementada
e ``questao_origem_id`` apontando para a primeira versao; a versao antiga e
arquivada. Cada resposta grava a ``questao_versao`` usada na correcao.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, JSONPortavel, Pontos, TimestampMixin, coluna_enum
from app.models.enums import FormaRegiao, StatusConteudo, TipoQuestao


class Questao(Base, TimestampMixin):
    __tablename__ = "questoes"
    __table_args__ = (
        Index("ix_questoes_campanha_estacao", "campanha_id", "estacao_id"),
        UniqueConstraint("questao_origem_id", "versao", name="uq_questao_versao"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    estacao_id: Mapped[int | None] = mapped_column(ForeignKey("estacoes.id", ondelete="SET NULL"))

    tipo: Mapped[TipoQuestao] = mapped_column(coluna_enum(TipoQuestao), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    enunciado: Mapped[str] = mapped_column(Text, nullable=False)
    instrucoes: Mapped[str | None] = mapped_column(Text)

    ordem: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    obrigatoria: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pontuacao_maxima: Mapped[Decimal] = mapped_column(Pontos, default=Decimal("0.00"), nullable=False)

    # Configuracao especifica do tipo. Exemplos:
    #   DESCRITIVA        -> {"min_caracteres": 50, "max_caracteres": 1000}
    #   CHECKBOX          -> {"pontuacao_parcial": true, "penaliza_incorreta": false}
    #   ENCONTRE_ERROS    -> {"quantidade_erros": 7, "max_cliques": 10}
    #   DECISAO_SITUACIONAL -> {"justificativa": "opcional"}
    config: Mapped[dict[str, Any]] = mapped_column(JSONPortavel, default=dict, nullable=False)

    # Conteúdo das estações-jogo da SDQ26 (cena com erros, caminhos, cartas,
    # cadeia de porquês), **com o gabarito**. Fica só no servidor: nenhum
    # schema do participante lê esta coluna; o motor de cada jogo decide o
    # que a tela pode ver a cada jogada (``services.jogos``).
    conteudo_jogo: Mapped[dict[str, Any] | None] = mapped_column(JSONPortavel)

    feedback_correto: Mapped[str | None] = mapped_column(Text)
    feedback_incorreto: Mapped[str | None] = mapped_column(Text)
    explicacao: Mapped[str | None] = mapped_column(Text)

    imagem_path: Mapped[str | None] = mapped_column(String(255))
    video_url: Mapped[str | None] = mapped_column(String(500))

    status: Mapped[StatusConteudo] = mapped_column(
        coluna_enum(StatusConteudo), default=StatusConteudo.RASCUNHO, nullable=False
    )
    versao: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    questao_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("questoes.id", ondelete="SET NULL"), index=True
    )

    # Marca gabaritos que dependem de criterio tecnico da Mallory ainda nao
    # validado pelo SGQ. Bloqueia a publicacao ate a revisao (secao 32).
    revisar_sgq: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    nota_revisao: Mapped[str | None] = mapped_column(Text)

    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    publicado_em: Mapped[datetime | None] = mapped_column(DataHora)
    arquivado_em: Mapped[datetime | None] = mapped_column(DataHora)

    alternativas = relationship(
        "Alternativa",
        back_populates="questao",
        cascade="all, delete-orphan",
        order_by="Alternativa.ordem",
    )
    regioes = relationship(
        "RegiaoInterativa",
        back_populates="questao",
        cascade="all, delete-orphan",
        order_by="RegiaoInterativa.ordem",
    )

    @property
    def correcao_automatica(self) -> bool:
        return self.tipo.correcao_automatica

    @property
    def imagem_url(self) -> str | None:
        """URL assinada e temporaria da imagem do desafio."""
        from app.core.armazenamento import url_imagem_questao

        return url_imagem_questao(self.id, self.imagem_path)

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Questao {self.id} {self.tipo.value} v{self.versao}>"


class Alternativa(Base):
    """Alternativa, item de ordenacao ou par de associacao.

    Os oito tipos de questao compartilham esta tabela. Quais colunas valem
    depende do tipo da questao:

    * MULTIPLA_ESCOLHA / VERDADEIRO_FALSO / DECISAO_SITUACIONAL -> ``correta``
    * CHECKBOX   -> ``correta`` e ``peso`` (pontuacao parcial)
    * ORDENAR_ETAPAS -> ``posicao_correta``
    * ASSOCIACAO -> ``texto`` (coluna A) e ``texto_par`` (coluna B)
    """

    __tablename__ = "alternativas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    questao_id: Mapped[int] = mapped_column(
        ForeignKey("questoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    texto: Mapped[str] = mapped_column(Text, nullable=False)
    texto_par: Mapped[str | None] = mapped_column(Text)
    imagem_path: Mapped[str | None] = mapped_column(String(255))

    correta: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    posicao_correta: Mapped[int | None] = mapped_column(Integer)
    peso: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    feedback: Mapped[str | None] = mapped_column(Text)

    questao = relationship("Questao", back_populates="alternativas")


class RegiaoInterativa(Base):
    """Regiao clicavel do desafio "encontre os erros" (secao 10.2, tipo 5).

    As coordenadas sao **proporcionais** (0 a 1) em relacao a imagem, para que
    o mesmo gabarito funcione em qualquer resolucao, no desktop e no celular.
    """

    __tablename__ = "regioes_interativas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    questao_id: Mapped[int] = mapped_column(
        ForeignKey("questoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    forma: Mapped[FormaRegiao] = mapped_column(
        coluna_enum(FormaRegiao), default=FormaRegiao.CIRCULO, nullable=False
    )

    # Centro da regiao, proporcional.
    x: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    y: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    # Circulo usa raio; retangulo usa largura/altura. Todos proporcionais.
    raio: Mapped[Decimal | None] = mapped_column(Numeric(8, 6))
    largura: Mapped[Decimal | None] = mapped_column(Numeric(8, 6))
    altura: Mapped[Decimal | None] = mapped_column(Numeric(8, 6))

    rotulo: Mapped[str] = mapped_column(String(160), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    explicacao: Mapped[str | None] = mapped_column(Text)
    pontos: Mapped[Decimal] = mapped_column(Pontos, default=Decimal("0.00"), nullable=False)

    questao = relationship("Questao", back_populates="regioes")
