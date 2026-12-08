"""Agir · Contra o Relógio: as ações na ordem certa, com o relógio correndo.

Regras do jogo aprovado (pacote SDQ26, 4_Agir_Contra_o_Relogio):

* 21 cartas embaralhadas: 7 de etapa (parar; avisar, separar e anotar, em
  qualquer ordem; causa; correção; ficar atento) e 14 armadilhas (eram 9
  até a versão revisada de 08/12/2026; o motor vale para qualquer número);
* os itens afetados crescem a 0,3 + 0,004·t por segundo até a carta
  "parar", a 0,05 por segundo depois dela, e param na carta "corrigir";
* armadilha soma 5 itens e sai do jogo; carta de etapa fora de ordem soma 2;
* o jogo termina na carta "ficar atento"; pontos = 100 − itens (arredondado),
  nunca abaixo de zero.

O relógio é o do servidor: a hora do início e de cada carta é gravada aqui, e
os itens são a integral exata das taxas acima (o original somava em passos de
100 ms no navegador). A tela só anima o contador. Cada carta recebe um código
aleatório por partida — no original, o código revelava qual era armadilha.

Partida abandonada antes do fim vale 0: senão, fechar a página pararia o
relógio.
"""

from __future__ import annotations

import random
import secrets
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.core.erros import Conflito
from app.core.tempo import garantir_utc
from app.services.jogos import arredondar, exigir

CARTA = "carta"


def _decorrido(estado: dict, agora: datetime) -> float:
    inicio = garantir_utc(datetime.fromisoformat(estado["inicio"]))
    return max(0.0, (garantir_utc(agora) - inicio).total_seconds())


def itens_ate(conteudo: dict[str, Any], estado: dict, segundos: float) -> float:
    """Itens afetados até ``segundos`` depois do início."""
    relogio = conteudo["relogio"]
    inicial, aceleracao = relogio["taxa_inicial"], relogio["aceleracao"]
    contido, parado = estado["contido_em"], estado["parado_em"]

    def crescente(t: float) -> float:
        return inicial * t + aceleracao / 2 * t * t

    if contido is None or segundos <= contido:
        base = crescente(segundos)
    else:
        fim = segundos if parado is None else min(segundos, parado)
        base = crescente(contido) + relogio["taxa_contido"] * max(0.0, fim - contido)
    return base + estado["penalidades"]


def _faixa(conteudo: dict[str, Any], itens: int) -> dict[str, str]:
    for item in conteudo["faixas"]:
        if item["maximo"] is None or itens <= item["maximo"]:
            return {"titulo": item["titulo"], "texto": item["texto"]}
    return {"titulo": "", "texto": ""}


