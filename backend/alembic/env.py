"""Ambiente do Alembic.

A URL do banco vem sempre de ``DATABASE_URL`` (nunca do alembic.ini), para que
nenhum segredo fique versionado.
"""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import settings
from app.models import Base  # registra todos os modelos no metadata

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Quanto uma migração espera para conseguir uma tabela em uso (PostgreSQL).
LIMITE_ESPERA_LOCK = "15s"


def _opcoes_comuns() -> dict:
    return {
        "target_metadata": target_metadata,
        "compare_type": True,
        "compare_server_default": True,
        # Faz o autogenerate renderizar app.db.base.JSONPortavel() em vez de
        # perder a variante JSONB.
        "user_module_prefix": "app.db.base.",
        # SQLite nao suporta ALTER TABLE completo; o batch mode contorna isso.
        "render_as_batch": settings.database_url.startswith("sqlite"),
    }


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **_opcoes_comuns(),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    secao = config.get_section(config.config_ini_section) or {}
    secao["sqlalchemy.url"] = settings.database_url
    connectable = engine_from_config(secao, prefix="sqlalchemy.", poolclass=pool.NullPool)

    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            # Uma migração que altera tabela espera ninguém mais estar usando a
            # tabela, e toda consulta nova entra na fila atrás dela. Sem limite,
            # uma conexão esquecida trava o sistema inteiro (09/12/2026). Com o
            # limite, a migração desiste, o deploy falha com erro claro e a
            # próxima tentativa do container tenta de novo.
            connection.exec_driver_sql(f"SET lock_timeout = '{LIMITE_ESPERA_LOCK}'")
            # SET de sessão: continua valendo depois do commit, e o commit
            # deixa a conexão sem transação aberta para o Alembic começar a dele.
            connection.commit()
        context.configure(connection=connection, **_opcoes_comuns())
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
