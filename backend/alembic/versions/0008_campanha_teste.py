"""campanha de teste: cópia de uma campanha que só a gestão joga

* ``campanhas.eh_teste``: marca a cópia. Nenhum colaborador é inscrito nela,
  e ela não aparece na jornada, no passaporte nem no ranking de ninguém;
* ``campanhas.campanha_origem_id``: a campanha real que foi copiada. Se a
  real for excluída, a cópia fica sem origem, mas continua existindo.

As campanhas existentes ficam como estão: nenhuma vira teste.

Revision ID: 0008_campanha_teste
Revises: 0007_areas
Create Date: 2026-12-02 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_campanha_teste"
down_revision: str | None = "0007_areas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("eh_teste", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("campanha_origem_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            "ix_campanhas_campanha_origem_id", ["campanha_origem_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_campanhas_campanha_origem_id_campanhas",
            "campanhas",
            ["campanha_origem_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.drop_constraint("fk_campanhas_campanha_origem_id_campanhas", type_="foreignkey")
        batch_op.drop_index("ix_campanhas_campanha_origem_id")
        batch_op.drop_column("campanha_origem_id")
        batch_op.drop_column("eh_teste")
