"""regras da SDQ26: desempate do dossiê e revisão desligável

* ``ranking_homologado`` passa a guardar os critérios de desempate do dossiê
  (estações concluídas, notas máximas, itens afetados no Contra o Relógio) e
  se a posição foi decidida por sorteio na homologação;
* ``campanhas.permite_revisao`` permite desligar a revisão ("refazer só para
  aprender"). Começa ligada, como sempre funcionou.

Nenhum dado existente muda de significado.

Revision ID: 0004_regras_sdq26
Revises: 0003_bloqueio_desafio
Create Date: 2026-11-30 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.db.base  # noqa: F401  (tipos usados nas colunas)
from alembic import op

revision: str = "0004_regras_sdq26"
down_revision: str | None = "0003_bloqueio_desafio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("ranking_homologado") as tabela:
        tabela.add_column(
            sa.Column("estacoes_concluidas", sa.Integer(), nullable=False, server_default="0")
        )
        tabela.add_column(
            sa.Column("notas_maximas", sa.Integer(), nullable=False, server_default="0")
        )
        tabela.add_column(sa.Column("itens_afetados", sa.Numeric(12, 2), nullable=True))
        tabela.add_column(
            sa.Column(
                "desempate_por_sorteio",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    with op.batch_alter_table("campanhas") as tabela:
        tabela.add_column(
            sa.Column(
                "permite_revisao", sa.Boolean(), nullable=False, server_default=sa.true()
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("campanhas") as tabela:
        tabela.drop_column("permite_revisao")

    with op.batch_alter_table("ranking_homologado") as tabela:
        tabela.drop_column("desempate_por_sorteio")
        tabela.drop_column("itens_afetados")
        tabela.drop_column("notas_maximas")
        tabela.drop_column("estacoes_concluidas")
