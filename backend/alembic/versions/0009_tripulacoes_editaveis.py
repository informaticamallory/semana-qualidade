"""tripulações editáveis pela gestão

* ``tripulacoes``: nome dado pela gestão a uma das 19 tripulações. Só a
  tripulação renomeada tem linha; as outras seguem o nome da arte;
* ``setores.tripulacao``: tripulação escolhida para o setor (TRIP01…TRIP19,
  ou "FORA"). Vazio segue a arte.

Nada existente muda: todos os setores continuam seguindo a arte.

Revision ID: 0009_tripulacoes_editaveis
Revises: 0008_campanha_teste
Create Date: 2026-12-02 18:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_tripulacoes_editaveis"
down_revision: str | None = "0008_campanha_teste"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tripulacoes",
        sa.Column("codigo", sa.String(length=10), primary_key=True),
        sa.Column("nome", sa.String(length=160), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
    )
    with op.batch_alter_table("setores", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tripulacao", sa.String(length=10), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("setores", schema=None) as batch_op:
        batch_op.drop_column("tripulacao")
    op.drop_table("tripulacoes")
