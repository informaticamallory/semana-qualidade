"""Engine, fabrica de sessoes e dependencia de sessao do FastAPI."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _criar_engine() -> Engine:
    url = settings.database_url
    if url.startswith("sqlite"):
        # check_same_thread=False permite o uso pelo TestClient do FastAPI.
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
            future=True,
        )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        pool_recycle=1800,
        future=True,
    )


engine = _criar_engine()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@event.listens_for(Engine, "connect")
def _ativar_chaves_estrangeiras_sqlite(dbapi_connection, connection_record) -> None:  # noqa: ANN001
    """O SQLite ignora FOREIGN KEY por padrao; os testes precisam delas ativas."""
    if engine.dialect.name != "sqlite":
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_db() -> Iterator[Session]:
    """Dependencia do FastAPI: uma sessao por requisicao, sempre fechada."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
