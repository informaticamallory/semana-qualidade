"""Correção automática das respostas (seções 10 e 11).

Tudo acontece no servidor. O navegador envia apenas o que o participante
escolheu; quem decide o que está certo, e quanto vale, é este módulo.

Critério de pontuação parcial adotado:

* **Resposta única** (múltipla escolha, V/F, decisão situacional) — tudo ou
  nada: não existe meia escolha.
* **Múltipla seleção, ordenação, associação e identificação de erros** — a
  pontuação é proporcional ao que o participante acertou. Reconhecer parte do
  problema tem valor, e zerar quem achou 6 de 7 erros ensinaria a desistir.
  O gestor pode desligar isso com ``config.pontuacao_parcial = false``.

Nunca há pontuação negativa (seção 10.2).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.models.enums import TipoQuestao
from app.models.questao import Questao, RegiaoInterativa

CENTAVO = Decimal("0.01")


@dataclass(slots=True)
class ResultadoCorrecao:
    """Resultado bruto, antes da regra de atraso."""

    pontuacao_bruta: Decimal
    correta: bool | None
    detalhe: dict[str, Any] = field(default_factory=dict)
    avaliacao_pendente: bool = False


def _proporcional(questao: Questao, acertos: int, total: int) -> Decimal:
    if total <= 0:
        return Decimal("0.00")
    bruta = questao.pontuacao_maxima * Decimal(acertos) / Decimal(total)
    return max(Decimal("0.00"), bruta.quantize(CENTAVO, ROUND_HALF_UP))


def _usa_pontuacao_parcial(questao: Questao) -> bool:
    return bool((questao.config or {}).get("pontuacao_parcial", True))


# --------------------------------------------------------------------------
# Tipos de resposta única
# --------------------------------------------------------------------------
def _corrigir_escolha_unica(questao: Questao, conteudo: dict) -> ResultadoCorrecao:
    escolhida = conteudo.get("alternativa_id")
    correta = next((item for item in questao.alternativas if item.correta), None)

    acertou = correta is not None and escolhida == correta.id
    alternativa_escolhida = next(
        (item for item in questao.alternativas if item.id == escolhida), None
    )

    return ResultadoCorrecao(
        pontuacao_bruta=questao.pontuacao_maxima if acertou else Decimal("0.00"),
        correta=acertou,
        detalhe={
            "alternativa_escolhida_id": escolhida,
            "alternativa_correta_id": correta.id if correta else None,
            "feedback_da_alternativa": (
                alternativa_escolhida.feedback if alternativa_escolhida else None
            ),
        },
    )


# --------------------------------------------------------------------------
# Múltipla seleção
# --------------------------------------------------------------------------
def _corrigir_checkbox(questao: Questao, conteudo: dict) -> ResultadoCorrecao:
    escolhidas = {int(item) for item in conteudo.get("alternativas_ids", [])}
    corretas = {item.id for item in questao.alternativas if item.correta}
    incorretas_marcadas = escolhidas - corretas
    acertadas = escolhidas & corretas

    exatamente_certo = escolhidas == corretas

    if not _usa_pontuacao_parcial(questao):
        bruta = questao.pontuacao_maxima if exatamente_certo else Decimal("0.00")
    else:
        pesos = {
            item.id: item.peso
            for item in questao.alternativas
            if item.correta and item.peso is not None
        }
        if len(pesos) == len(corretas) and corretas:
            # Pesos definidos pelo gestor: cada correta vale o que ele definiu.
            bruta = sum((pesos[item] for item in acertadas), Decimal("0.00"))
        else:
            bruta = questao.pontuacao_maxima * Decimal(len(acertadas)) / Decimal(
                len(corretas) or 1
            )

        if incorretas_marcadas and (questao.config or {}).get("penaliza_incorreta"):
            # Desconto proporcional, nunca abaixo de zero.
            desconto = questao.pontuacao_maxima * Decimal(len(incorretas_marcadas)) / Decimal(
                len(questao.alternativas) or 1
            )
            bruta -= desconto

        bruta = max(Decimal("0.00"), Decimal(bruta).quantize(CENTAVO, ROUND_HALF_UP))

    return ResultadoCorrecao(
        pontuacao_bruta=bruta,
        correta=exatamente_certo,
        detalhe={
            "escolhidas": sorted(escolhidas),
            "corretas": sorted(corretas),
            "acertadas": sorted(acertadas),
            "marcadas_a_mais": sorted(incorretas_marcadas),
        },
    )


# --------------------------------------------------------------------------
# Ordenação
# --------------------------------------------------------------------------
def _corrigir_ordenacao(questao: Questao, conteudo: dict) -> ResultadoCorrecao:
    enviada = [int(item) for item in conteudo.get("ordem", [])]
    gabarito = {
        item.id: item.posicao_correta
        for item in questao.alternativas
        if item.posicao_correta is not None
    }

    acertos = sum(
        1
        for posicao, alternativa_id in enumerate(enviada, start=1)
        if gabarito.get(alternativa_id) == posicao
    )
    total = len(gabarito)
    tudo_certo = acertos == total and total > 0

    if _usa_pontuacao_parcial(questao):
        bruta = _proporcional(questao, acertos, total)
    else:
        bruta = questao.pontuacao_maxima if tudo_certo else Decimal("0.00")

    return ResultadoCorrecao(
        pontuacao_bruta=bruta,
        correta=tudo_certo,
        detalhe={
            "ordem_enviada": enviada,
            "ordem_correta": [
                item.id
                for item in sorted(
                    (i for i in questao.alternativas if i.posicao_correta is not None),
                    key=lambda i: i.posicao_correta or 0,
                )
            ],
            "posicoes_certas": acertos,
            "total_etapas": total,
        },
    )


# --------------------------------------------------------------------------
# Associação
# --------------------------------------------------------------------------
def _corrigir_associacao(
    questao: Questao, conteudo: dict, mapa_pares: dict[str, int]
) -> ResultadoCorrecao:
    """``mapa_pares`` traduz a posição embaralhada da coluna B de volta."""
    enviados = conteudo.get("pares", [])
    total = len(questao.alternativas)

    acertos = 0
    detalhes: list[dict[str, Any]] = []
    for par in enviados:
        alternativa_id = par.get("a")
        posicao_b = par.get("b")
        esperado = mapa_pares.get(str(posicao_b))
        acertou = esperado is not None and esperado == alternativa_id
        acertos += 1 if acertou else 0
        detalhes.append({"a": alternativa_id, "b": posicao_b, "correto": acertou})

    tudo_certo = acertos == total and total > 0

    if _usa_pontuacao_parcial(questao):
        bruta = _proporcional(questao, acertos, total)
    else:
        bruta = questao.pontuacao_maxima if tudo_certo else Decimal("0.00")

    return ResultadoCorrecao(
        pontuacao_bruta=bruta,
        correta=tudo_certo,
        detalhe={"pares": detalhes, "acertos": acertos, "total": total},
    )


# --------------------------------------------------------------------------
# Identificação de erros na imagem
# --------------------------------------------------------------------------
def _clique_acerta(regiao: RegiaoInterativa, x: Decimal, y: Decimal) -> bool:
    """Testa se o ponto clicado cai dentro da região marcada pelo gestor."""
    if regiao.largura is not None and regiao.altura is not None:
        meia_largura = regiao.largura / 2
        meia_altura = regiao.altura / 2
        return (
            abs(x - regiao.x) <= meia_largura and abs(y - regiao.y) <= meia_altura
        )

    raio = regiao.raio or Decimal("0.06")
    # Comparar quadrados evita raiz quadrada em Decimal.
    return (x - regiao.x) ** 2 + (y - regiao.y) ** 2 <= raio**2


def _corrigir_erros_na_imagem(questao: Questao, conteudo: dict) -> ResultadoCorrecao:
    cliques = conteudo.get("cliques", [])
    regioes = list(questao.regioes)

    encontradas: dict[int, dict[str, Any]] = {}
    cliques_errados = 0

    for clique in cliques:
        x = Decimal(str(clique.get("x", -1)))
        y = Decimal(str(clique.get("y", -1)))

        alvo = next(
            (
                regiao
                for regiao in regioes
                if regiao.id not in encontradas and _clique_acerta(regiao, x, y)
            ),
            None,
        )
        if alvo is None:
            cliques_errados += 1
            continue

        # Cada erro conta uma única vez (seção 10.2).
        encontradas[alvo.id] = {
            "ordem": alvo.ordem,
            "rotulo": alvo.rotulo,
            "explicacao": alvo.explicacao,
            "x": float(alvo.x),
            "y": float(alvo.y),
            "raio": float(alvo.raio or Decimal("0.06")),
        }

    total = len(regioes)
    achados = len(encontradas)

    com_pontos = [regiao for regiao in regioes if regiao.pontos and regiao.pontos > 0]
    if len(com_pontos) == total and total:
        bruta = sum(
            (regiao.pontos for regiao in regioes if regiao.id in encontradas),
            Decimal("0.00"),
        ).quantize(CENTAVO, ROUND_HALF_UP)
    elif _usa_pontuacao_parcial(questao):
        bruta = _proporcional(questao, achados, total)
    else:
        bruta = questao.pontuacao_maxima if achados == total else Decimal("0.00")

    nao_encontradas = [
        {
            "ordem": regiao.ordem,
            "rotulo": regiao.rotulo,
            "explicacao": regiao.explicacao,
            "x": float(regiao.x),
            "y": float(regiao.y),
            "raio": float(regiao.raio or Decimal("0.06")),
        }
        for regiao in regioes
        if regiao.id not in encontradas
    ]

    return ResultadoCorrecao(
        pontuacao_bruta=bruta,
        correta=achados == total and total > 0,
        detalhe={
            "encontrados": list(encontradas.values()),
            "nao_encontrados": nao_encontradas,
            "cliques_errados": cliques_errados,
            "total_erros": total,
        },
    )


# --------------------------------------------------------------------------
# Resposta descritiva
# --------------------------------------------------------------------------
def _corrigir_descritiva(questao: Questao, conteudo: dict) -> ResultadoCorrecao:
    """Fica pendente de avaliação manual.

    O sistema não atribui nota automática a texto aberto (seção 10.2, tipo 4).
    """
    texto = (conteudo.get("texto") or "").strip()
    return ResultadoCorrecao(
        pontuacao_bruta=Decimal("0.00"),
        correta=None,
        detalhe={"caracteres": len(texto)},
        avaliacao_pendente=True,
    )


# --------------------------------------------------------------------------
# Entrada única
# --------------------------------------------------------------------------
def corrigir(
    questao: Questao,
    conteudo: dict[str, Any],
    *,
    mapa_pares: dict[str, int] | None = None,
) -> ResultadoCorrecao:
    """Corrige a resposta conforme o tipo da questão."""
    match questao.tipo:
        case (
            TipoQuestao.MULTIPLA_ESCOLHA
            | TipoQuestao.VERDADEIRO_FALSO
            | TipoQuestao.DECISAO_SITUACIONAL
        ):
            return _corrigir_escolha_unica(questao, conteudo)
        case TipoQuestao.CHECKBOX:
            return _corrigir_checkbox(questao, conteudo)
        case TipoQuestao.ORDENAR_ETAPAS:
            return _corrigir_ordenacao(questao, conteudo)
        case TipoQuestao.ASSOCIACAO:
            return _corrigir_associacao(questao, conteudo, mapa_pares or {})
        case TipoQuestao.ENCONTRE_ERROS:
            return _corrigir_erros_na_imagem(questao, conteudo)
        case TipoQuestao.DESCRITIVA:
            return _corrigir_descritiva(questao, conteudo)

    raise ValueError(f"Tipo de questão sem correção definida: {questao.tipo}")
