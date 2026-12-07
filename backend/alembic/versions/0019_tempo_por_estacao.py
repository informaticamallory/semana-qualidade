"""tempo por estação (até 2 minutos), critério de desempate

Pedido do cliente (07/12/2026): a gestão (Superadmin e Gestor) pode definir
um tempo de até 2 minutos em cada estação. O tempo corre a partir do
"Começar"; ao acabar, a estação encerra e vale o que foi feito. O tempo gasto
entra no desempate do ranking depois das estações com nota máxima.

* ``estacoes.tempo_limite_segundos``: o limite da estação (vazio = sem tempo);
* ``partidas.tempo_limite_segundos`` e ``partidas.cronometro_desde``: o limite
  que valeu para aquela partida e quando o relógio começou. Ficam gravados na
  partida para que mudar a estação depois não mude uma partida já começada;
* ``ranking_homologado.tempo_segundos``: o critério, congelado na homologação.

Nada muda para as partidas que já existem: todas ficam sem tempo.

Revision ID: 0019_tempo_por_estacao
Revises: 0018_decidir_caso_novo
Create Date: 2026-12-07 16:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019_tempo_por_estacao"
down_revision: str | None = "0018_decidir_caso_novo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("estacoes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tempo_limite_segundos", sa.Integer(), nullable=True))
    with op.batch_alter_table("partidas", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tempo_limite_segundos", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("cronometro_desde", sa.DateTime(timezone=True), nullable=True)
        )
    with op.batch_alter_table("ranking_homologado", schema=None) as batch_op:
        batch_op.add_column(sa.Column("tempo_segundos", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ranking_homologado", schema=None) as batch_op:
        batch_op.drop_column("tempo_segundos")
    with op.batch_alter_table("partidas", schema=None) as batch_op:
        batch_op.drop_column("cronometro_desde")
        batch_op.drop_column("tempo_limite_segundos")
    with op.batch_alter_table("estacoes", schema=None) as batch_op:
        batch_op.drop_column("tempo_limite_segundos")
