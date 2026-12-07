"""Decidir · Caminhos da Decisão: decisões em árvore.

Regras do jogo aprovado (Caminhos_da_Decisao/index.html, 07/12/2026):

* cada decisão leva à próxima cena ou a um final (s1 → s2, sq ou sh;
  s2 → s3 ou final); até 3 decisões;
* cada opção soma pontos fixos; o melhor caminho dá 40 + 35 + 25 = 100;
* ``final_exige_100``: o final "best" só vale com 100 pontos; abaixo disso
  vira "mid" (no original: ``if(e==='best'&&score<100)e='mid'``);
* os medidores Cliente, Prazo, Custo e Confiança começam em 60 e ficam entre
  0 e 100; são só visuais;
* na 1ª cena há 4 pistas e 2 fichas; cada pista tira 3 do Prazo e não tira
  pontos;
* ``embaralhar_opcoes``: a ordem das alternativas é sorteada em cada cena,
  fixa na partida (recarregar a página não muda a ordem). A tela manda a
  posição mostrada; o servidor traduz para a opção do conteúdo.

Os pontos e os efeitos de cada opção só aparecem depois da escolha.
"""

from __future__ import annotations

import random
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.services.jogos import exigir, inteiro

PISTA = "pista"
ESCOLHER = "escolher"


def _limitar(valor: int) -> int:
    return max(0, min(100, valor))


def _aplicar(estado: dict, efeito: dict[str, int]) -> None:
    for codigo, delta in efeito.items():
        estado["medidores"][codigo] = _limitar(estado["medidores"][codigo] + delta)


def _ordens(conteudo: dict[str, Any], semente: str) -> dict[str, list[int]]:
    """A ordem mostrada das opções de cada cena, sorteada uma vez por partida."""
    ordens = {}
    for codigo, cena in conteudo["cenas"].items():
        indices = list(range(len(cena["opcoes"])))
        if conteudo.get("embaralhar_opcoes"):
            random.Random(f"{semente}:{codigo}").shuffle(indices)
        ordens[codigo] = indices
    return ordens


def _ordem(estado: dict, conteudo: dict[str, Any]) -> list[int]:
    # Partidas começadas antes do sorteio não têm ``ordens``: ordem do conteúdo.
    ordens = estado.get("ordens") or {}
    return ordens.get(estado["cena"]) or list(
        range(len(conteudo["cenas"][estado["cena"]]["opcoes"]))
    )


class _Caminhos:
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        return {
            "cena": conteudo["inicio"],
            "pontos": 0,
            "caminho": [],
            "pistas": [],
            "fichas": conteudo["fichas"],
            "medidores": {
                item["codigo"]: conteudo["medidor_inicial"] for item in conteudo["medidores"]
            },
            "ordens": _ordens(conteudo, semente),
            "ultima": None,
            "final": None,
        }

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        exigir(estado["final"] is None, "Esta partida já terminou.")
        cena = conteudo["cenas"][estado["cena"]]
        tipo = acao.get("tipo")

        if tipo == PISTA:
            pistas = cena.get("pistas") or []
            indice = inteiro(acao, "indice")
            exigir(0 <= indice < len(pistas), "Pista inexistente.")
            exigir(indice not in estado["pistas"], "Essa pista já foi vista.")
            exigir(estado["fichas"] > 0, "Suas fichas acabaram.")
            estado["fichas"] -= 1
            estado["pistas"].append(indice)
            _aplicar(estado, conteudo["custo_pista"])
            return {"resultado": "pista", "pista": pistas[indice], "efeito": conteudo["custo_pista"]}

        exigir(tipo == ESCOLHER, "Jogada inválida.")
        posicao = inteiro(acao, "opcao")
        ordem = _ordem(estado, conteudo)
        exigir(0 <= posicao < len(ordem), "Opção inexistente.")
        indice = ordem[posicao]
        opcao = cena["opcoes"][indice]

        _aplicar(estado, opcao["efeito"])
        estado["pontos"] += opcao["pontos"]
        estado["caminho"].append({"cena": estado["cena"], "opcao": indice})
        estado["ultima"] = {
            "opcao": posicao,
            "texto": opcao["texto"],
            "consequencia": opcao["consequencia"],
            "efeito": opcao["efeito"],
        }
        if "final" in opcao:
            final = opcao["final"]
            rebaixar = (conteudo.get("final_exige_100") or {}).get(final)
            if rebaixar and estado["pontos"] < 100:
                final = rebaixar
            estado["final"] = final
        else:
            estado["cena"] = opcao["proxima"]
            # As pistas são da cena; as fichas valem para a partida inteira.
            estado["pistas"] = []
        return {"resultado": "escolha", **estado["ultima"], "terminou": estado["final"] is not None}

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        medidores = [
            {**item, "valor": estado["medidores"][item["codigo"]]}
            for item in conteudo["medidores"]
        ]
        base = {
            "jogo": "CAMINHOS_DECISAO",
            "titulo": conteudo["titulo"],
            "teaser": conteudo.get("teaser"),
            "medidores": medidores,
            "decisao": len(estado["caminho"]) + (0 if estado["final"] else 1),
            "ultima": estado["ultima"],
            "fichas": estado["fichas"],
            "fichas_total": conteudo["fichas"],
        }
        if estado["final"]:
            final = conteudo["finais"][estado["final"]]
            return {
                **base,
                "etapa": "fim",
                "final": final,
                "pontos": estado["pontos"],
                "caminho": [
                    conteudo["cenas"][passo["cena"]]["opcoes"][passo["opcao"]]["texto"]
                    for passo in estado["caminho"]
                ],
                "licao": conteudo.get("feedback_educativo"),
            }

        cena = conteudo["cenas"][estado["cena"]]
        pistas = cena.get("pistas") or []
        return {
            **base,
            "etapa": "decidindo",
            "cena": {
                "texto": cena["texto"],
                "contexto": cena.get("contexto"),
                "pergunta": cena["pergunta"],
                "opcoes": [
                    {"texto": cena["opcoes"][indice]["texto"]}
                    for indice in _ordem(estado, conteudo)
                ],
                "pistas": [
                    {
                        "titulo": pista["titulo"],
                        "texto": pista["texto"] if indice in estado["pistas"] else None,
                    }
                    for indice, pista in enumerate(pistas)
                ],
            },
        }

    def terminou(self, estado: dict) -> bool:
        return estado["final"] is not None

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        # Fechou a página no meio: valem as decisões já tomadas.
        return Decimal(estado["pontos"]).quantize(Decimal("0.01"))

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        return {
            "jogo": "CAMINHOS_DECISAO",
            "final": estado["final"],
            "decisoes": len(estado["caminho"]),
            "caminho": estado["caminho"],
            "fichas_usadas": conteudo["fichas"] - estado["fichas"],
        }


MOTOR = _Caminhos()
