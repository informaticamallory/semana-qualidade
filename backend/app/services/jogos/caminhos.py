"""Decidir · Caminhos da Decisão: duas decisões em árvore.

Regras do jogo aprovado (pacote SDQ26, 3_Decidir_Caminhos_da_Decisao):

* a 2ª decisão depende da 1ª (cenas s1 → s2, sq ou sh); são 7 caminhos;
* cada opção soma pontos fixos (0, 10, 20, 30 ou 50): total de 0 a 100;
* os medidores Cliente, Prazo, Custo e Confiança começam em 60 e ficam entre
  0 e 100; são só visuais;
* na 1ª cena há 3 pistas e 2 fichas; cada pista tira 3 do Prazo e não tira
  pontos.

Os pontos e os efeitos de cada opção só aparecem depois da escolha.
"""

from __future__ import annotations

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
        indice = inteiro(acao, "opcao")
        exigir(0 <= indice < len(cena["opcoes"]), "Opção inexistente.")
        opcao = cena["opcoes"][indice]

        _aplicar(estado, opcao["efeito"])
        estado["pontos"] += opcao["pontos"]
        estado["caminho"].append({"cena": estado["cena"], "opcao": indice})
        estado["ultima"] = {
            "opcao": indice,
            "texto": opcao["texto"],
            "consequencia": opcao["consequencia"],
            "efeito": opcao["efeito"],
        }
        if "final" in opcao:
            estado["final"] = opcao["final"]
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
                "opcoes": [{"texto": opcao["texto"]} for opcao in cena["opcoes"]],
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
