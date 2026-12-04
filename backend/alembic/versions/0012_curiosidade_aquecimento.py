"""curiosidade de aquecimento

* ``campanhas.curiosidade_aquecimento``: o recado da tela inicial antes da
  primeira estação abrir. Opcional e sem sugestão: vazio, nada aparece.

Começa vazia, então nenhuma campanha existente muda.

Revision ID: 0012_curiosidade_aquecimento
Revises: 0011_curiosidade_do_dia
Create Date: 2026-12-04 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_curiosidade_aquecimento"
down_revision: str | None = "0011_curiosidade_do_dia"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("curiosidade_aquecimento", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.drop_column("curiosidade_aquecimento")
