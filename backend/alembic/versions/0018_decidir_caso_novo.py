"""Caminhos da Decisão: caso novo, com 4 alternativas e até 3 decisões

HTML Caminhos_da_Decisao/index.html (07/12/2026): o caso "O erro que ninguém
viu" foi reescrito. A 1ª cena tem 4 pistas (2 fichas); as cenas têm até 4
alternativas, sorteadas na partida; há uma 3ª decisão (s3, a ficha antiga no
posto) e o final "Decisão de Qualidade" só vale com 100 pontos.

O conteúdo das campanhas novas vem de ``app/conteudo/sdq26/decidir.json``;
esta migração troca o ``conteudo_jogo`` das perguntas que já existem, **no
lugar** (mesma pergunta, mesmo id):

* só onde o conteúdo ainda é o original (as 3 opções da 1ª cena, palavra por
  palavra);
* só se ninguém começou partida nem respondeu: a partida guarda índices de
  cena e de opção do conteúdo, e trocar no meio mudaria o que já foi jogado;
* o texto "Para levar para a rotina" do desafio, só onde ainda é o original.

O conteúdo está repetido aqui de propósito: a migração precisa dar o mesmo
resultado mesmo que o arquivo do app mude depois.

Revision ID: 0018_decidir_caso_novo
Revises: 0017_fazer_por_nivel
Create Date: 2026-12-07 15:00:00
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0018_decidir_caso_novo"
down_revision: str | None = "0017_fazer_por_nivel"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPCOES_ANTIGAS_S1 = [
    "Ficar quieto: ninguém percebeu, e corrigir agora pode me expor.",
    "Comunicar o líder, avaliar o impacto e corrigir.",
    "Corrigir o registro escondido, sem contar a ninguém.",
]
LICAO_ANTIGA = (
    "Erros acontecem com todos. O que define a Qualidade é a decisão depois do erro: comunicar "
    "cedo, tratar a causa e registrar. Esconder transforma um pequeno erro em um grande problema."
)

CONTEUDO = json.loads(
    r"""
{
 "origem": "Caminhos_da_Decisao/index.html (07/12/2026): CASES.erro, ENDS, MK",
 "atitude": "DECIDIR",
 "titulo": "O erro que ninguém viu",
 "teaser": "Você descobre um erro seu que já seguiu adiante. Contar ou deixar quieto?",
 "mensagem_apresentacao": "Cada escolha muda os medidores de Cliente, Prazo, Custo e Confiança. Não existe atalho sem consequência. Leia a situação, use suas fichas para buscar pistas e decida.",
 "feedback_educativo": "Erros acontecem com todos. O que faz a diferença é a decisão depois do erro: corrigir de forma rastreável, avisar quem foi afetado, registrar e tratar a causa. Esconder transforma um erro pequeno em um problema grande.",
 "inicio": "s1",
 "fichas": 2,
 "custo_pista": {
  "pr": -3
 },
 "medidor_inicial": 60,
 "embaralhar_opcoes": true,
 "final_exige_100": {
  "best": "mid"
 },
 "medidores": [
  {
   "codigo": "cl",
   "nome": "Cliente"
  },
  {
   "codigo": "pr",
   "nome": "Prazo"
  },
  {
   "codigo": "cu",
   "nome": "Custo"
  },
  {
   "codigo": "cf",
   "nome": "Confiança"
  }
 ],
 "cenas": {
  "s1": {
   "texto": "Revisando suas tarefas, você percebe que um trabalho seu, feito na semana passada, tinha um erro. Ninguém percebeu ainda.",
   "contexto": "Pode ser uma medida anotada errada na ficha da linha, uma etapa esquecida na montagem ou um valor digitado errado numa planilha.",
   "pistas": [
    {
     "titulo": "Ver o impacto",
     "texto": "Outra área já usou essa informação para tomar uma decisão."
    },
    {
     "titulo": "Consultar o procedimento",
     "texto": "Quem encontra o erro pode corrigir, desde que a alteração fique identificada (o que mudou, quando e por quem) e o erro seja registrado."
    },
    {
     "titulo": "Ver se já aconteceu antes",
     "texto": "O mesmo erro já aconteceu duas vezes este ano, com pessoas diferentes, de áreas diferentes, usando a mesma ficha de registro."
    },
    {
     "titulo": "Perguntar a um colega",
     "texto": "Ele acha que não vale a pena mexer nisso agora, porque o fechamento do mês vai acertar os números."
    }
   ],
   "pergunta": "O que você faz?",
   "opcoes": [
    {
     "texto": "Registrar o erro e esperar o fechamento do mês para corrigir tudo de uma vez, sem retrabalho.",
     "pontos": 0,
     "efeito": {
      "cl": -15,
      "cu": -10,
      "cf": -15
     },
     "consequencia": "Enquanto o fechamento não chegava, outra área tomou uma decisão com base na informação errada, e o problema chegou ao cliente.",
     "proxima": "sq"
    },
    {
     "texto": "Corrigir identificando a alteração, avisar a área que usou a informação e registrar o erro.",
     "pontos": 40,
     "efeito": {
      "pr": -5,
      "cu": -5,
      "cf": 15
     },
     "consequencia": "A outra área ajustou a decisão a tempo, a correção ficou rastreável e o erro ficou registrado. Agora dá para olhar a causa.",
     "proxima": "s2"
    },
    {
     "texto": "Corrigir o valor direto no arquivo, registrar o erro e seguir o trabalho.",
     "pontos": 15,
     "efeito": {
      "cl": -5,
      "cf": -15
     },
     "consequencia": "O erro foi registrado, mas a correção ficou sem identificação. E quem já tinha usado a informação errada continua sem saber.",
     "proxima": "sh"
    },
    {
     "texto": "Corrigir identificando a alteração e avisar a área que usou a informação, que já vai ajustar a decisão.",
     "pontos": 28,
     "efeito": {
      "pr": -5,
      "cf": 5
     },
     "consequencia": "A outra área ajustou a decisão a tempo. Mas o erro não foi registrado: ninguém vai saber que ele aconteceu, nem perceber se ele se repetir.",
     "proxima": "s2"
    }
   ]
  },
  "s2": {
   "texto": "Depois da correção, vem a pergunta: “Como fazer para esse erro não acontecer de novo?”",
   "contexto": "Lembre-se do que você descobriu ao investigar.",
   "pergunta": "O que você propõe?",
   "opcoes": [
    {
     "texto": "Abrir uma ação corretiva para investigar o que, na ficha ou no processo, leva ao erro.",
     "pontos": 35,
     "efeito": {
      "cl": 10,
      "cu": 5,
      "cf": 15
     },
     "consequencia": "A investigação mostrou que um campo da ficha é confuso e leva ao erro, em qualquer área que a use. A ficha foi corrigida.",
     "proxima": "s3"
    },
    {
     "texto": "Abrir uma ação corretiva para retreinar todas as pessoas que preenchem a ficha.",
     "pontos": 24,
     "efeito": {
      "cu": -5,
      "cf": 5
     },
     "consequencia": "O treinamento foi feito com todos, mas a ficha continuou confusa. Com o tempo, o mesmo erro voltou a aparecer, em outra área.",
     "final": "mid"
    },
    {
     "texto": "Abrir uma ação corretiva para incluir uma conferência, feita por outra pessoa, antes de cada entrega.",
     "pontos": 18,
     "efeito": {
      "pr": -10,
      "cu": -10,
      "cf": 5
     },
     "consequencia": "A conferência pegou alguns erros, mas toma tempo toda semana e não acaba com o que causa o erro. Ele continua acontecendo; só é barrado depois.",
     "final": "mid"
    },
    {
     "texto": "Abrir uma ação corretiva para colar, ao lado da ficha, um aviso reforçando a atenção no preenchimento.",
     "pontos": 8,
     "efeito": {
      "cf": 5
     },
     "consequencia": "O aviso chamou a atenção nas primeiras semanas, mas logo virou parte da paisagem. O campo confuso continuou lá, e o erro voltou.",
     "final": "mid"
    }
   ]
  },
  "s3": {
   "texto": "A ficha nova, corrigida, chegou. Mas no seu posto de trabalho ainda tem várias cópias da ficha antiga impressas.",
   "contexto": "A ficha antiga é justamente a que causava o erro.",
   "pergunta": "O que você faz?",
   "opcoes": [
    {
     "texto": "Recolher as cópias antigas, avisar os colegas que também usam a ficha e passar a usar só a nova.",
     "pontos": 25,
     "efeito": {
      "cl": 10,
      "cf": 10
     },
     "consequencia": "Ninguém mais usou a ficha antiga por engano. Meses depois, o erro não tinha voltado a acontecer.",
     "final": "best"
    },
    {
     "texto": "Passar a usar a ficha nova e deixar as antigas separadas na gaveta, com um aviso de “não usar”.",
     "pontos": 15,
     "efeito": {
      "cf": -5
     },
     "consequencia": "Num dia corrido, um colega pegou uma ficha da gaveta sem ver o aviso, e o erro voltou.",
     "final": "mid"
    },
    {
     "texto": "Recolher as cópias antigas do seu posto e passar a usar só a nova.",
     "pontos": 12,
     "efeito": {
      "cf": 5
     },
     "consequencia": "No seu posto deu certo, mas os colegas não souberam da ficha nova, e outros postos continuaram usando a velha.",
     "final": "mid"
    },
    {
     "texto": "Usar as cópias antigas até acabarem, corrigindo à mão o campo confuso, para não desperdiçar.",
     "pontos": 8,
     "efeito": {
      "cf": -5
     },
     "consequencia": "Nem todo mundo corrigiu o campo à mão. Durante semanas a ficha confusa continuou em uso, e o erro aconteceu de novo.",
     "final": "mid"
    }
   ]
  },
  "sq": {
   "texto": "O problema chegou ao cliente, e a equipe tenta descobrir de onde ele veio.",
   "contexto": "Você sabe de onde veio a informação errada.",
   "pergunta": "O que você faz?",
   "opcoes": [
    {
     "texto": "Assumir, contar o que aconteceu e ajudar a resolver.",
     "pontos": 30,
     "efeito": {
      "cl": 5,
      "cu": -10,
      "cf": 10
     },
     "consequencia": "Sabendo a origem, a correção foi rápida e o cliente recebeu uma resposta clara.",
     "final": "recover"
    },
    {
     "texto": "Esperar a equipe terminar de investigar, para ter certeza de que o erro foi mesmo seu.",
     "pontos": 0,
     "efeito": {
      "cl": -20,
      "cu": -20,
      "cf": -30
     },
     "consequencia": "Sem saber a origem, a equipe gastou dias investigando, e o cliente esperou.",
     "final": "worst"
    }
   ]
  },
  "sh": {
   "texto": "Na auditoria interna, o auditor percebe que o registro foi alterado sem identificação e pergunta o motivo.",
   "contexto": "Registro alterado sem identificação é considerado um problema na auditoria.",
   "pergunta": "O que você responde?",
   "opcoes": [
    {
     "texto": "Explicar com sinceridade e completar a identificação da correção do jeito certo.",
     "pontos": 30,
     "efeito": {
      "cu": -5,
      "cf": 5
     },
     "consequencia": "O auditor anotou uma oportunidade de melhoria e a correção foi identificada. Ser transparente sempre conta a favor.",
     "final": "recover"
    },
    {
     "texto": "Mostrar que o erro foi registrado e dizer que a alteração foi só um ajuste de digitação.",
     "pontos": 0,
     "efeito": {
      "cl": -10,
      "cu": -10,
      "cf": -30
     },
     "consequencia": "O auditor pediu a evidência do ajuste e ela não existia. O registro perdeu a confiança e virou um problema na auditoria.",
     "final": "worst"
    }
   ]
  }
 },
 "finais": {
  "best": {
   "titulo": "Decisão de Qualidade",
   "texto": "Você investigou, comunicou e escolheu o caminho que protege o cliente e a confiança."
  },
  "mid": {
   "titulo": "Qualidade protegida, mas faltou algo",
   "texto": "A decisão evitou o pior, mas a comunicação ou a causa ficaram pelo caminho."
  },
  "shift": {
   "titulo": "Problema transferido",
   "texto": "O problema não foi resolvido: só mudou de lugar."
  },
  "recover": {
   "titulo": "Você corrigiu a rota",
   "texto": "A primeira decisão não foi a melhor, mas a transparência depois limitou o dano."
  },
  "worst": {
   "titulo": "Confiança abalada",
   "texto": "Esconder ou negar transformou um problema pequeno em um problema grande."
  }
 }
}
"""
)

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
questoes = sa.table(
    "questoes",
    sa.column("id", sa.Integer),
    sa.column("estacao_id", sa.Integer),
    sa.column("tipo", sa.String),
    sa.column("conteudo_jogo", JSON),
)
desafios = sa.table(
    "desafios_diarios",
    sa.column("id", sa.Integer),
    sa.column("estacao_id", sa.Integer),
    sa.column("feedback_educativo", sa.Text),
)
COM_QUESTAO = ("partidas", "respostas", "respostas_revisao", "rascunhos_resposta")


def _ja_usada(conexao, questao_id: int) -> bool:
    for tabela in COM_QUESTAO:
        coluna = sa.table(tabela, sa.column("questao_id", sa.Integer)).c.questao_id
        if conexao.execute(
            sa.select(sa.func.count()).select_from(coluna.table).where(coluna == questao_id)
        ).scalar():
            return True
    return False


def _original(conteudo) -> bool:
    if isinstance(conteudo, str):
        conteudo = json.loads(conteudo)
    try:
        opcoes = conteudo["cenas"]["s1"]["opcoes"]
    except (KeyError, TypeError):
        return False
    return [opcao.get("texto") for opcao in opcoes] == OPCOES_ANTIGAS_S1


def upgrade() -> None:
    conexao = op.get_bind()
    linhas = conexao.execute(
        sa.select(questoes.c.id, questoes.c.estacao_id, questoes.c.conteudo_jogo).where(
            questoes.c.tipo == "CAMINHOS_DECISAO"
        )
    ).all()
    for linha in linhas:
        if not _original(linha.conteudo_jogo):
            continue
        if _ja_usada(conexao, linha.id):
            print(f"[0018] pergunta {linha.id}: já tem partida ou resposta; conteúdo mantido.")
            continue
        conexao.execute(
            questoes.update().where(questoes.c.id == linha.id).values(conteudo_jogo=CONTEUDO)
        )
        conexao.execute(
            desafios.update()
            .where(
                desafios.c.estacao_id == linha.estacao_id,
                desafios.c.feedback_educativo == LICAO_ANTIGA,
            )
            .values(feedback_educativo=CONTEUDO["feedback_educativo"])
        )
        print(f"[0018] pergunta {linha.id}: Caminhos da Decisão atualizado.")


def downgrade() -> None:
    # O caso antigo não volta: a migração só troca perguntas que ninguém jogou.
    pass
