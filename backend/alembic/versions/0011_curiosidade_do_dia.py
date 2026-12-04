"""curiosidade do dia

* ``estacoes.curiosidade``: o "Você sabia?" mostrado na tela inicial no dia
  em que a estação abre;
* ``campanhas.curiosidade_encerramento``: o do último dia, sem estação nova.

As duas começam vazias: vazio mostra a sugestão do sistema
(``app.services.curiosidades``). Nada existente muda.

Revision ID: 0011_curiosidade_do_dia
Revises: 0010_matricula_sem_prefixo_00
Create Date: 2026-12-04 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_curiosidade_do_dia"
down_revision: str | None = "0010_matricula_sem_prefixo_00"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("estacoes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("curiosidade", sa.Text(), nullable=True))
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("curiosidade_encerramento", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.drop_column("curiosidade_encerramento")
    with op.batch_alter_table("estacoes", schema=None) as batch_op:
        batch_op.drop_column("curiosidade")
