"""Perceber · Olhar de Qualidade: encontre os erros na cena.

Regras do jogo aprovado (pacote SDQ26, 1_Perceber_Olhar_de_Qualidade):

* a pessoa escolhe uma cena (Fábrica ou Escritório), com 7 erros cada;
* tem 8 cliques; clique fora de um erro gasta 1;
* clique num erro ainda não achado (com tolerância de 6 unidades da cena de
  760×520) conta como encontrado — vale o de menor índice quando as áreas se
  sobrepõem, como no original;
* clique num erro já achado não gasta clique. Diferença deliberada em relação
  ao HTML: lá, a faixa de tolerância de um erro já achado gastava clique,
  contrariando a própria regra; aqui ela também não gasta;
* pontos = achados ÷ 7 × 100, arredondado: 0, 14, 29, 43, 57, 71, 86, 100.

As coordenadas chegam em unidades da cena (o navegador converte o clique da
tela para 760×520). As áreas dos erros nunca saem do servidor antes de a
pessoa achá-los ou de a partida terminar.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from app.core.erros import Conflito
from app.services.jogos import arredondar, exigir, faixa

ESCOLHER_CENA = "escolher_cena"
CLIQUE = "clique"
FINALIZAR = "finalizar"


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
            estado["cena"] = _cena(conteudo, acao.get("cena"))["codigo"]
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
                {"codigo": cena["codigo"], "nome": cena["nome"], "descricao": cena.get("descricao")}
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
        saida = {
            **base,
            "etapa": "fim" if estado["fim"] else "jogando",
            "total_erros": total,
            "achados": [_revelado(cena, indice) for indice in achados],
            "erros_x": estado["erros_x"],
            "cliques_restantes": max(0, conteudo["cliques"] - estado["cliques_usados"]),
            "pontos": str(arredondar(len(achados) / total * 100)),
        }
        if estado["fim"]:
            # Fim de partida: aí sim a cena inteira pode ser revelada.
            saida["todos_erros"] = [
                {**_revelado(cena, indice), "encontrado": indice in achados}
                for indice in range(total)
            ]
            saida["classificacao"] = faixa(conteudo["faixas"], len(achados))
        return saida

    def terminou(self, estado: dict) -> bool:
        return estado["fim"] is not None

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        # Fechou a página no meio: vale o que já achou (dossiê, seção 4).
        if estado["cena"] is None:
            return Decimal("0.00")
        total = len(_cena(conteudo, estado["cena"])["erros"])
        return arredondar(len(estado["achados"]) / total * 100)

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        cena = _cena(conteudo, estado["cena"]) if estado["cena"] else None
        return {
            "jogo": "CENA_COM_ERROS",
            "cena": estado["cena"],
            "erros_encontrados": len(estado["achados"]),
            "total_erros": len(cena["erros"]) if cena else 0,
            "erros_ids": sorted(indice + 1 for indice in estado["achados"]),
            "cliques_usados": estado["cliques_usados"],
            "motivo_fim": estado["fim"],
        }


MOTOR = _Cena()
