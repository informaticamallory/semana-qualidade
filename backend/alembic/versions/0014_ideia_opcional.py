"""Ideia que Vale opcional: texto de apresentação da estação Melhorar

A Qualidade decidiu (04/12/2026) que a Ideia que Vale não é mais obrigatória:
a estação Melhorar conclui com o jogo "Por quê, por quê?" e a ideia, se vier,
continua sendo avaliada e com nota no ranking. A regra está no código
(``services.respostas.atualizar_progresso`` e ``services.partidas.inicios``);
esta migração só troca o texto de apresentação, que dizia "as duas
obrigatórias" e anunciava o prêmio da melhor ideia:

* no desafio (``desafios_diarios.mensagem_apresentacao``), na pergunta do jogo
  (``questoes.enunciado``) e no conteúdo dela (``conteudo_jogo``);
* só onde ainda é um dos textos originais, palavra por palavra: o que a
  gestão editou fica como está. São dois: o do conteúdo SDQ26 desde o
  primeiro commit e um anterior, achado no banco de desenvolvimento, que
  também anunciava o prêmio.

Estação já concluída continua concluída. Quem jogou e ainda não mandou ideia
passa a ter a estação concluída na próxima vez que o progresso for
recalculado (nova resposta ou ideia); na produção a campanha ainda não
começou.

Revision ID: 0014_ideia_opcional
Revises: 0013_olhar_pesos
Create Date: 2026-12-04 18:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014_ideia_opcional"
down_revision: str | None = "0013_olhar_pesos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEXTOS_ANTIGOS = (
    (
        "Duas partes, as duas obrigatórias para concluir a estação. "
        "Por quê, por quê? vale até 100 pontos (uma tentativa só). "
        "Na Ideia que Vale, a organização avalia e dá a nota, que soma no ranking; "
        "a melhor ideia ainda ganha um prêmio."
    ),
    (
        "Duas partes independentes; faça as duas ou só uma. "
        "Por quê, por quê? vale até 100 pontos (uma tentativa só). "
        "Ideia que Vale é opcional, não vale pontos e concorre ao prêmio de melhor ideia."
    ),
)
TEXTO_NOVO = (
    "Duas partes. Por quê, por quê? vale até 100 pontos (uma tentativa só) "
    "e conclui a estação. A Ideia que Vale é opcional: uma equipe vai avaliar "
    "todas as ideias, e a nota soma no ranking."
)

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
questoes = sa.table(
    "questoes",
    sa.column("id", sa.Integer),
    sa.column("tipo", sa.String),
    sa.column("enunciado", sa.Text),
    sa.column("conteudo_jogo", JSON),
)
desafios = sa.table(
    "desafios_diarios",
    sa.column("id", sa.Integer),
    sa.column("mensagem_apresentacao", sa.Text),
)


def upgrade() -> None:
    conexao = op.get_bind()
    conexao.execute(
        desafios.update()
        .where(desafios.c.mensagem_apresentacao.in_(TEXTOS_ANTIGOS))
        .values(mensagem_apresentacao=TEXTO_NOVO)
    )
    linhas = conexao.execute(
        sa.select(questoes.c.id, questoes.c.enunciado, questoes.c.conteudo_jogo).where(
            questoes.c.tipo == "CADEIA_PORQUES"
        )
    ).all()
    for id_, enunciado, conteudo in linhas:
        valores: dict = {}
        if enunciado in TEXTOS_ANTIGOS:
            valores["enunciado"] = TEXTO_NOVO
        if isinstance(conteudo, dict) and conteudo.get("mensagem_apresentacao") in TEXTOS_ANTIGOS:
            valores["conteudo_jogo"] = {**conteudo, "mensagem_apresentacao": TEXTO_NOVO}
        if valores:
            conexao.execute(questoes.update().where(questoes.c.id == id_).values(**valores))


def downgrade() -> None:
    # Só texto: a regra volta com o código, não com o banco.
    pass
