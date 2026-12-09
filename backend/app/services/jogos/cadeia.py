"""Melhorar · Melhoria em Cadeia, parte 1: "Por quê, por quê?".

Duas versões, escolhidas pelo conteúdo gravado na pergunta-jogo:

**Banco de casos** (``casos`` no conteúdo; especificação da Qualidade de
08/12/2026, que substitui a versão simples a partir da campanha de 10/12):

* banco com 6 casos, 3 da fábrica e 3 do escritório; no Começar cada pessoa
  recebe por sorteio 1 caso de cada tipo (fábrica primeiro);
* cada caso tem 5 pistas e 4 decisões: 3 "por quês" e 1 melhoria, cada uma
  com 4 opções embaralhadas na partida (recarregar não muda a ordem);
* errou: aparece a explicação daquela opção, ela fica desabilitada e a
  pessoa tenta de novo; a decisão só vale (12,5 pontos) se acertar de
  primeira. 8 decisões, máximo 100;
* terminado o caso 1, a pessoa passa ao caso 2 pelo botão (ação
  ``proximo``), como no original.

**Simples** (``niveis`` no conteúdo; partidas e campanhas antigas):

* 3 níveis de "por quê?", cada um com 3 causas possíveis;
* a causa errada fica desabilitada, aparece o feedback e a pessoa tenta de
  novo até acertar; o nível só vale pontos (20) se acertar de primeira;
* no fim, uma escolha só de melhoria: 0, 15 ou 40 pontos;
* total = 20 × níveis acertados de primeira + melhoria (máximo 100).

A parte 2 (Ideia que Vale) é a sugestão de melhoria, avaliada com nota pela
gestão (``services/sugestoes``). Só o jogo é obrigatório; a ideia é opcional.
"""

from __future__ import annotations

import random
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.services.jogos import exigir, faixa, inteiro

CAUSA = "causa"
MELHORIA = "melhoria"
ESCOLHER = "escolher"
PROXIMO = "proximo"
VERSAO_BANCO = "banco"
CENTAVO = Decimal("0.01")


def _correta(nivel: dict[str, Any]) -> int:
    return next(indice for indice, opcao in enumerate(nivel["opcoes"]) if opcao.get("correta"))


def _pontos(conteudo: dict[str, Any], estado: dict) -> int:
    total = estado["acertos_de_primeira"] * conteudo["pontos_por_nivel"]
    if estado["melhoria"] is not None:
        total += conteudo["melhoria"]["opcoes"][estado["melhoria"]]["pontos"]
    return total


class _CadeiaSimples:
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


# --------------------------------------------------------------------------
# Banco de casos
# --------------------------------------------------------------------------
def _sortear_casos(conteudo: dict[str, Any], semente: str) -> list[str]:
    """Um caso de cada tipo, na ordem dos tipos (fábrica, depois escritório)."""
    sorteio = random.Random(f"{semente}:casos")
    escolhidos = []
    for tipo in conteudo["tipos"]:
        do_tipo = [caso["id"] for caso in conteudo["casos"] if caso["tipo"] == tipo]
        escolhidos.append(sorteio.choice(do_tipo))
    return escolhidos


