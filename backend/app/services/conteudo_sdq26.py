"""Carga do conteúdo das estações da SDQ26, tirado do pacote aprovado.

O conteúdo vem dos HTML das estações (pacote SDQ26, pasta 03_Estacoes),
transcrito para os arquivos em ``app/conteudo/sdq26``. Os arquivos ficam no
servidor e o gabarito nunca vai para o navegador: Fazer e Avaliar viram
perguntas de múltipla escolha comuns (corrigidas no servidor), e as estações-
jogo guardam o conteúdo em ``questoes.conteudo_jogo``.

A carga é por estação e não sobrescreve nada: estação que já tem perguntas é
pulada, com aviso.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.models.campanha import Campanha, DesafioDiario, Estacao
from app.models.enums import AtitudeEstacao, StatusCampanha, StatusConteudo, TipoQuestao
from app.models.partida import Partida
from app.models.questao import Alternativa, Questao
from app.models.resposta import Resposta
from app.models.usuario import Usuario
from app.services import questoes as servico_questoes

PASTA = Path(__file__).resolve().parent.parent / "conteudo" / "sdq26"
PONTOS_POR_ESTACAO = Decimal("100.00")


def ler(nome: str) -> dict[str, Any]:
    return json.loads((PASTA / f"{nome}.json").read_text(encoding="utf-8"))


@dataclass(slots=True)
class ResultadoCarga:
    criadas: dict[str, int] = field(default_factory=dict)
    puladas: dict[str, str] = field(default_factory=dict)


def _multipla_escolha(
    db: Session,
    *,
    estacao: Estacao,
    autor: Usuario | None,
    ordem: int,
    titulo: str,
    enunciado: str,
    alternativas: list[str],
    correta: int,
    explicacao: str,
    pontos: int,
    config: dict[str, Any],
    feedback_correto: str | None,
    feedback_incorreto: str | None,
) -> Questao:
    questao = Questao(
        campanha_id=estacao.campanha_id,
        estacao_id=estacao.id,
        tipo=TipoQuestao.MULTIPLA_ESCOLHA,
        titulo=titulo[:200],
        enunciado=enunciado,
        ordem=ordem,
        obrigatoria=True,
        pontuacao_maxima=Decimal(pontos),
        config=config,
        explicacao=explicacao,
        feedback_correto=feedback_correto,
        feedback_incorreto=feedback_incorreto,
        status=StatusConteudo.RASCUNHO,
        criado_por_id=autor.id if autor else None,
    )
    db.add(questao)
    db.flush()
    for indice, texto in enumerate(alternativas):
        db.add(
            Alternativa(
                questao_id=questao.id, ordem=indice + 1, texto=texto, correta=indice == correta
            )
        )
    db.flush()
    db.refresh(questao)
    servico_questoes.publicar(db, questao)
    return questao


def _ajustar_desafio(db: Session, estacao: Estacao, conteudo: dict[str, Any]) -> None:
    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    if desafio is None:
        return
    desafio.pontuacao_maxima = PONTOS_POR_ESTACAO
    if conteudo.get("mensagem_apresentacao"):
        desafio.mensagem_apresentacao = conteudo["mensagem_apresentacao"]
    if conteudo.get("feedback_educativo"):
        desafio.feedback_educativo = conteudo["feedback_educativo"]


def _carregar_fazer(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    """Jeito Certo de Fazer: 10 situações em ordem fixa, alternativas sorteadas.

    Cada situação vale pelo nível (fácil 5, médio 10, difícil 20; total 100).
    O nível fica em ``config["nivel"]`` para o desempate por difíceis acertadas.
    """
    conteudo = ler("fazer")
    pontos_por_nivel = conteudo["pontos_por_nivel"]
    for ordem, item in enumerate(conteudo["perguntas"], start=1):
        _multipla_escolha(
            db,
            estacao=estacao,
            autor=autor,
            ordem=ordem,
            titulo=item["titulo"],
            enunciado=f"{item['situacao']}\n\n{item['pergunta']}",
            alternativas=item["alternativas"],
            correta=item["correta"],
            explicacao=item["explicacao"],
            pontos=pontos_por_nivel[item["nivel"]],
            config={"embaralhar_alternativas": True, "nivel": item["nivel"]},
            feedback_correto=conteudo["feedback_correto"],
            feedback_incorreto=conteudo["feedback_incorreto"],
        )
    _ajustar_desafio(db, estacao, conteudo)
    return len(conteudo["perguntas"])


def _carregar_avaliar(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    conteudo = ler("avaliar")
    fase1, fase2 = conteudo["fase1"], conteudo["fase2"]
    ordem = 0
    for item in fase1["frases"]:
        ordem += 1
        _multipla_escolha(
            db,
            estacao=estacao,
            autor=autor,
            ordem=ordem,
            titulo=fase1["titulo"],
            enunciado=item["texto"],
            alternativas=["Fato", "Achismo"],
            correta=0 if item["fato"] else 1,
            explicacao=item["explicacao"],
            pontos=fase1["pontos"],
            # As frases trocam de ordem por pessoa, como no jogo original.
            config={"estilo": "fato_ou_achismo", "grupo_embaralhar": "fase1"},
            feedback_correto=conteudo["feedback_correto"],
            feedback_incorreto=conteudo["feedback_incorreto"],
        )
    for item in fase2["acoes"]:
        ordem += 1
        comparacao = {
            campo: item[campo]
            for campo in (
                "acao",
                "indicador",
                "antes",
                "antes_detalhe",
                "depois",
                "depois_detalhe",
                "meta",
            )
        }
        _multipla_escolha(
            db,
            estacao=estacao,
            autor=autor,
            ordem=ordem,
            titulo=fase2["titulo"],
            enunciado=(
                f"Ação: {item['acao']}\n{item['indicador']}: antes {item['antes']} "
                f"{item['antes_detalhe']}; depois {item['depois']} {item['depois_detalhe']}. "
                f"Meta: {item['meta']}.\n\n{fase2['pergunta']}"
            ),
            alternativas=fase2["opcoes"],
            correta=item["correta"],
            explicacao=item["explicacao"],
            pontos=fase2["pontos"],
            config={"comparacao": comparacao},
            feedback_correto=conteudo["feedback_correto"],
            feedback_incorreto=conteudo["feedback_incorreto"],
        )
    _ajustar_desafio(db, estacao, conteudo)
    return ordem


def _jogo(
    db: Session,
    estacao: Estacao,
    autor: Usuario | None,
    *,
    tipo: TipoQuestao,
    arquivo: str,
    titulo: str,
    enunciado: str | None = None,
) -> int:
    """Uma pergunta-jogo com o conteúdo inteiro (e o gabarito) no servidor."""
    conteudo = ler(arquivo)
    questao = Questao(
        campanha_id=estacao.campanha_id,
        estacao_id=estacao.id,
        tipo=tipo,
        titulo=titulo,
        enunciado=enunciado or conteudo["mensagem_apresentacao"],
        ordem=1,
        obrigatoria=True,
        pontuacao_maxima=PONTOS_POR_ESTACAO,
        config={},
        conteudo_jogo=conteudo,
        status=StatusConteudo.RASCUNHO,
        criado_por_id=autor.id if autor else None,
    )
    db.add(questao)
    db.flush()
    servico_questoes.publicar(db, questao)
    _ajustar_desafio(db, estacao, conteudo)
    return 1


def _carregar_perceber(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    return _jogo(
        db,
        estacao,
        autor,
        tipo=TipoQuestao.CENA_COM_ERROS,
        arquivo="perceber",
        titulo="Encontre os erros",
    )


def _carregar_decidir(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    return _jogo(
        db,
        estacao,
        autor,
        tipo=TipoQuestao.CAMINHOS_DECISAO,
        arquivo="decidir",
        titulo="O erro que ninguém viu",
    )


def _carregar_agir(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    return _jogo(
        db,
        estacao,
        autor,
        tipo=TipoQuestao.CONTRA_O_RELOGIO,
        arquivo="agir",
        titulo="Contra o Relógio",
    )


def _carregar_melhorar(db: Session, estacao: Estacao, autor: Usuario | None) -> int:
    return _jogo(
        db,
        estacao,
        autor,
        tipo=TipoQuestao.CADEIA_PORQUES,
        arquivo="melhorar",
        titulo="Por quê, por quê?",
    )


CARREGADORES = {
    AtitudeEstacao.PERCEBER: _carregar_perceber,
    AtitudeEstacao.FAZER: _carregar_fazer,
    AtitudeEstacao.DECIDIR: _carregar_decidir,
    AtitudeEstacao.AGIR: _carregar_agir,
    AtitudeEstacao.AVALIAR: _carregar_avaliar,
    AtitudeEstacao.MELHORAR: _carregar_melhorar,
}


# Estações-jogo: o arquivo do pacote e o tipo da pergunta, para a troca abaixo.
JOGOS = {
    AtitudeEstacao.PERCEBER: ("perceber", TipoQuestao.CENA_COM_ERROS),
    AtitudeEstacao.DECIDIR: ("decidir", TipoQuestao.CAMINHOS_DECISAO),
    AtitudeEstacao.AGIR: ("agir", TipoQuestao.CONTRA_O_RELOGIO),
    AtitudeEstacao.MELHORAR: ("melhorar", TipoQuestao.CADEIA_PORQUES),
}


@dataclass(slots=True)
class TrocaDeJogo:
    estacao: str
    cartas_antes: int
    cartas_depois: int


def atualizar_jogo(
    db: Session, campanha: Campanha, atitude: AtitudeEstacao
) -> TrocaDeJogo:
    """Troca o conteúdo de uma estação-jogo pela versão atual do pacote.

    Para campanha já publicada, quando o cliente revisa um jogo antes de ele
    abrir (08/12/2026: Contra o Relógio com 14 armadilhas). Só troca se
    ninguém tem partida nem resposta na estação: a partida guarda os índices
    das cartas, e o jogo precisa ser o mesmo para todos.
    """
    if atitude not in JOGOS:
        raise Conflito("Esta estação não é um jogo do pacote.")
    if campanha.status is StatusCampanha.ARQUIVADA:
        raise Conflito("Campanha arquivada não muda.")
    arquivo, tipo = JOGOS[atitude]

    estacao = db.scalar(
        select(Estacao).where(Estacao.campanha_id == campanha.id, Estacao.atitude == atitude)
    )
    if estacao is None:
        raise NaoEncontrado("A campanha não tem estação desta atitude.")
    questao = db.scalar(
        select(Questao).where(
            Questao.estacao_id == estacao.id,
            Questao.tipo == tipo,
            Questao.status != StatusConteudo.ARQUIVADA,
        )
    )
    if questao is None:
        raise NaoEncontrado("A estação não tem o jogo carregado.")

    # Conta só a partida que já tem o jogo: na Melhoria em Cadeia a Ideia que
    # Vale abre a partida sem jogo, e o jogo novo entra no Começar.
    partidas = db.scalar(
        select(func.count(Partida.id)).where(
            Partida.estacao_id == estacao.id, Partida.questao_id.isnot(None)
        )
    )
    respostas = db.scalar(
        select(func.count(Resposta.id)).where(Resposta.questao_id == questao.id)
    )
    if partidas or respostas:
        raise Conflito(
            f"A estação já tem {partidas} partida(s) e {respostas} resposta(s): o jogo não "
            "pode mudar, para valer igual para todos."
        )

    conteudo = ler(arquivo)
    antes = _itens(questao.conteudo_jogo or {})
    questao.conteudo_jogo = conteudo
    questao.enunciado = conteudo["mensagem_apresentacao"]
    _ajustar_desafio(db, estacao, conteudo)
    db.flush()
    return TrocaDeJogo(
        estacao=f"{estacao.ordem} · {estacao.nome}",
        cartas_antes=antes,
        cartas_depois=_itens(conteudo),
    )


def _itens(conteudo: dict[str, Any]) -> int:
    """O tamanho do jogo, para o resumo da troca: cartas ou casos (Melhoria em Cadeia)."""
    if "casos" in conteudo:
        return len(conteudo["casos"])
    if "niveis" in conteudo:
        return 1
    return len(conteudo.get("cartas", []))


def carregar_estacoes(
    db: Session, campanha: Campanha, autor: Usuario | None = None
) -> ResultadoCarga:
    """Carrega o conteúdo SDQ26 em cada estação da campanha que ainda está vazia."""
    resultado = ResultadoCarga()
    estacoes = db.scalars(
        select(Estacao).where(Estacao.campanha_id == campanha.id).order_by(Estacao.ordem)
    ).all()

    for estacao in estacoes:
        rotulo = f"{estacao.ordem} · {estacao.nome}"
        carregador = CARREGADORES.get(estacao.atitude)
        if carregador is None:
            resultado.puladas[rotulo] = "conteúdo desta estação ainda não está no pacote do sistema"
            continue
        existentes = db.scalar(
            select(func.count(Questao.id)).where(
                Questao.estacao_id == estacao.id, Questao.status != StatusConteudo.ARQUIVADA
            )
        )
        if existentes:
            resultado.puladas[rotulo] = f"já tem {existentes} pergunta(s); nada foi alterado"
            continue
        resultado.criadas[rotulo] = carregador(db, estacao, autor)

    db.flush()
    return resultado
