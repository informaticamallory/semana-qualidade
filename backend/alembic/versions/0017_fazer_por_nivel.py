"""Jeito Certo de Fazer: situações novas e pontos por nível

Especificação TI (04/12/2026) e pacote Jeito_Certo_de_Fazer_TI: as 10
situações passam a ter 4 alternativas e a valer pelo nível (fácil 5, médio 10,
difícil 20; total 100). O conteúdo das campanhas novas vem de
``app/conteudo/sdq26/fazer.json``; esta migração troca o das campanhas que já
existem, **no lugar** (mesmas perguntas, mesmos ids):

* só na estação Fazer cujas 10 perguntas ainda são as originais, palavra por
  palavra e na mesma ordem: o que a gestão editou fica como está;
* só se ninguém respondeu, revisou ou deixou rascunho em nenhuma delas: com
  resposta gravada, trocar o gabarito mudaria pontos já dados;
* título, enunciado, explicação, pontos, nível (``config["nivel"]``, para o
  desempate por difíceis acertadas) e as alternativas (as 3 antigas mudam de
  texto e gabarito, a 4ª é criada);
* o texto de apresentação do desafio só onde ainda é o original.

O conteúdo está repetido aqui de propósito: a migração precisa dar o mesmo
resultado mesmo que o arquivo do app mude depois. Na produção a campanha começa
em 07/12/2026, então ninguém respondeu ainda.

Revision ID: 0017_fazer_por_nivel
Revises: 0016_avaliador_de_ideias
Create Date: 2026-12-05 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0017_fazer_por_nivel"
down_revision: str | None = "0016_avaliador_de_ideias"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEXTO_NOVO = "Você vai receber 10 situações do dia a dia da Mallory. Em cada uma, escolha a atitude correta."
TEXTO_ANTIGO = TEXTO_NOVO + " 10 pontos por acerto; vale só a primeira partida."

ENUNCIADOS_ANTIGOS = [
    "Você precisa consultar um procedimento ou uma instrução de trabalho.\n\nOnde encontrar a versão válida?",
    "Você identificou uma divergência durante uma atividade: uma peça diferente do padrão, um "
    "dado que não bate, um documento com informação errada.\n"
    "\n"
    "O que fazer antes de continuar?",
    "Você recebeu uma orientação para alterar a forma de fazer uma atividade.\n"
    "\n"
    "Como garantir que está usando a orientação atualizada?",
    "Um colaborador novo chegou à sua área e pergunta como fazer uma atividade.\n\nQual a melhor orientação?",
    "A instrução de trabalho ou o procedimento que você usa está difícil de entender.\n"
    "\n"
    "Qual atitude ajuda a Qualidade?",
    "Você percebe que o mesmo retrabalho se repete toda semana na sua atividade.\n\nO que fazer?",
    "Você precisa registrar o resultado de uma atividade (uma inspeção, uma conferência, um "
    "atendimento), mas o formulário não está à mão.\n"
    "\n"
    "O que fazer?",
    "O prazo está apertado e alguém sugere pular uma etapa de verificação “só desta vez”.\n"
    "\n"
    "Qual é a atitude correta?",
    "Durante uma auditoria interna, o auditor pergunta a você: “Você conhece a Política da "
    "Qualidade da Mallory?”\n"
    "\n"
    "A Política é comunicada na integração de novos colaboradores, nos crachás, no site oficial "
    "da Mallory e nos murais internos. Qual seria a melhor atitude?",
    "A Política fala de uma equipe comprometida com a total satisfação dos clientes.\n"
    "\n"
    "Quem é responsável por colocá-la em prática?",
]

SITUACOES = [
    {
        "titulo": "Documentos",
        "enunciado": "Ao começar a atividade, você encontra no seu posto duas cópias controladas da "
        "mesma instrução de trabalho: uma na revisão 04 e outra na revisão 05.\n"
        "\n"
        "O que fazer?",
        "nivel": "MEDIO",
        "pontos": 10,
        "alternativas": [
            "Usar a revisão 04, que é a que você conhece bem.",
            "Usar a revisão 05, que é a mais nova, e deixar as duas no posto.",
            "Usar a revisão 05 e avisar a área responsável pelos documentos para recolher a revisão 04.",
            "Usar a cópia que estiver mais legível.",
        ],
        "correta": 2,
        "explicacao": "No posto só pode ficar a revisão vigente. Se a cópia antiga continuar lá, "
        "alguém pode usá-la por engano; por isso ela precisa ser recolhida pela área "
        "responsável pelos documentos.",
    },
    {
        "titulo": "Onde está a versão válida",
        "enunciado": "Você precisa consultar um procedimento ou uma instrução de trabalho.\n"
        "\n"
        "Onde encontrar a versão válida?",
        "nivel": "MEDIO",
        "pontos": 10,
        "alternativas": [
            "Na pasta oficial do SGQ (N:\\ISO9000\\01 - EM USO) ou na cópia controlada do posto.",
            "Na pasta da sua área no servidor, onde o líder salvou uma cópia para facilitar o acesso.",
            "No e-mail em que o procedimento foi enviado quando foi publicado.",
            "Em qualquer pasta do servidor N:\\ISO9000, já que todas são do SGQ.",
        ],
        "correta": 0,
        "explicacao": "Só a pasta 01 - EM USO e as cópias controladas garantem a revisão vigente. As "
        "outras pastas do N:\\ISO9000 podem guardar versões antigas, e cópias salvas "
        "na pasta da área ou no e-mail ficam desatualizadas sem ninguém perceber.",
    },
    {
        "titulo": "Divergência",
        "enunciado": "Durante sua atividade, você encontra uma divergência que sabe corrigir: uma "
        "etiqueta trocada, um valor digitado errado, uma peça montada fora da "
        "sequência.\n"
        "\n"
        "Qual é o jeito certo de fazer?",
        "nivel": "DIFICIL",
        "pontos": 20,
        "alternativas": [
            "Corrigir na hora e seguir o trabalho, já que o problema foi resolvido.",
            "Corrigir, registrar o que foi feito e verificar se outros itens ou "
            "registros foram afetados pelo mesmo erro.",
            "Não mexer e esperar alguém decidir o que fazer.",
            "Corrigir e avisar os colegas para tomarem mais cuidado.",
        ],
        "correta": 1,
        "explicacao": "Ter autonomia para corrigir vem junto com responsabilidade: registrar a "
        "correção, para que ela possa ser rastreada, e verificar se o mesmo erro "
        "atingiu outros itens. Corrigir só o que você viu pode deixar outros problemas "
        "iguais passarem.",
    },
    {
        "titulo": "Mudanças",
        "enunciado": "Foi feita uma alteração na forma de fazer uma atividade.\n"
        "\n"
        "Como garantir que todas as pessoas envolvidas conheçam e sigam a nova forma de "
        "fazer?",
        "nivel": "MEDIO",
        "pontos": 10,
        "alternativas": [
            "Atualizar o procedimento e avisar a equipe por mensagem.",
            "Treinar a equipe na nova forma de fazer. Como todos participaram, não é preciso registrar.",
            "Atualizar o procedimento, treinar os envolvidos e entregar ao RH a lista "
            "de presença do treinamento.",
            "Atualizar o procedimento, treinar os envolvidos e guardar a lista de presença na própria área.",
        ],
        "correta": 2,
        "explicacao": "Toda alteração de documento vem acompanhada de treinamento. O procedimento "
        "atualizado garante que o novo padrão está escrito; o treinamento garante que "
        "as pessoas sabem aplicar; e a lista de presença entregue ao RH é a evidência "
        "de que isso aconteceu. Uma mensagem não substitui o treinamento, e uma lista "
        "guardada só na área não fica registrada.",
    },
    {
        "titulo": "Treinamento",
        "enunciado": "Um colaborador novo chegou à sua área e pergunta como fazer uma atividade.\n"
        "\n"
        "Qual a melhor orientação?",
        "nivel": "FACIL",
        "pontos": 5,
        "alternativas": [
            "“Faz do jeito que eu faço.”",
            "Mostrar a instrução de trabalho ou o procedimento e garantir que ele foi "
            "treinado antes de executar.",
            "“Aprende olhando, é fácil.”",
            "Mandar o procedimento por e-mail para ele ler sozinho.",
        ],
        "correta": 1,
        "explicacao": "O padrão está no documento, não na memória de cada pessoa. Treinar pelo "
        "procedimento evita que atalhos e vícios passem adiante, na linha ou no "
        "escritório.",
    },
    {
        "titulo": "Melhoria do padrão",
        "enunciado": "A instrução de trabalho ou o procedimento que você usa está difícil de "
        "entender.\n"
        "\n"
        "Qual atitude ajuda a Qualidade?",
        "nivel": "FACIL",
        "pontos": 5,
        "alternativas": [
            "Fazer uma versão mais clara por conta própria e colar no posto para ajudar os colegas.",
            "Continuar seguindo e anotar as dificuldades para comentar se alguém perguntar.",
            "Ignorar, porque todo mundo já sabe fazer.",
            "Comunicar a área responsável pelo documento para que ele seja revisado.",
        ],
        "correta": 3,
        "explicacao": "Quem executa é quem melhor enxerga onde o padrão pode melhorar. Uma versão "
        "feita por conta própria vira um documento sem controle; a revisão oficial "
        "garante que a melhoria chegue a todos.",
    },
    {
        "titulo": "Registros",
        "enunciado": "Você terminou uma inspeção ou conferência e percebeu que esqueceu de anotar um "
        "dos resultados. O registro já foi entregue.\n"
        "\n"
        "Qual é a atitude correta?",
        "nivel": "MEDIO",
        "pontos": 10,
        "alternativas": [
            "Deixar como está: a verificação foi feita, só faltou anotar.",
            "Completar o registro com o valor de que você se lembra.",
            "Refazer a verificação, se ainda for possível, e completar o registro "
            "identificando a correção: o que mudou, quando e por quem.",
            "Fazer um registro novo, do zero, e descartar o antigo.",
        ],
        "correta": 2,
        "explicacao": "O registro precisa mostrar o que foi realmente verificado. Valor de memória "
        "não é evidência, e descartar o registro original apaga o histórico. Uma "
        "correção identificada mantém tudo rastreável.",
    },
    {
        "titulo": "Prazo × padrão",
        "enunciado": "O prazo está apertado, e uma etapa de verificação parece desnecessária: nos "
        "últimos meses, ela nunca encontrou nenhum problema.\n"
        "\n"
        "Qual é o jeito certo de fazer?",
        "nivel": "DIFICIL",
        "pontos": 20,
        "alternativas": [
            "Pular a etapa desta vez, já que ela nunca encontrou problema.",
            "Pular a etapa e registrar que ela não foi feita, para ficar transparente.",
            "Fazer a verificação em só uma parte dos itens, para ganhar tempo.",
            "Fazer a verificação e, depois, propor a revisão do padrão, mostrando os "
            "dados dos últimos meses.",
        ],
        "correta": 3,
        "explicacao": "Uma etapa que não encontra falhas pode ser justamente a que evita que elas "
        "aconteçam. Mudar o padrão, inclusive verificar só uma parte, é uma decisão "
        "formal, tomada com dados. Registrar que pulou deixa transparente, mas não "
        "torna certo pular.",
    },
    {
        "titulo": "Política da Qualidade",
        "enunciado": "Durante uma auditoria interna, o auditor pergunta a você: “Você conhece a "
        "Política da Qualidade da Mallory?”\n"
        "\n"
        "A Política está na integração, nos crachás, no site oficial da Mallory e nos "
        "murais. Qual a melhor resposta?",
        "nivel": "FACIL",
        "pontos": 5,
        "alternativas": [
            "Recitar o texto da Política palavra por palavra.",
            "Demonstrar que conhece a Política e explicar o seu entendimento com suas próprias palavras.",
            "Pedir ao auditor que procure a Política no mural.",
            "Dizer que esse assunto é responsabilidade da Qualidade.",
        ],
        "correta": 1,
        "explicacao": "Não é preciso decorar nem recitar o texto: o importante é entender o que a "
        "Política significa e como o seu trabalho contribui para ela, como qualidade "
        "reconhecida, atender todos os requisitos, satisfação dos clientes e melhoria "
        "contínua.",
    },
    {
        "titulo": "Política da Qualidade",
        "enunciado": "A Política fala de uma equipe comprometida com a total satisfação dos "
        "clientes.\n"
        "\n"
        "Quem é responsável por colocá-la em prática?",
        "nivel": "FACIL",
        "pontos": 5,
        "alternativas": [
            "O setor de Atendimento ao Consumidor, que fala diretamente com os clientes.",
            "O setor da Qualidade, que cuida do sistema de gestão.",
            "Os líderes de cada área, que respondem pelos resultados da equipe.",
            "Todos os colaboradores, fazendo cada atividade do jeito certo.",
        ],
        "correta": 3,
        "explicacao": "A Qualidade é construída em cada tarefa: uma peça montada conforme o padrão, "
        "um pedido lançado corretamente, um registro feito na hora. Cada um de nós faz "
        "parte da equipe que a Política descreve.",
    },
]

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
estacoes = sa.table(
    "estacoes",
    sa.column("id", sa.Integer),
    sa.column("atitude", sa.String),
)
questoes = sa.table(
    "questoes",
    sa.column("id", sa.Integer),
    sa.column("estacao_id", sa.Integer),
    sa.column("tipo", sa.String),
    sa.column("status", sa.String),
    sa.column("ordem", sa.Integer),
    sa.column("titulo", sa.String),
    sa.column("enunciado", sa.Text),
    sa.column("explicacao", sa.Text),
    sa.column("pontuacao_maxima", sa.Numeric(12, 2)),
    sa.column("config", JSON),
)
alternativas = sa.table(
    "alternativas",
    sa.column("id", sa.Integer),
    sa.column("questao_id", sa.Integer),
    sa.column("ordem", sa.Integer),
    sa.column("texto", sa.Text),
    sa.column("correta", sa.Boolean),
)
desafios = sa.table(
    "desafios_diarios",
    sa.column("id", sa.Integer),
    sa.column("estacao_id", sa.Integer),
    sa.column("mensagem_apresentacao", sa.Text),
)
COM_QUESTAO = ("respostas", "respostas_revisao", "rascunhos_resposta")


def _ja_usada(conexao, ids: list[int]) -> bool:
    for tabela in COM_QUESTAO:
        coluna = sa.table(tabela, sa.column("questao_id", sa.Integer)).c.questao_id
        if conexao.execute(
            sa.select(sa.func.count()).select_from(coluna.table).where(coluna.in_(ids))
        ).scalar():
            return True
    return False


def _trocar(conexao, questao_id: int, config: dict | None, situacao: dict) -> None:
    conexao.execute(
        questoes.update()
        .where(questoes.c.id == questao_id)
        .values(
            titulo=situacao["titulo"],
            enunciado=situacao["enunciado"],
            explicacao=situacao["explicacao"],
            pontuacao_maxima=situacao["pontos"],
            config={**(config or {}), "embaralhar_alternativas": True, "nivel": situacao["nivel"]},
        )
    )
    existentes = (
        conexao.execute(
            sa.select(alternativas.c.id)
            .where(alternativas.c.questao_id == questao_id)
            .order_by(alternativas.c.ordem, alternativas.c.id)
        )
        .scalars()
        .all()
    )
    for indice, texto in enumerate(situacao["alternativas"]):
        valores = {"ordem": indice + 1, "texto": texto, "correta": indice == situacao["correta"]}
        if indice < len(existentes):
            conexao.execute(
                alternativas.update().where(alternativas.c.id == existentes[indice]).values(**valores)
            )
        else:
            conexao.execute(alternativas.insert().values(questao_id=questao_id, **valores))
    # Sobra (não deveria haver: as antigas tinham 3 e as novas têm 4).
    for sobra in existentes[len(situacao["alternativas"]) :]:
        conexao.execute(alternativas.delete().where(alternativas.c.id == sobra))


def upgrade() -> None:
    conexao = op.get_bind()
    ids_estacoes = (
        conexao.execute(sa.select(estacoes.c.id).where(estacoes.c.atitude == "FAZER")).scalars().all()
    )
    for estacao_id in ids_estacoes:
        linhas = conexao.execute(
            sa.select(questoes.c.id, questoes.c.enunciado, questoes.c.config)
            .where(
                questoes.c.estacao_id == estacao_id,
                questoes.c.tipo == "MULTIPLA_ESCOLHA",
                questoes.c.status != "ARQUIVADA",
            )
            .order_by(questoes.c.ordem, questoes.c.id)
        ).all()
        if [linha.enunciado for linha in linhas] != ENUNCIADOS_ANTIGOS:
            continue
        ids = [linha.id for linha in linhas]
        if _ja_usada(conexao, ids):
            print(f"[0017] estação {estacao_id}: já tem respostas; perguntas mantidas.")
            continue
        for linha, situacao in zip(linhas, SITUACOES, strict=True):
            _trocar(conexao, linha.id, linha.config, situacao)
        conexao.execute(
            desafios.update()
            .where(
                desafios.c.estacao_id == estacao_id,
                desafios.c.mensagem_apresentacao == TEXTO_ANTIGO,
            )
            .values(mensagem_apresentacao=TEXTO_NOVO)
        )
        print(f"[0017] estação {estacao_id}: Jeito Certo de Fazer atualizado.")


def downgrade() -> None:
    # O conteúdo antigo não volta: a migração só troca perguntas que ninguém
    # respondeu, e voltar ao texto antigo não desfaz nada que valha a pena.
    pass
