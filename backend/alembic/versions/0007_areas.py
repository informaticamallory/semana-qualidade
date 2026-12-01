"""áreas: agrupamento de setores para o ranking

* ``areas``: Administrativo, Fábrica, Logística… definidas pelo Superadmin;
* ``setores.area_id``: a área de cada setor. Vazio até alguém ligar.

Nada existente muda: os setores atuais ficam sem área.

Revision ID: 0007_areas
Revises: 0006_partidas_jogos
Create Date: 2026-12-01 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_areas"
down_revision: str | None = "0006_partidas_jogos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "areas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(length=120), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("nome", name="uq_areas_nome"),
    )
    with op.batch_alter_table("setores", schema=None) as batch_op:
        batch_op.add_column(sa.Column("area_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_setores_area_id", ["area_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_setores_area_id_areas", "areas", ["area_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("setores", schema=None) as batch_op:
        batch_op.drop_constraint("fk_setores_area_id_areas", type_="foreignkey")
        batch_op.drop_index("ix_setores_area_id")
        batch_op.drop_column("area_id")
    op.drop_table("areas")
