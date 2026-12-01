"""Motores das estações-jogo da SDQ26.

Cada motor reproduz, no servidor, a mecânica do jogo aprovado (pacote SDQ26,
03_Estacoes). O navegador só manda a jogada ("cliquei aqui", "escolhi a
opção 2"); quem sabe se acertou, quanto vale e o que mostrar em seguida é o
motor. Assim o gabarito e a pontuação nunca dependem do navegador.

Contrato de um motor:

* ``iniciar(conteudo, semente, agora)`` → estado inicial (só no servidor);
* ``jogar(conteudo, estado, acao, agora)`` → altera o estado e devolve o
  retorno da jogada, que pode revelar a resposta **daquela** jogada;
* ``visivel(conteudo, estado, agora)`` → o que a tela pode mostrar agora;
* ``terminou(estado)``;
* ``pontos(conteudo, estado, agora, abandonada)`` → pontuação de 0 a 100;
* ``detalhe(conteudo, estado)`` → resumo gravado na resposta.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from app.core.erros import Conflito
from app.models.enums import TipoQuestao

CENTAVO = Decimal("0.01")


class Motor(Protocol):
    def iniciar(self, conteudo: dict[str, Any], semente: str, agora: datetime) -> dict: ...

    def jogar(
        self, conteudo: dict[str, Any], estado: dict, acao: dict[str, Any], agora: datetime
    ) -> dict[str, Any]: ...

    def visivel(self, conteudo: dict[str, Any], estado: dict, agora: datetime) -> dict: ...

    def terminou(self, estado: dict) -> bool: ...

    def pontos(
        self, conteudo: dict[str, Any], estado: dict, agora: datetime, *, abandonada: bool
    ) -> Decimal: ...

    def detalhe(self, conteudo: dict[str, Any], estado: dict) -> dict[str, Any]: ...


def arredondar(valor: float | Decimal) -> Decimal:
    """Como o ``Math.round`` dos jogos originais: meio para cima."""
    return Decimal(str(valor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(CENTAVO)


def faixa(faixas: list[dict[str, Any]], valor: float) -> dict[str, str]:
    """A primeira faixa cujo mínimo o valor alcança (faixas em ordem decrescente)."""
    for item in faixas:
        if valor >= item["minimo"]:
            return {"titulo": item["titulo"], "texto": item["texto"]}
    return {"titulo": "", "texto": ""}


def exigir(condicao: bool, mensagem: str) -> None:
    if not condicao:
        raise Conflito(mensagem)


def inteiro(acao: dict[str, Any], campo: str) -> int:
    valor = acao.get(campo)
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise Conflito("Jogada inválida.")
    return valor


def motor_de(tipo: TipoQuestao) -> Motor:
    # Importados aqui para cada motor poder usar os utilitários acima.
    from app.services.jogos import cadeia, caminhos, cena, relogio

    motores: dict[TipoQuestao, Motor] = {
        TipoQuestao.CENA_COM_ERROS: cena.MOTOR,
        TipoQuestao.CAMINHOS_DECISAO: caminhos.MOTOR,
        TipoQuestao.CADEIA_PORQUES: cadeia.MOTOR,
        TipoQuestao.CONTRA_O_RELOGIO: relogio.MOTOR,
    }
    if tipo not in motores:
        raise Conflito("Esta pergunta não é uma estação-jogo.")
    return motores[tipo]
