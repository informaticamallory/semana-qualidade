"""bloqueio manual de desafio pela gestão

Acrescenta ``desafios_diarios.bloqueado_manualmente_em``: enquanto preenchido,
a estação fica fechada mesmo depois da data programada. Nenhum dado existente
muda — todas as estações seguem como estavam.

Revision ID: 0003_bloqueio_desafio
Revises: 0002_permissoes_podio
Create Date: 2026-11-05 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.db.base  # noqa: F401  (tipos usados nas colunas)
from alembic import op

revision: str = "0003_bloqueio_desafio"
down_revision: str | None = "0002_permissoes_podio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("desafios_diarios") as tabela:
        tabela.add_column(
            sa.Column("bloqueado_manualmente_em", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("desafios_diarios") as tabela:
        tabela.drop_column("bloqueado_manualmente_em")
