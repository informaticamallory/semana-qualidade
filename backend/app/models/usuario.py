"""Usuarios, codigos de ativacao, sessoes e auditoria."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora, JSONPortavel, TimestampMixin, coluna_enum
from app.models.enums import PerfilUsuario


class Usuario(Base, TimestampMixin):
    """Colaborador da Mallory.

    A matricula (RE) e **texto**, para preservar zeros a esquerda, e e a
    identidade de login. Superadmin e Gestor da Qualidade sao perfis
    administrativos: nao pontuam no ranking nem entram nos numeros. Toda conta
    nasce como participante.

    A excecao e o "modo colaborador" do Gestor da Qualidade: ele joga a
    campanha real para ter o proprio passaporte, mas continua fora do
    ranking, dos indicadores e dos relatorios (``consulta_participantes`` so
    conta o perfil participante).
    """

    __tablename__ = "usuarios"

    # Por requisicao, nunca gravado: ``deps.usuario_atual`` liga quando o
    # Gestor da Qualidade manda o cabecalho do modo colaborador. A sessao do
    # banco e de cada requisicao, entao o valor nao vaza para outra.
    modo_colaborador = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    matricula: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    nome_completo: Mapped[str] = mapped_column(String(160), nullable=False)
    perfil: Mapped[PerfilUsuario] = mapped_column(
        coluna_enum(PerfilUsuario), default=PerfilUsuario.COLABORADOR, nullable=False
    )

    setor_id: Mapped[int | None] = mapped_column(ForeignKey("setores.id", ondelete="SET NULL"))
    turno_id: Mapped[int | None] = mapped_column(ForeignKey("turnos.id", ondelete="SET NULL"))

    senha_hash: Mapped[str | None] = mapped_column(String(255))
    senha_definida_em: Mapped[datetime | None] = mapped_column(DataHora)

    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ultimo_acesso_em: Mapped[datetime | None] = mapped_column(DataHora)

    # Bloqueio progressivo de login (secao 25).
    tentativas_login: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DataHora)

    # Foto de perfil (secao 5.1). Caminho relativo dentro de STORAGE_DIR.
    foto_path: Mapped[str | None] = mapped_column(String(255))
    ocultar_foto_ranking: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Avaliador de ideias: o participante continua participante e também dá
    # nota na Ideia que Vale. So o Superadmin liga (ver ``avaliador_de_ideias``).
    avalia_ideias: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    setor = relationship("Setor", lazy="joined")
    turno = relationship("Turno", lazy="joined")

    @property
    def conta_ativada(self) -> bool:
        return self.senha_hash is not None

    @property
    def foto_url(self) -> str | None:
        """URL assinada e temporaria da foto, ou None para usar o avatar padrao."""
        from app.core.armazenamento import url_foto

        return url_foto(self.id, self.foto_path)

    @property
    def administrativo(self) -> bool:
        return self.perfil in (PerfilUsuario.ADMIN, PerfilUsuario.SGQ)

    @property
    def participa(self) -> bool:
        """Só o participante entra no ranking, nos indicadores e na premiação."""
        return self.perfil is PerfilUsuario.COLABORADOR

    @property
    def avaliador_de_ideias(self) -> bool:
        """Participante com a marcação: dá nota na Ideia que Vale, sem ser gestão."""
        return self.avalia_ideias and self.perfil is PerfilUsuario.COLABORADOR

    @property
    def pode_modo_colaborador(self) -> bool:
        """Gestor da Qualidade: pode jogar a campanha real, fora dos números."""
        return self.perfil is PerfilUsuario.SGQ

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Usuario {self.matricula} {self.nome_completo!r}>"


class CodigoAtivacao(Base):
    """Codigo de uso unico para o primeiro acesso.

    O valor em claro e devolvido **uma unica vez** a quem gera o codigo. No
    banco fica apenas o hash, de modo que nem o administrador consegue
    recupera-lo depois (secao 20.5).
    """

    __tablename__ = "codigos_ativacao"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    codigo_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    expira_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    usado_em: Mapped[datetime | None] = mapped_column(DataHora)
    invalidado_em: Mapped[datetime | None] = mapped_column(DataHora)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    usuario = relationship("Usuario", foreign_keys=[usuario_id])


class SessaoRefresh(Base):
    """Refresh token persistido, para permitir revogacao real."""

    __tablename__ = "sessoes_refresh"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    expira_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    revogado_em: Mapped[datetime | None] = mapped_column(DataHora)
    substituido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("sessoes_refresh.id", ondelete="SET NULL")
    )
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(64))
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)


class LogAuditoria(Base):
    """Trilha de auditoria de acoes administrativas (secoes 13.5 e 25)."""

    __tablename__ = "logs_auditoria"
    __table_args__ = (
        Index("ix_logs_auditoria_entidade", "entidade", "entidade_id"),
        Index("ix_logs_auditoria_criado_em", "criado_em"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    acao: Mapped[str] = mapped_column(String(80), nullable=False)
    entidade: Mapped[str] = mapped_column(String(80), nullable=False)
    entidade_id: Mapped[int | None] = mapped_column(Integer)
    campanha_id: Mapped[int | None] = mapped_column(Integer)
    descricao: Mapped[str | None] = mapped_column(Text)
    dados_anteriores: Mapped[dict[str, Any] | None] = mapped_column(JSONPortavel)
    dados_novos: Mapped[dict[str, Any] | None] = mapped_column(JSONPortavel)
    ip: Mapped[str | None] = mapped_column(String(64))
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    usuario = relationship("Usuario", lazy="joined")
