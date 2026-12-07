"""anexo da ideia: uma imagem ou um PDF, opcional

Pedido do cliente (07/12/2026): na Ideia que Vale, um botão para anexar uma
imagem ou um PDF ao sugerir um projeto. Opcional, até 10 MB.

* ``anexo_path``: caminho no armazenamento (imagem reescrita em WebP; PDF
  como veio, depois de conferido);
* ``anexo_nome``: o nome que a pessoa deu ao arquivo, só para exibir;
* ``anexo_tipo``: ``IMAGEM`` ou ``PDF``;
* ``anexo_tamanho``: em bytes, do arquivo gravado.

Ideias que já existem ficam sem anexo.

Revision ID: 0020_anexo_da_ideia
Revises: 0019_tempo_por_estacao
Create Date: 2026-12-07 18:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020_anexo_da_ideia"
down_revision: str | None = "0019_tempo_por_estacao"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("sugestoes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("anexo_path", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("anexo_nome", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("anexo_tipo", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("anexo_tamanho", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sugestoes", schema=None) as batch_op:
        batch_op.drop_column("anexo_tamanho")
        batch_op.drop_column("anexo_tipo")
        batch_op.drop_column("anexo_nome")
        batch_op.drop_column("anexo_path")
