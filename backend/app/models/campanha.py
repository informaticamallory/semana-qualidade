"""Campanhas, gestores vinculados, estacoes, calendario e passaportes."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, Pontos, TimestampMixin, coluna_enum
from app.models.enums import AtitudeEstacao, PoliticaAtraso, StatusCampanha


class Campanha(Base, TimestampMixin):
    """Edicao da Semana da Qualidade.

    Cada campanha e um universo isolado: pontos, ranking, passaportes e
    conteudos nunca se misturam entre campanhas (secao 15.7 e 15.8).
    """

    __tablename__ = "campanhas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(160), nullable=False)
    tema: Mapped[str | None] = mapped_column(String(255))
    subtitulo: Mapped[str | None] = mapped_column(String(255))
    hashtag: Mapped[str | None] = mapped_column(String(60))
    descricao: Mapped[str | None] = mapped_column(Text)
    mensagem_inicial: Mapped[str | None] = mapped_column(Text)
    mensagem_final: Mapped[str | None] = mapped_column(Text)
    # Curiosidade do último dia (encerramento, sem estação nova). Vazia, vale a
    # sugestão de services.curiosidades.
    curiosidade_encerramento: Mapped[str | None] = mapped_column(Text)
    # Aquecimento: o recado da tela inicial antes da primeira estação abrir.
    # Opcional e sem sugestão: vazio, nada aparece.
    curiosidade_aquecimento: Mapped[str | None] = mapped_column(Text)

    data_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    data_fim: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[StatusCampanha] = mapped_column(
        coluna_enum(StatusCampanha), default=StatusCampanha.RASCUNHO, nullable=False
    )

    # Identidade visual
    logo_path: Mapped[str | None] = mapped_column(String(255))
    # Padrão: identidade SDQ26 (dossiê, seção 8).
    cor_primaria: Mapped[str] = mapped_column(String(9), default="#192744", nullable=False)
    cor_secundaria: Mapped[str] = mapped_column(String(9), default="#FE8F33", nullable=False)
    cor_destaque: Mapped[str] = mapped_column(String(9), default="#FCCB30", nullable=False)

    # Regras de pontuacao (secao 9.5). A politica aplicada a cada resposta fica
    # gravada na propria resposta, preservando o historico se isto mudar.
    politica_atraso: Mapped[PoliticaAtraso] = mapped_column(
        coluna_enum(PoliticaAtraso), default=PoliticaAtraso.DIVISOR_DIAS_MAIS_UM, nullable=False
    )
    permite_resposta_atrasada: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Zero faz da sugestão uma ideia sem pontos, como a "Ideia que Vale" da
    # SDQ26: a gestão escolhe as melhores, mas nada entra no ranking.
    pontuacao_maxima_sugestao: Mapped[Decimal] = mapped_column(
        Pontos, default=Decimal("100.00"), nullable=False
    )
    # Último dia (horário de Brasília) para enviar a Ideia que Vale. Depois
    # dele a equipe avalia; vazio = sem prazo próprio, vale o da estação.
    sugestoes_ate: Mapped[date | None] = mapped_column(Date)
    # Revisão é refazer uma pergunta já respondida só para aprender (nunca
    # pontua). Desligada, vale a regra de partida única por estação.
    permite_revisao: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )

    # Visibilidade de rankings (secao 14.4 e 16)
    ranking_por_setor: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ranking_por_turno: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exibe_setor_no_ranking: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    telao_publico: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Ranking oculto para os participantes e o telão (09/12/2026): agora, até a
    # gestão mudar, ou no período programado (services.visibilidade_ranking).
    # A gestão continua vendo tudo.
    ranking_oculto: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    ranking_ocultar_em: Mapped[datetime | None] = mapped_column(DataHora)
    ranking_mostrar_em: Mapped[datetime | None] = mapped_column(DataHora)
    # Quantas colocações formam o pódio no ranking e no telão.
    posicoes_podio: Mapped[int] = mapped_column(
        Integer, default=3, server_default="3", nullable=False
    )

    # Premiacao (secao 21)
    premiacao_habilitada: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Homologacao (secao 15.2)
    homologada_em: Mapped[datetime | None] = mapped_column(DataHora)
    homologada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL")
    )

    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))

    # Campanha de teste: cópia de uma campanha real que só a gestão joga, para
    # ensaiar respostas, pontos e ranking antes de liberar (services.campanha_teste).
    # Nenhum colaborador é inscrito nela, e ela não aparece para ninguém de fora.
    eh_teste: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    campanha_origem_id: Mapped[int | None] = mapped_column(
        ForeignKey("campanhas.id", ondelete="SET NULL"), index=True
    )

    estacoes = relationship(
        "Estacao",
        back_populates="campanha",
        cascade="all, delete-orphan",
        order_by="Estacao.ordem",
    )
    gestores = relationship(
        "CampanhaGestor", back_populates="campanha", cascade="all, delete-orphan"
    )

    @property
    def homologada(self) -> bool:
        return self.homologada_em is not None

    @property
    def aceita_participacao(self) -> bool:
        return self.status is StatusCampanha.PUBLICADA

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Campanha {self.id} {self.nome!r}>"


class CampanhaGestor(Base):
    """Vinculo entre um gestor SGQ e a campanha sob sua responsabilidade."""

    __tablename__ = "campanha_gestores"
    __table_args__ = (UniqueConstraint("campanha_id", "usuario_id", name="uq_campanha_gestor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    responsavel: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    campanha = relationship("Campanha", back_populates="gestores")
    usuario = relationship("Usuario", lazy="joined")


class Inscricao(Base):
    """Participacao de um colaborador em uma campanha."""

    __tablename__ = "inscricoes"
    __table_args__ = (UniqueConstraint("campanha_id", "usuario_id", name="uq_inscricao"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    usuario = relationship("Usuario", lazy="joined")


class Passaporte(Base):
    """Passaporte da Qualidade: um por colaborador por campanha (secao 26.2)."""

    __tablename__ = "passaportes"
    __table_args__ = (UniqueConstraint("campanha_id", "usuario_id", name="uq_passaporte"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    iniciado_em: Mapped[datetime | None] = mapped_column(DataHora)
    concluido_em: Mapped[datetime | None] = mapped_column(DataHora)
    selo_emitido_em: Mapped[datetime | None] = mapped_column(DataHora)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    usuario = relationship("Usuario", lazy="joined")

    @property
    def concluido(self) -> bool:
        return self.concluido_em is not None


class Estacao(Base, TimestampMixin):
    """Uma das seis estacoes da jornada."""

    __tablename__ = "estacoes"
    __table_args__ = (UniqueConstraint("campanha_id", "ordem", name="uq_estacao_ordem"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False)
    nome: Mapped[str] = mapped_column(String(160), nullable=False)
    atitude: Mapped[AtitudeEstacao] = mapped_column(coluna_enum(AtitudeEstacao), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    mensagem_educativa: Mapped[str | None] = mapped_column(Text)
    # "Você sabia?" da tela inicial no dia em que a estação abre. Vazia, vale a
    # sugestão da atitude (services.curiosidades).
    curiosidade: Mapped[str | None] = mapped_column(Text)
    icone: Mapped[str | None] = mapped_column(String(60))
    ativa: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Tempo da partida, em segundos (o gestor decide); vazio = sem tempo. Conta do
    # "Começar" e entra no desempate do ranking (services.cronometro).
    tempo_limite_segundos: Mapped[int | None] = mapped_column(Integer)

    campanha = relationship("Campanha", back_populates="estacoes")
    desafio = relationship(
        "DesafioDiario", back_populates="estacao", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Estacao {self.ordem} {self.nome!r}>"


class DesafioDiario(Base, TimestampMixin):
    """Programacao de liberacao de uma estacao (secao 8.1).

    Uma estacao tem no maximo um desafio diario. A liberacao pode ocorrer
    automaticamente por data/hora ou manualmente pelo gestor SGQ.
    """

    __tablename__ = "desafios_diarios"
    __table_args__ = (UniqueConstraint("estacao_id", name="uq_desafio_estacao"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    estacao_id: Mapped[int] = mapped_column(
        ForeignKey("estacoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campanha_id: Mapped[int] = mapped_column(
        ForeignKey("campanhas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dia: Mapped[int] = mapped_column(Integer, nullable=False)

    liberar_em: Mapped[datetime] = mapped_column(DataHora, nullable=False, index=True)
    encerrar_em: Mapped[datetime | None] = mapped_column(DataHora)
    liberado_manualmente_em: Mapped[datetime | None] = mapped_column(DataHora)
    # Bloqueio pela gestão: enquanto preenchido, a estação fica fechada mesmo
    # que a data programada já tenha passado. Só "Liberar agora" ou uma nova
    # data de liberação desfazem (ver services.calendario).
    bloqueado_manualmente_em: Mapped[datetime | None] = mapped_column(DataHora)

    aceita_resposta_atrasada: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    mensagem_apresentacao: Mapped[str | None] = mapped_column(Text)
    feedback_educativo: Mapped[str | None] = mapped_column(Text)
    pontuacao_maxima: Mapped[Decimal] = mapped_column(Pontos, default=Decimal("0.00"), nullable=False)

    # Quando abre, se está bloqueado e de quando conta o atraso: tudo em
    # services.calendario, a única fonte dessa regra.
    estacao = relationship("Estacao", back_populates="desafio")
