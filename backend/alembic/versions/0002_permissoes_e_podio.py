"""perfis administrativos fora da jornada e podio configuravel

Superadmin (ADMIN) e Gestor da Qualidade (SGQ) passam a ser perfis
exclusivamente administrativos. As inscricoes que eles ja tinham sao
desativadas, nao apagadas: os lancamentos de pontos continuam no ledger e
voltam a contar se a pessoa for rebaixada para participante.

Revision ID: 0002_permissoes_podio
Revises: 57c82e33a5fa
Create Date: 2026-11-04 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_permissoes_podio"
down_revision: str | None = "57c82e33a5fa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("campanhas") as tabela:
        tabela.add_column(
            sa.Column("posicoes_podio", sa.Integer(), server_default="3", nullable=False)
        )

    op.get_bind().execute(
        sa.text(
            """
            UPDATE inscricoes
               SET ativa = :falso
             WHERE usuario_id IN (
                   SELECT id FROM usuarios WHERE perfil IN ('ADMIN', 'SGQ')
             )
            """
        ),
        {"falso": False},
    )


def downgrade() -> None:
    # As inscricoes desativadas nao sao reativadas aqui: nao ha como saber
    # quais estavam ativas antes. Reative pela promocao/rebaixamento.
    with op.batch_alter_table("campanhas") as tabela:
        tabela.drop_column("posicoes_podio")
