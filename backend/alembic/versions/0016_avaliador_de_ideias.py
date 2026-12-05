"""avaliador de ideias (participante que também dá nota na Ideia que Vale)

* ``usuarios.avalia_ideias``: marcação que só o Superadmin liga. A pessoa
  continua Participante (jornada, ranking, premiação) e ganha só a tela de
  Ideias para dar nota, a partir do dia seguinte ao prazo das ideias. Não
  escolhe as melhores e não avalia a própria ideia.

Pedido do cliente (04/12/2026). Todas as contas começam sem a marcação.

Revision ID: 0016_avaliador_de_ideias
Revises: 0015_prazo_das_ideias
Create Date: 2026-12-04 20:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_avaliador_de_ideias"
down_revision: str | None = "0015_prazo_das_ideias"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("usuarios", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "avalia_ideias", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("usuarios", schema=None) as batch_op:
        batch_op.drop_column("avalia_ideias")
