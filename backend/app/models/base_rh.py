"""Base de colaboradores do RH, usada no primeiro acesso.

Quem está aqui pode criar o próprio cadastro: informa matrícula, data de
nascimento e os 5 primeiros dígitos do CPF, e o sistema confere com a base
antes de deixar criar a senha (o mesmo modelo do sistema de sorteios).

A data de nascimento e o CPF **nunca são gravados**. Fica só o código de
conferência: Argon2 sobre um HMAC com a chave ``BASE_RH_CHAVE`` do ``.env``.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, DataHora


class BaseColaborador(Base):
    __tablename__ = "base_colaboradores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Texto, como em ``usuarios``: preserva os zeros à esquerda do crachá.
    matricula: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    nome_completo: Mapped[str] = mapped_column(String(160), nullable=False)
    setor_id: Mapped[int | None] = mapped_column(ForeignKey("setores.id", ondelete="SET NULL"))
    # Sem turno na base, a pessoa escolhe o turno ao criar a senha.
    turno_id: Mapped[int | None] = mapped_column(ForeignKey("turnos.id", ondelete="SET NULL"))

    verificador_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Tentativas erradas de conferência desta matrícula.
    tentativas: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DataHora)

    carregado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)

    setor = relationship("Setor", lazy="joined")
    turno = relationship("Turno", lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<BaseColaborador {self.matricula}>"


class TentativaIdentificacao(Base):
    """Conferência errada no primeiro acesso, por aparelho (IP).

    Complementa o limite por matrícula: segura quem tenta muitas matrículas a
    partir do mesmo lugar. Linhas antigas são apagadas a cada nova tentativa.
    """

    __tablename__ = "tentativas_identificacao"
    __table_args__ = (Index("ix_tentativas_identificacao_ip_em", "ip", "criado_em"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ip: Mapped[str] = mapped_column(String(64), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DataHora, nullable=False)