class _Relogio:
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        indices = list(range(len(conteudo["cartas"])))
        random.Random(semente).shuffle(indices)
        return {
            "inicio": garantir_utc(agora).isoformat(),
            "ordem": [{"id": secrets.token_hex(4), "indice": indice} for indice in indices],
            "etapa": 0,
            "feitas": [],
            "armadilhas": [],
            "fora_de_ordem": 0,
            "penalidades": 0,
            "contido_em": None,
            "parado_em": None,
            "fim_em": None,
            "itens_final": None,
        }

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        exigir(estado["fim_em"] is None, "Esta partida já terminou.")
        exigir(acao.get("tipo") == CARTA, "Jogada inválida.")
        indice = next(
            (item["indice"] for item in estado["ordem"] if item["id"] == acao.get("carta")), None
        )
        if indice is None:
            raise Conflito("Carta inexistente.")
        exigir(
            indice not in estado["feitas"] and indice not in estado["armadilhas"],
            "Essa carta já foi usada.",
        )

        cartas = conteudo["cartas"]
        carta = cartas[indice]
        segundos = _decorrido(estado, agora)

        if carta.get("armadilha"):
            estado["armadilhas"].append(indice)
            estado["penalidades"] += conteudo["penalidade_armadilha"]
            return {
                "resultado": "armadilha",
                "titulo": f"Armadilha! +{conteudo['penalidade_armadilha']} itens afetados",
                "texto": carta["feedback"],
            }

        if carta["etapa"] != estado["etapa"]:
            estado["fora_de_ordem"] += 1
            estado["penalidades"] += conteudo["penalidade_fora_de_ordem"]
            return {
                "resultado": "fora_de_ordem",
                "titulo": f"Ainda não: +{conteudo['penalidade_fora_de_ordem']} itens afetados",
                "texto": (
                    "Tem um passo que vem antes desse. Pense no que precisa acontecer primeiro."
                    if carta["etapa"] > estado["etapa"]
                    else "Esse passo já foi feito."
                ),
            }

        estado["feitas"].append(indice)
        if carta["codigo"] == conteudo["carta_que_contem"]:
            estado["contido_em"] = segundos
        if carta["codigo"] == conteudo["carta_que_para"]:
            estado["parado_em"] = segundos
        restantes = sum(
            1
            for numero, outra in enumerate(cartas)
            if outra.get("etapa") == estado["etapa"] and numero not in estado["feitas"]
        )
        if not restantes:
            estado["etapa"] += 1

        if carta["codigo"] == conteudo["carta_final"]:
            estado["fim_em"] = segundos
            estado["itens_final"] = round(itens_ate(conteudo, estado, segundos), 2)
            return {"resultado": "fim", "titulo": "Ação certa!", "texto": carta["feedback"]}

        aviso = ""
        if restantes:
            aviso = (
                f" Ainda falta{'m' if restantes > 1 else ''} {restantes} "
                f"aç{'ões' if restantes > 1 else 'ão'} desta etapa."
            )
        return {"resultado": "certa", "titulo": "Ação certa!", "texto": carta["feedback"] + aviso}

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        cartas = conteudo["cartas"]
        terminou = estado["fim_em"] is not None
        segundos = estado["fim_em"] if terminou else _decorrido(estado, agora)
        itens = estado["itens_final"] if terminou else itens_ate(conteudo, estado, segundos)

        etapas = []
        for numero, nome in enumerate(conteudo["etapas"]):
            da_etapa = [i for i, carta in enumerate(cartas) if carta.get("etapa") == numero]
            feitas = [i for i in da_etapa if i in estado["feitas"]]
            etapas.append(
                {
                    "nome": nome,
                    "total_cartas": len(da_etapa),
                    "feitas": len(feitas),
                    # Etapa completa: aí os títulos das cartas podem aparecer.
                    "titulos": (
                        [cartas[i]["titulo"] for i in feitas]
                        if len(feitas) == len(da_etapa)
                        else []
                    ),
                }
            )

        saida = {
            "jogo": "CONTRA_O_RELOGIO",
            "etapa": "fim" if terminou else "jogando",
            "etapas": etapas,
            "etapa_atual": estado["etapa"],
            "cartas": [
                {
                    "id": item["id"],
                    "texto": cartas[item["indice"]]["texto"],
                    "situacao": (
                        "usada"
                        if item["indice"] in estado["feitas"]
                        else "armadilha"
                        if item["indice"] in estado["armadilhas"]
                        else "disponivel"
                    ),
                }
                for item in estado["ordem"]
            ],
            "decorrido_s": round(segundos, 2),
            "itens": round(itens, 2),
            "contido_em_s": estado["contido_em"],
            "parado_em_s": estado["parado_em"],
            "penalidades": estado["penalidades"],
            "relogio": conteudo["relogio"],
        }
        if terminou:
            pontos = self.pontos(conteudo, estado, agora, abandonada=False)
            saida.update(
                {
                    "pontos": str(pontos),
                    "classificacao": _faixa(conteudo, int(arredondar(itens))),
                    "estatisticas": {
                        "itens": int(arredondar(itens)),
                        "tempo_s": round(segundos),
                        "fora_de_ordem": estado["fora_de_ordem"],
                        "armadilhas": len(estado["armadilhas"]),
                    },
                    "papel": conteudo.get("papel", []),
                    "licao": conteudo.get("feedback_educativo"),
                }
            )
        return saida

    def terminou(self, estado: dict) -> bool:
        return estado["fim_em"] is not None

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        if estado["fim_em"] is None:
            return Decimal("0.00")
        return max(Decimal("0.00"), Decimal(100) - arredondar(estado["itens_final"]))

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        return {
            "jogo": "CONTRA_O_RELOGIO",
            "itens_afetados": estado["itens_final"],
            "tempo_s": round(estado["fim_em"]) if estado["fim_em"] is not None else None,
            "fora_de_ordem": estado["fora_de_ordem"],
            "armadilhas": len(estado["armadilhas"]),
        }


MOTOR = _Relogio()
