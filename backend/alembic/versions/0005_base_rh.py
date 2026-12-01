"""base de colaboradores do RH para o primeiro acesso

Cria ``base_colaboradores`` (quem pode criar o próprio cadastro, com o código
de conferência da data de nascimento e do CPF, nunca os dados em si) e
``tentativas_identificacao`` (limite de tentativas por aparelho).

Revision ID: 0005_base_rh
Revises: 0004_regras_sdq26
Create Date: 2026-11-30 11:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.db.base  # noqa: F401  (tipos usados nas colunas)
from alembic import op

revision: str = "0005_base_rh"
down_revision: str | None = "0004_regras_sdq26"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "base_colaboradores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("matricula", sa.String(length=32), nullable=False),
        sa.Column("nome_completo", sa.String(length=160), nullable=False),
        sa.Column(
            "setor_id",
            sa.Integer(),
            sa.ForeignKey("setores.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "turno_id",
            sa.Integer(),
            sa.ForeignKey("turnos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verificador_hash", sa.String(length=255), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("tentativas", sa.Integer(), nullable=False),
        sa.Column("bloqueado_ate", sa.DateTime(timezone=True), nullable=True),
        sa.Column("carregado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_base_colaboradores_matricula", "base_colaboradores", ["matricula"], unique=True
    )

    op.create_table(
        "tentativas_identificacao",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ip", sa.String(length=64), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_tentativas_identificacao_ip_em", "tentativas_identificacao", ["ip", "criado_em"]
    )


def downgrade() -> None:
    op.drop_index("ix_tentativas_identificacao_ip_em", table_name="tentativas_identificacao")
    op.drop_table("tentativas_identificacao")
    op.drop_index("ix_base_colaboradores_matricula", table_name="base_colaboradores")
    op.drop_table("base_colaboradores")
