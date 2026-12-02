"""Áreas, setores e turnos."""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Area(Base, TimestampMixin):
    """Agrupamento de setores para o ranking (ex.: Administrativo, Fábrica).

    A planilha do RH traz só o setor; a área de cada setor é definida pelo
    Superadmin. Setor sem área fica fora do ranking por área até ser ligado.
    """

    __tablename__ = "areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Area {self.nome!r}>"


class Setor(Base, TimestampMixin):
    __tablename__ = "setores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Excluir a área deixa o setor sem área; nada mais muda.
    area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id", ondelete="SET NULL"), index=True
    )

    # Tripulação escolhida pela gestão (TRIP01…TRIP19, ou "FORA" para tirar o
    # setor de todas). Vazio segue a arte (``services.tripulacoes``).
    tripulacao: Mapped[str | None] = mapped_column(String(10))

    area = relationship("Area", lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Setor {self.nome!r}>"


class NomeTripulacao(Base, TimestampMixin):
    """Nome dado pela gestão a uma das 19 tripulações.

    Só existe linha para a tripulação renomeada; as demais usam o nome da
    arte, que fica no código.
    """

    __tablename__ = "tripulacoes"

    codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    nome: Mapped[str] = mapped_column(String(160), nullable=False)

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<NomeTripulacao {self.codigo} {self.nome!r}>"


class Turno(Base, TimestampMixin):
    __tablename__ = "turnos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover - auxilio de depuracao
        return f"<Turno {self.nome!r}>"
