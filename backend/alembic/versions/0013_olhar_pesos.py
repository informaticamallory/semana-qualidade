"""Olhar de Qualidade: pesos dos erros e desconto do clique errado

Nova pontuação da estação Perceber (Especificação TI, 03/12/2026): cada erro
vale pelo nível (fácil 1, médio 2, difícil 3) e cada clique errado tira 2
pontos. As regras estão no motor (``app.services.jogos.cena``); esta migração
leva os pesos para o conteúdo que já está gravado em ``questoes.conteudo_jogo``
nas campanhas existentes (o arquivo ``perceber.json`` só vale para as novas):

* ``peso`` em cada erro, achado pelo código da cena e pelo título; erro que
  não está na tabela fica como está (o motor conta 1);
* ``desconto_clique_errado: 2`` no conteúdo, se ainda não houver;
* o texto de apresentação (da pergunta e do desafio) só muda onde ainda é o
  texto original, palavra por palavra: o que a gestão editou fica como está.

A tabela está repetida aqui de propósito: a migração precisa continuar dando o
mesmo resultado mesmo que o conteúdo do app mude depois. Pontos de partidas já
terminadas não são recalculados.

Revision ID: 0013_olhar_pesos
Revises: 0012_curiosidade_aquecimento
Create Date: 2026-12-04 15:00:00
"""

from __future__ import annotations

import copy
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_olhar_pesos"
down_revision: str | None = "0012_curiosidade_aquecimento"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PESOS = {
    "fabrica": {
        "Copo trincado seguindo na linha": 2,
        "Caixa reprovada no palete de aprovados": 2,
        "Paquímetro com calibração vencida": 1,
        "Instrução de trabalho rasgada e manchada": 1,
        "Ferramentas e peças no chão": 1,
        "Caixa molhada no estoque": 2,
        "Política da Qualidade incorreta": 3,
    },
    "escritorio": {
        "Duas revisões do mesmo procedimento em uso": 2,
        "Indicador parado em janeiro": 2,
        "Documento controlado salvo em pasta pessoal": 3,
        "Ação corretiva com prazo vencido": 2,
        "Documento sem tarja de cópia controlada": 3,
        "Política da Qualidade incorreta": 3,
        "Materiais desorganizados no chão": 1,
    },
}
DESCONTO = 2

TEXTO_ANTIGO = (
    "Encontre os erros: cada cena tem 7 situações que comprometem a Qualidade. "
    "Você tem 8 cliques e não há tempo. Escolha Fábrica ou Escritório."
)
TEXTO_NOVO = (
    "Encontre os erros: cada cena tem 7 situações que comprometem a Qualidade. "
    "Os erros mais difíceis de perceber valem mais. Você tem 8 cliques, cada clique "
    "errado tira 2 pontos, e não há tempo. Escolha Fábrica ou Escritório."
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


def _com_pesos(conteudo: dict) -> dict:
    novo = copy.deepcopy(conteudo)
    novo.setdefault("desconto_clique_errado", DESCONTO)
    if novo.get("mensagem_apresentacao") == TEXTO_ANTIGO:
        novo["mensagem_apresentacao"] = TEXTO_NOVO
    for cena in novo.get("cenas", []):
        tabela = PESOS.get(cena.get("codigo"), {})
        for erro in cena.get("erros", []):
            peso = tabela.get(erro.get("titulo"))
            if peso is not None and "peso" not in erro:
                erro["peso"] = peso
    return novo


def upgrade() -> None:
    conexao = op.get_bind()
    linhas = conexao.execute(
        sa.select(questoes.c.id, questoes.c.enunciado, questoes.c.conteudo_jogo).where(
            questoes.c.tipo == "CENA_COM_ERROS"
        )
    ).all()
    for id_, enunciado, conteudo in linhas:
        if not isinstance(conteudo, dict):
            continue
        valores: dict = {}
        novo = _com_pesos(conteudo)
        if novo != conteudo:
            valores["conteudo_jogo"] = novo
        if enunciado == TEXTO_ANTIGO:
            valores["enunciado"] = TEXTO_NOVO
        if valores:
            conexao.execute(questoes.update().where(questoes.c.id == id_).values(**valores))
            print(f"[0013] questão {id_}: pesos do Olhar de Qualidade aplicados.")

    conexao.execute(
        desafios.update()
        .where(desafios.c.mensagem_apresentacao == TEXTO_ANTIGO)
        .values(mensagem_apresentacao=TEXTO_NOVO)
    )


def downgrade() -> None:
    # Os pesos ficam: sem eles o motor conta 1 por erro, e o desconto é o
    # padrão do motor. Não há o que desfazer com segurança nos dados.
    pass
