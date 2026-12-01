"""partida única por estação e estações-jogo da SDQ26

* ``partidas``: a passagem única de cada participante por cada estação, com o
  estado dos jogos guardado no servidor;
* ``questoes.conteudo_jogo``: conteúdo das estações-jogo, com o gabarito, que
  nunca vai para o navegador;
* ``sugestoes.onde`` e ``sugestoes.problema``: campos da Ideia que Vale.

Nada existente muda: perguntas e sugestões antigas ficam com os campos novos
vazios.

Revision ID: 0006_partidas_jogos
Revises: 0005_base_rh
Create Date: 2026-11-30 14:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

import app.db.base  # noqa: F401  (tipos usados nas colunas)
from alembic import op
from app.db.base import JSONPortavel

revision: str = "0006_partidas_jogos"
down_revision: str | None = "0005_base_rh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "partidas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campanha_id",
            sa.Integer(),
            sa.ForeignKey("campanhas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "estacao_id",
            sa.Integer(),
            sa.ForeignKey("estacoes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "questao_id",
            sa.Integer(),
            sa.ForeignKey("questoes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_fim", sa.String(length=40), nullable=True),
        sa.Column("estado", JSONPortavel(), nullable=False),
        sa.Column("eventos", JSONPortavel(), nullable=False),
        sa.UniqueConstraint(
            "campanha_id", "usuario_id", "estacao_id", name="uq_partida_estacao"
        ),
    )
    op.create_index("ix_partidas_campanha_id", "partidas", ["campanha_id"])
    op.create_index("ix_partidas_usuario_id", "partidas", ["usuario_id"])
    op.create_index("ix_partidas_estacao_id", "partidas", ["estacao_id"])

    with op.batch_alter_table("questoes") as tabela:
        tabela.add_column(sa.Column("conteudo_jogo", JSONPortavel(), nullable=True))

    with op.batch_alter_table("sugestoes") as tabela:
        tabela.add_column(sa.Column("onde", sa.String(length=200), nullable=True))
        tabela.add_column(sa.Column("problema", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sugestoes") as tabela:
        tabela.drop_column("problema")
        tabela.drop_column("onde")

    with op.batch_alter_table("questoes") as tabela:
        tabela.drop_column("conteudo_jogo")

    op.drop_index("ix_partidas_estacao_id", table_name="partidas")
    op.drop_index("ix_partidas_usuario_id", table_name="partidas")
    op.drop_index("ix_partidas_campanha_id", table_name="partidas")
    op.drop_table("partidas")
