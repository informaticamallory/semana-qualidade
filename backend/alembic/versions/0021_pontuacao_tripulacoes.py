"""pontuação das tripulações (a planilha passa para a plataforma)

Pedido do cliente (07/12/2026): na área da gestão, uma página de tripulação
preenchida com as realizações das dinâmicas das equipes, como a planilha
"Pontuação das Tripulações · #SDQ26". Tudo é digitado pela gestão.

* ``tripulacoes_parametros``: prazos e pesos, um por campanha;
* ``tripulacoes_registros``: uma linha por tripulação e campanha.

Revision ID: 0021_pontuacao_tripulacoes
Revises: 0020_anexo_da_ideia
Create Date: 2026-12-07 18:30:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_pontuacao_tripulacoes"
down_revision: str | None = "0020_anexo_da_ideia"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tripulacoes_parametros",
        sa.Column("campanha_id", sa.Integer(), nullable=False),
        sa.Column("prazo_segundou", sa.Date(), nullable=True),
        sa.Column("inicio_dinamica", sa.Date(), nullable=True),
        sa.Column("prazo_dinamica", sa.Date(), nullable=True),
        sa.Column("peso_participacao", sa.Numeric(6, 2), nullable=False),
        sa.Column("pontos_dinamica", sa.Numeric(6, 2), nullable=False),
        sa.Column("pontos_segundou", sa.Numeric(6, 2), nullable=False),
        sa.Column("estacoes_por_colaborador", sa.Integer(), nullable=False),
        sa.Column("atualizado_por_id", sa.Integer(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campanha_id"], ["campanhas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["atualizado_por_id"], ["usuarios.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("campanha_id"),
    )
    op.create_table(
        "tripulacoes_registros",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("campanha_id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=10), nullable=False),
        sa.Column("colaboradores", sa.Integer(), nullable=True),
        sa.Column("estacoes_realizadas", sa.Integer(), nullable=True),
        sa.Column("soma_pontos", sa.Numeric(12, 2), nullable=True),
        sa.Column("segundou_postou", sa.Boolean(), nullable=True),
        sa.Column("segundou_data", sa.Date(), nullable=True),
        sa.Column("segundou_metade", sa.Boolean(), nullable=True),
        sa.Column("dinamica_postou", sa.Boolean(), nullable=True),
        sa.Column("dinamica_data", sa.Date(), nullable=True),
        sa.Column("dinamica_metade", sa.Boolean(), nullable=True),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("atualizado_por_id", sa.Integer(), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["campanha_id"], ["campanhas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["atualizado_por_id"], ["usuarios.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("campanha_id", "codigo", name="uq_tripulacao_registro"),
    )
    op.create_index(
        "ix_tripulacoes_registros_campanha_id", "tripulacoes_registros", ["campanha_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_tripulacoes_registros_campanha_id", table_name="tripulacoes_registros")
    op.drop_table("tripulacoes_registros")
    op.drop_table("tripulacoes_parametros")
