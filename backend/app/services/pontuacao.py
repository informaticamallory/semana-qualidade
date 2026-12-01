"""Regra de pontuacao regressiva por atraso (secao 9).

    Pontos finais = Pontos conquistados / (dias de atraso + 1)

Este modulo e intencionalmente puro: nao toca no banco, nao le o relogio e nao
confia em nada vindo do navegador. Quem fornece ``dias_atraso`` e sempre o
servidor, a partir de ``app.core.tempo.dias_de_atraso``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.models.enums import PoliticaAtraso

CENTAVO = Decimal("0.01")
PRECISAO_FATOR = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class ResultadoPontuacao:
    """Memoria de calculo completa, gravada junto com a resposta."""

    pontuacao_bruta: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_final: Decimal
    politica: PoliticaAtraso

    @property
    def pontos_perdidos(self) -> Decimal:
        return (self.pontuacao_bruta - self.pontuacao_final).quantize(CENTAVO, ROUND_HALF_UP)


def fator_reducao(dias_atraso: int, politica: PoliticaAtraso) -> Decimal:
    """Fracao dos pontos que o participante recebe.

    0 dias -> 1; 1 dia -> 1/2; 2 dias -> 1/3; e assim por diante.
    """
    dias = max(0, int(dias_atraso))
    if politica is PoliticaAtraso.SEM_REDUCAO:
        return Decimal("1.000000")
    return (Decimal(1) / Decimal(dias + 1)).quantize(PRECISAO_FATOR, ROUND_HALF_UP)


def percentual_recebido(dias_atraso: int, politica: PoliticaAtraso) -> Decimal:
    """Percentual exibido ao colaborador antes de responder (0 a 100)."""
    return (fator_reducao(dias_atraso, politica) * 100).quantize(CENTAVO, ROUND_HALF_UP)


def aplicar_atraso(
    pontuacao_bruta: Decimal | int | float | str,
    dias_atraso: int,
    politica: PoliticaAtraso = PoliticaAtraso.DIVISOR_DIAS_MAIS_UM,
) -> ResultadoPontuacao:
    """Aplica a regressao e devolve a memoria de calculo.

    A divisao usa o valor exato (nao o fator arredondado) para evitar erro
    acumulado; so o resultado final e arredondado para duas casas.
    """
    bruta = Decimal(str(pontuacao_bruta)).quantize(CENTAVO, ROUND_HALF_UP)
    if bruta < 0:
        raise ValueError("A pontuacao bruta nao pode ser negativa.")

    dias = max(0, int(dias_atraso))

    if politica is PoliticaAtraso.SEM_REDUCAO:
        final = bruta
    else:
        final = (bruta / Decimal(dias + 1)).quantize(CENTAVO, ROUND_HALF_UP)

    return ResultadoPontuacao(
        pontuacao_bruta=bruta,
        dias_atraso=dias,
        fator_reducao=fator_reducao(dias, politica),
        pontuacao_final=final,
        politica=politica,
    )