def _caso(conteudo: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(caso for caso in conteudo["casos"] if caso["id"] == codigo)


def _opcoes(passo: dict[str, Any]) -> list[str]:
    """A certa na posição 0 e as erradas depois; a tela vê a ordem sorteada."""
    return [passo["certa"], *(errada["texto"] for errada in passo["erradas"])]


def _pontos_banco(conteudo: dict[str, Any], estado: dict) -> Decimal:
    valor = Decimal(str(conteudo["pontos_por_decisao"])) * estado["acertos_de_primeira"]
    return valor.quantize(CENTAVO)


def _total_decisoes(conteudo: dict[str, Any], estado: dict) -> int:
    return sum(len(_caso(conteudo, codigo)["passos"]) for codigo in estado["casos"])


def _nome(conteudo: dict[str, Any], estado: dict, indice: int) -> str:
    return f"Caso {indice + 1} · {_caso(conteudo, estado['casos'][indice])['tipo']}"


class _CadeiaBanco:
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        casos = _sortear_casos(conteudo, semente)
        ordens = []
        for codigo in casos:
            por_passo = []
            for numero, passo in enumerate(_caso(conteudo, codigo)["passos"]):
                indices = list(range(len(_opcoes(passo))))
                random.Random(f"{semente}:{codigo}:{numero}").shuffle(indices)
                por_passo.append(indices)
            ordens.append(por_passo)
        return {
            "versao": VERSAO_BANCO,
            "casos": casos,
            "ordens": ordens,
            "caso": 0,
            "passo": 0,
            "tentativas": 0,
            "descartadas": [],
            "acertos_de_primeira": 0,
            "decisoes": 0,
            "achados": [[] for _ in casos],
            "aguardando_proximo": False,
            "fim": False,
        }

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        exigir(not estado["fim"], "Esta partida já terminou.")
        if estado["aguardando_proximo"]:
            exigir(acao.get("tipo") == PROXIMO, "Passe para o próximo caso.")
            estado["caso"] += 1
            estado["passo"] = 0
            estado["aguardando_proximo"] = False
            return {"resultado": PROXIMO}

        exigir(acao.get("tipo") == ESCOLHER, "Escolha uma das opções.")
        caso = _caso(conteudo, estado["casos"][estado["caso"]])
        passo = caso["passos"][estado["passo"]]
        ordem = estado["ordens"][estado["caso"]][estado["passo"]]
        posicao = inteiro(acao, "opcao")
        exigir(0 <= posicao < len(ordem), "Opção inexistente.")
        exigir(posicao not in estado["descartadas"], "Essa opção já foi descartada.")

        indice = ordem[posicao]
        melhoria = bool(passo.get("melhoria"))
        if indice != 0:
            estado["tentativas"] += 1
            estado["descartadas"].append(posicao)
            return {
                "resultado": "errada",
                "melhoria": melhoria,
                "explicacao": passo["erradas"][indice - 1]["explicacao"],
            }

        de_primeira = estado["tentativas"] == 0
        if de_primeira:
            estado["acertos_de_primeira"] += 1
        estado["decisoes"] += 1
        estado["achados"][estado["caso"]].append(passo["certa"])
        estado["passo"] += 1
        estado["tentativas"] = 0
        estado["descartadas"] = []
        caso_concluido = estado["passo"] >= len(caso["passos"])
        if caso_concluido:
            if estado["caso"] + 1 < len(estado["casos"]):
                estado["aguardando_proximo"] = True
            else:
                estado["fim"] = True
        return {
            "resultado": "certa",
            "melhoria": melhoria,
            "pontos": str(Decimal(str(conteudo["pontos_por_decisao"])) if de_primeira else 0),
            "caso_concluido": caso_concluido,
        }

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        indice = estado["caso"]
        caso = _caso(conteudo, estado["casos"][indice])
        base = {
            "jogo": "CADEIA_PORQUES",
            "versao": VERSAO_BANCO,
            "casos_total": len(estado["casos"]),
            "caso_numero": indice + 1,
            "caso": {
                "nome": _nome(conteudo, estado, indice),
                "problema": caso["problema"],
                "pistas": caso["pistas"],
            },
            "passos_por_caso": [
                len(_caso(conteudo, codigo)["passos"]) for codigo in estado["casos"]
            ],
            "passos_total": len(caso["passos"]),
            "passo": estado["passo"],
            "achados": estado["achados"][indice],
            "decisoes": estado["decisoes"],
            "decisoes_total": _total_decisoes(conteudo, estado),
            "pontos": str(_pontos_banco(conteudo, estado)),
        }
        if estado["fim"]:
            pontos = _pontos_banco(conteudo, estado)
            return {
                **base,
                "etapa": "fim",
                "acertos_de_primeira": estado["acertos_de_primeira"],
                "classificacao": faixa(conteudo["faixas"], float(pontos)),
                "licao": conteudo.get("feedback_educativo"),
            }
        if estado["aguardando_proximo"]:
            return {
                **base,
                "etapa": "caso_concluido",
                "proximo": _nome(conteudo, estado, indice + 1),
            }
        passo = caso["passos"][estado["passo"]]
        textos = _opcoes(passo)
        return {
            **base,
            "etapa": "melhoria" if passo.get("melhoria") else "porques",
            "pergunta": passo["pergunta"],
            "opcoes": [
                {"texto": textos[original], "descartada": posicao in estado["descartadas"]}
                for posicao, original in enumerate(estado["ordens"][indice][estado["passo"]])
            ],
        }

    def terminou(self, estado: dict) -> bool:
        return bool(estado["fim"])

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        # Fechou a página ou acabou o tempo no meio: valem as decisões já
        # acertadas de primeira.
        return _pontos_banco(conteudo, estado)

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        return {
            "jogo": "CADEIA_PORQUES",
            "versao": VERSAO_BANCO,
            "casos": list(estado["casos"]),
            "decisoes": estado["decisoes"],
            "decisoes_total": _total_decisoes(conteudo, estado),
            "acertos_de_primeira": estado["acertos_de_primeira"],
        }


# --------------------------------------------------------------------------
# Escolha da versão pelo conteúdo gravado
# --------------------------------------------------------------------------
_SIMPLES = _CadeiaSimples()
_BANCO = _CadeiaBanco()


def _versao(conteudo: dict[str, Any]) -> _CadeiaSimples | _CadeiaBanco:
    return _BANCO if "casos" in conteudo else _SIMPLES


class _Cadeia:
    """Despacha para a versão do conteúdo da pergunta-jogo.

    O conteúdo fica gravado na pergunta, e a partida guarda o estado no
    formato daquela versão: campanhas antigas seguem na versão simples.
    """

    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict:
        return _versao(conteudo).iniciar(conteudo, semente, agora)

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]:
        return _versao(conteudo).jogar(conteudo, estado, acao, agora)

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict:
        return _versao(conteudo).visivel(conteudo, estado, agora)

    def terminou(self, estado: dict) -> bool:
        if estado.get("versao") == VERSAO_BANCO:
            return _BANCO.terminou(estado)
        return _SIMPLES.terminou(estado)

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal:
        return _versao(conteudo).pontos(conteudo, estado, agora, abandonada=abandonada)

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]:
        return _versao(conteudo).detalhe(conteudo, estado)


MOTOR = _Cadeia()
