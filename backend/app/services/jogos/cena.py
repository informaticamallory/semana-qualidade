"""Perceber · Olhar de Qualidade: encontre os erros na cena.

Regras do jogo aprovado (pacote SDQ26, 1_Perceber_Olhar_de_Qualidade):

* a pessoa escolhe uma cena (Fábrica ou Escritório), com 7 erros cada;
* tem 8 cliques; clique fora de um erro gasta 1;
* clique num erro ainda não achado (com tolerância de 6 unidades da cena de
  760×520) conta como encontrado — vale o de menor índice quando as áreas se
  sobrepõem, como no original;
* clique num erro já achado não gasta clique. Diferença deliberada em relação
  ao HTML: lá, a faixa de tolerância de um erro já achado gastava clique,
  contrariando a própria regra; aqui ela também não gasta.

Pontuação (Especificação TI · Olhar de Qualidade, nova pontuação, 03/12/2026):

* cada erro tem um peso pelo nível: fácil 1, médio 2, difícil 3 (campo
  ``peso`` no conteúdo; sem ele, vale 1);
* clique errado (fora de qualquer erro) gasta uma tentativa e tira 2 pontos
  (``desconto_clique_errado`` no conteúdo);
* pontos = máx(0, pesos achados ÷ pesos da cena × 100 − 2 × cliques errados),
  com 1 casa decimal, meio para cima. Os 7 sem clique errado valem 100;
* o título "Olhar de Qualidade!" só vem com os 7 achados e nenhum clique errado.

As coordenadas chegam em unidades da cena (o navegador converte o clique da
tela para 760×520). As áreas dos erros nunca saem do servidor antes de a
pessoa achá-los ou de a partida terminar.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.erros import Conflito
from app.services.jogos import CENTAVO, exigir, faixa

ESCOLHER_CENA = "escolher_cena"
CLIQUE = "clique"
FINALIZAR = "finalizar"

DESCONTO_PADRAO = 2
PESO_DIFICIL = 3
NIVEL = {1: "Fácil", 2: "Médio", 3: "Difícil"}
TODOS_SEM_ERRO = {
    "titulo": "Muito atento",
    "texto": "Você encontrou todas as situações, mas alguns cliques erraram o alvo.",
}


def _peso(erro: dict[str, Any]) -> int:
    return int(erro.get("peso", 1))


def _desconto(conteudo: dict[str, Any]) -> int:
    return int(conteudo.get("desconto_clique_errado", DESCONTO_PADRAO))


def _cliques_errados(estado: dict) -> int:
    # Cada clique fora de um erro deixa um X na cena: é a mesma contagem.
    return len(estado["erros_x"])


def calcular_pontos(
    conteudo: dict[str, Any], cena: dict[str, Any], achados: list[int], errados: int
) -> Decimal:
    """Pesos achados ÷ pesos da cena × 100 − desconto × errados, entre 0 e 100.

    Em ``Decimal`` para que o meio (79,25) arredonde para cima (79,3), sem o
    erro de ponto flutuante.
    """
    total = sum(_peso(erro) for erro in cena["erros"])
    if total <= 0:
        return Decimal("0.00")
    achado = sum(_peso(cena["erros"][indice]) for indice in achados)
    bruto = Decimal(achado) * 100 / Decimal(total) - _desconto(conteudo) * errados
    return max(Decimal("0"), bruto).quantize(Decimal("0.1"), ROUND_HALF_UP).quantize(CENTAVO)


def _cena(conteudo: dict[str, Any], codigo: str | None) -> dict[str, Any]:
    for cena in conteudo["cenas"]:
        if cena["codigo"] == codigo:
            return cena
    raise Conflito("Cena desconhecida.")


def _dentro(retangulo: list[float], x: float, y: float, tolerancia: float) -> bool:
    x0, y0, largura, altura = retangulo
    return (
        x0 - tolerancia <= x <= x0 + largura + tolerancia
        and y0 - tolerancia <= y <= y0 + altura + tolerancia
    )


def _revelado(cena: dict[str, Any], indice: int) -> dict[str, Any]:
    erro = cena["erros"][indice]
    return {
        "indice": indice,
        "titulo": erro["titulo"],
        "explicacao": erro["explicacao"],
        "retangulo": erro["retangulo"],
        "nivel": NIVEL.get(_peso(erro), ""),
    }


class _Cena:
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        return {"cena": None, "achados": [], "cliques_usados": 0, "erros_x": [], "fim": None}

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        tipo = acao.get("tipo")
        exigir(estado["fim"] is None, "Esta partida já terminou.")

        if tipo == ESCOLHER_CENA:
            exigir(estado["cena"] is None, "A cena já foi escolhida.")
            codigo = _cena(conteudo, acao.get("cena"))["codigo"]
            # Partida recomeçada pelo Superadmin: a cena já jogada não volta.
            exigir(
                codigo not in estado.get("cenas_bloqueadas", []),
                "Você já jogou esta cena. Escolha a outra.",
            )
            estado["cena"] = codigo
            return {"resultado": "cena_escolhida"}

        exigir(estado["cena"] is not None, "Escolha a cena primeiro.")
        cena = _cena(conteudo, estado["cena"])

        if tipo == FINALIZAR:
            estado["fim"] = "finalizado_pelo_colaborador"
            return {"resultado": "finalizado"}

        exigir(tipo == CLIQUE, "Jogada inválida.")
        try:
            x, y = float(acao["x"]), float(acao["y"])
        except (KeyError, TypeError, ValueError):
            raise Conflito("Clique inválido.") from None
        exigir(
            0 <= x <= conteudo["largura"] and 0 <= y <= conteudo["altura"],
            "Clique fora da cena.",
        )

        tolerancia = conteudo["tolerancia"]
        achados: list[int] = estado["achados"]
        novo = next(
            (
                indice
                for indice, erro in enumerate(cena["erros"])
                if indice not in achados and _dentro(erro["retangulo"], x, y, tolerancia)
            ),
            None,
        )
        if novo is None and any(
            _dentro(cena["erros"][indice]["retangulo"], x, y, tolerancia) for indice in achados
        ):
            return {"resultado": "ja_encontrado"}

        estado["cliques_usados"] += 1
        if novo is not None:
            achados.append(novo)
            retorno = {"resultado": "encontrou", "erro": _revelado(cena, novo)}
        else:
            estado["erros_x"].append([round(x, 1), round(y, 1)])
            retorno = {"resultado": "errou", "x": round(x, 1), "y": round(y, 1)}

        if len(achados) == len(cena["erros"]):
            estado["fim"] = "todos_encontrados"
        elif estado["cliques_usados"] >= conteudo["cliques"]:
            estado["fim"] = "cliques_esgotados"
        return retorno

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        base = {
            "jogo": "CENA_COM_ERROS",
            "largura": conteudo["largura"],
            "altura": conteudo["altura"],
            "cliques": conteudo["cliques"],
            "cenas": [
                {
                    "codigo": cena["codigo"],
                    "nome": cena["nome"],
                    "descricao": cena.get("descricao"),
                    "bloqueada": cena["codigo"] in estado.get("cenas_bloqueadas", []),
                }
                for cena in conteudo["cenas"]
            ],
            "cena": estado["cena"],
            "fim": estado["fim"],
        }
        if estado["cena"] is None:
            return {**base, "etapa": "escolher_cena"}

        cena = _cena(conteudo, estado["cena"])
        total = len(cena["erros"])
        achados = estado["achados"]
        errados = _cliques_errados(estado)
        saida = {
            **base,
            "etapa": "fim" if estado["fim"] else "jogando",
            "total_erros": total,
            "achados": [_revelado(cena, indice) for indice in achados],
            "erros_x": estado["erros_x"],
            "cliques_restantes": max(0, conteudo["cliques"] - estado["cliques_usados"]),
            "cliques_errados": errados,
            "desconto_por_clique": _desconto(conteudo),
            "desconto": _desconto(conteudo) * errados,
            "pontos": str(calcular_pontos(conteudo, cena, achados, errados)),
        }
        if estado["fim"]:
            # Fim de partida: aí sim a cena inteira pode ser revelada.
            saida["todos_erros"] = [
                {**_revelado(cena, indice), "encontrado": indice in achados}
                for indice in range(total)
            ]
            saida["classificacao"] = (
                TODOS_SEM_ERRO
                if len(achados) == total and errados
                else faixa(conteudo["faixas"], len(achados))
            )
        return saida

    def terminou(self, estado: dict) -> bool:
        return estado["fim"] is not None

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        # Fechou a página no meio: vale o que já achou (dossiê, seção 4).
        if estado["cena"] is None:
            return Decimal("0.00")
        cena = _cena(conteudo, estado["cena"])
        return calcular_pontos(conteudo, cena, estado["achados"], _cliques_errados(estado))

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        """Resumo gravado na resposta, com os campos da especificação.

        ``cliques_errados`` e ``dificeis_encontrados`` ficam guardados para os
        critérios de desempate do regulamento.
        """
        cena = _cena(conteudo, estado["cena"]) if estado["cena"] else None
        erros = cena["erros"] if cena else []
        return {
            "jogo": "CENA_COM_ERROS",
            "cena": estado["cena"],
            "erros_encontrados": len(estado["achados"]),
            "total_erros": len(erros),
            "erros_ids": sorted(indice + 1 for indice in estado["achados"]),
            "cliques_usados": estado["cliques_usados"],
            "cliques_errados": _cliques_errados(estado),
            "dificeis_encontrados": sum(
                1 for indice in estado["achados"] if _peso(erros[indice]) == PESO_DIFICIL
            ),
            "dificeis_total": sum(1 for erro in erros if _peso(erro) == PESO_DIFICIL),
            "pontos": str(
                calcular_pontos(conteudo, cena, estado["achados"], _cliques_errados(estado))
                if cena
                else Decimal("0.00")
            ),
            "motivo_fim": estado["fim"],
        }


MOTOR = _Cena()
