"""ranking oculto para os participantes, na hora ou programado

Pedido do cliente (09/12/2026): na aba Ranking, a gestão mostra ou oculta o
ranking para os participantes (e o telão), ou programa a hora de ocultar e,
se quiser, a de mostrar de novo.

* ``ranking_oculto``: oculto agora, até a gestão mudar;
* ``ranking_ocultar_em`` / ``ranking_mostrar_em``: o período programado.

Revision ID: 0022_ranking_oculto
Revises: 0021_pontuacao_tripulacoes
Create Date: 2026-12-09 17:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022_ranking_oculto"
down_revision: str | None = "0021_pontuacao_tripulacoes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "ranking_oculto", sa.Boolean(), server_default=sa.false(), nullable=False
            )
        )
        batch_op.add_column(
            sa.Column("ranking_ocultar_em", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("ranking_mostrar_em", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.drop_column("ranking_mostrar_em")
        batch_op.drop_column("ranking_ocultar_em")
        batch_op.drop_column("ranking_oculto")
