"""prazo das ideias (Ideia que Vale)

* ``campanhas.sugestoes_ate``: último dia (horário de Brasília) para enviar a
  Ideia que Vale. Depois dele o servidor recusa o envio e a tela fecha o
  formulário; vazio = sem prazo próprio.

Pedido do cliente (04/12/2026): na Semana da Qualidade 2026 (07 a 11/12) as
ideias vão até 10/12, porque no dia 11 a equipe avalia. A migração já põe
10/12/2026 nas campanhas que terminam em 11/12/2026; a gestão muda na tela
da campanha. Nas demais o campo fica vazio e nada muda.

Revision ID: 0015_prazo_das_ideias
Revises: 0014_ideia_opcional
Create Date: 2026-12-04 19:00:00
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa

from alembic import op

revision: str = "0015_prazo_das_ideias"
down_revision: str | None = "0014_ideia_opcional"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

campanhas = sa.table(
    "campanhas",
    sa.column("data_fim", sa.Date),
    sa.column("sugestoes_ate", sa.Date),
)


def upgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("sugestoes_ate", sa.Date(), nullable=True))
    op.get_bind().execute(
        campanhas.update()
        .where(campanhas.c.data_fim == date(2026, 12, 11))
        .values(sugestoes_ate=date(2026, 12, 10))
    )


def downgrade() -> None:
    with op.batch_alter_table("campanhas", schema=None) as batch_op:
        batch_op.drop_column("sugestoes_ate")
