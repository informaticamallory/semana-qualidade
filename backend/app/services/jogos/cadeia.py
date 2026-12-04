"""Melhorar · Melhoria em Cadeia, parte 1: "Por quê, por quê?".

Regras do jogo aprovado (pacote SDQ26, 6_Melhorar_Melhoria_em_Cadeia,
versão simples):

* 3 níveis de "por quê?", cada um com 3 causas possíveis;
* a causa errada fica desabilitada, aparece o feedback e a pessoa tenta de
  novo até acertar; o nível só vale pontos (20) se acertar de primeira;
* no fim, uma escolha só de melhoria: 0, 15 ou 40 pontos;
* total = 20 × níveis acertados de primeira + melhoria (máximo 100).

A parte 2 (Ideia que Vale) é a sugestão de melhoria, avaliada com nota pela
gestão (``services/sugestoes``). Só o jogo é obrigatório; a ideia é opcional.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from app.services.jogos import exigir, faixa, inteiro

CAUSA = "causa"
MELHORIA = "melhoria"


def _correta(nivel: dict[str, Any]) -> int:
    return next(indice for indice, opcao in enumerate(nivel["opcoes"]) if opcao.get("correta"))


def _pontos(conteudo: dict[str, Any], estado: dict) -> int:
    total = estado["acertos_de_primeira"] * conteudo["pontos_por_nivel"]
    if estado["melhoria"] is not None:
        total += conteudo["melhoria"]["opcoes"][estado["melhoria"]]["pontos"]
    return total


class _Cadeia:
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        return {
            "nivel": 0,
            "tentativas": 0,
            "descartadas": [],
            "acertos_de_primeira": 0,
            "causas": [],
            "melhoria": None,
        }

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        exigir(estado["melhoria"] is None, "Esta partida já terminou.")
        niveis = conteudo["niveis"]
        indice = inteiro(acao, "opcao")

        if estado["nivel"] < len(niveis):
            exigir(acao.get("tipo") == CAUSA, "Responda primeiro o porquê da vez.")
            nivel = niveis[estado["nivel"]]
            exigir(0 <= indice < len(nivel["opcoes"]), "Opção inexistente.")
            exigir(indice not in estado["descartadas"], "Essa opção já foi descartada.")

            if indice == _correta(nivel):
                de_primeira = estado["tentativas"] == 0
                if de_primeira:
                    estado["acertos_de_primeira"] += 1
                estado["causas"].append(nivel["opcoes"][indice]["texto"])
                estado["nivel"] += 1
                estado["tentativas"] = 0
                estado["descartadas"] = []
                return {
                    "resultado": "certa",
                    "pontos": conteudo["pontos_por_nivel"] if de_primeira else 0,
                }

            estado["tentativas"] += 1
            estado["descartadas"].append(indice)
            return {"resultado": "errada", "feedback": nivel["opcoes"][indice].get("feedback")}

        exigir(acao.get("tipo") == MELHORIA, "Agora é a vez de escolher a melhoria.")
        opcoes = conteudo["melhoria"]["opcoes"]
        exigir(0 <= indice < len(opcoes), "Opção inexistente.")
        estado["melhoria"] = indice
        escolhida = opcoes[indice]
        return {
            "resultado": escolhida["tipo"],
            "pontos": escolhida["pontos"],
            "explicacao": escolhida["explicacao"],
            "correta": next(n for n, opcao in enumerate(opcoes) if opcao["tipo"] == "ok"),
        }

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        niveis = conteudo["niveis"]
        base = {
            "jogo": "CADEIA_PORQUES",
            "problema": conteudo["problema"],
            "niveis_total": len(niveis),
            "nivel": estado["nivel"],
            "causas": estado["causas"],
            "pontos": _pontos(conteudo, estado),
        }
        if estado["melhoria"] is not None:
            opcoes = conteudo["melhoria"]["opcoes"]
            pontos = _pontos(conteudo, estado)
            return {
                **base,
                "etapa": "fim",
                "melhoria": {
                    "pergunta": conteudo["melhoria"]["pergunta"],
                    "opcoes": [
                        {"texto": item["texto"], "tipo": item["tipo"]} for item in opcoes
                    ],
                    "escolhida": estado["melhoria"],
                    "explicacao": opcoes[estado["melhoria"]]["explicacao"],
                },
                "classificacao": faixa(conteudo["faixas"], pontos),
                "licao": conteudo.get("feedback_educativo"),
            }
        if estado["nivel"] >= len(niveis):
            return {
                **base,
                "etapa": "melhoria",
                "pergunta": conteudo["melhoria"]["pergunta"],
                "opcoes": [{"texto": item["texto"]} for item in conteudo["melhoria"]["opcoes"]],
            }
        nivel = niveis[estado["nivel"]]
        return {
            **base,
            "etapa": "porques",
            "pergunta": nivel["pergunta"],
            "opcoes": [
                {"texto": opcao["texto"], "descartada": indice in estado["descartadas"]}
                for indice, opcao in enumerate(nivel["opcoes"])
            ],
        }

    def terminou(self, estado: dict) -> bool:
        return estado["melhoria"] is not None

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        # Fechou a página no meio: valem os níveis já acertados de primeira.
        return Decimal(_pontos(conteudo, estado)).quantize(Decimal("0.01"))

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        opcoes = conteudo["melhoria"]["opcoes"]
        return {
            "jogo": "CADEIA_PORQUES",
            "niveis_respondidos": estado["nivel"],
            "acertos_de_primeira": estado["acertos_de_primeira"],
            "melhoria": opcoes[estado["melhoria"]]["tipo"] if estado["melhoria"] is not None else None,
        }


MOTOR = _Cadeia()
