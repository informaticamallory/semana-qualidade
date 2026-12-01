"""Regra de pontuacao regressiva por atraso (secao 9)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.models.enums import PoliticaAtraso
from app.services.pontuacao import (
    aplicar_atraso,
    fator_reducao,
    percentual_recebido,
)

PADRAO = PoliticaAtraso.DIVISOR_DIAS_MAIS_UM


@pytest.mark.parametrize(
    ("dias", "percentual_esperado"),
    [
        (0, "100.00"),
        (1, "50.00"),
        (2, "33.33"),
        (3, "25.00"),
        (4, "20.00"),
        (5, "16.67"),
        (6, "14.29"),
    ],
)
def test_tabela_de_percentuais_do_escopo(dias: int, percentual_esperado: str) -> None:
    assert percentual_recebido(dias, PADRAO) == Decimal(percentual_esperado)


@pytest.mark.parametrize(
    ("dias", "pontos_esperados"),
    [
        (0, "120.00"),
        (1, "60.00"),
        (2, "40.00"),
        (3, "30.00"),
        (4, "24.00"),
    ],
)
def test_exemplo_de_120_pontos_da_secao_9_1(dias: int, pontos_esperados: str) -> None:
    resultado = aplicar_atraso(Decimal("120.00"), dias, PADRAO)
    assert resultado.pontuacao_final == Decimal(pontos_esperados)
    assert resultado.pontuacao_bruta == Decimal("120.00")
    assert resultado.dias_atraso == dias


def test_exemplo_de_sugestao_da_secao_9_4() -> None:
    """Nota 90 com 2 dias de atraso resulta em 30 pontos."""
    assert aplicar_atraso(Decimal("90"), 2, PADRAO).pontuacao_final == Decimal("30.00")


def test_exemplo_de_sugestao_da_secao_13_4() -> None:
    """Nota 100 com 1 dia de atraso resulta em 50 pontos."""
    assert aplicar_atraso(Decimal("100"), 1, PADRAO).pontuacao_final == Decimal("50.00")


def test_regra_continua_para_atrasos_grandes() -> None:
    resultado = aplicar_atraso(Decimal("100"), 9, PADRAO)
    assert resultado.pontuacao_final == Decimal("10.00")
    assert resultado.fator_reducao == Decimal("0.100000")


def test_arredondamento_para_duas_casas_meio_para_cima() -> None:
    # 100 / 3 = 33.3333... -> 33.33
    assert aplicar_atraso(Decimal("100"), 2, PADRAO).pontuacao_final == Decimal("33.33")
    # 70 / 3 = 23.3333... -> 23.33
    assert aplicar_atraso(Decimal("70"), 2, PADRAO).pontuacao_final == Decimal("23.33")
    # 5 / 2 = 2.5 -> 2.50 (sem perda)
    assert aplicar_atraso(Decimal("5"), 1, PADRAO).pontuacao_final == Decimal("2.50")
    # 0.05 / 2 = 0.025 -> 0.03 (ROUND_HALF_UP)
    assert aplicar_atraso(Decimal("0.05"), 1, PADRAO).pontuacao_final == Decimal("0.03")


def test_atraso_negativo_e_tratado_como_zero() -> None:
    resultado = aplicar_atraso(Decimal("80"), -5, PADRAO)
    assert resultado.dias_atraso == 0
    assert resultado.pontuacao_final == Decimal("80.00")


def test_pontuacao_bruta_negativa_e_rejeitada() -> None:
    with pytest.raises(ValueError):
        aplicar_atraso(Decimal("-1"), 0, PADRAO)


def test_pontuacao_final_nunca_supera_a_bruta() -> None:
    for dias in range(0, 30):
        resultado = aplicar_atraso(Decimal("97.37"), dias, PADRAO)
        assert resultado.pontuacao_final <= resultado.pontuacao_bruta
        assert resultado.pontuacao_final >= Decimal("0")


def test_politica_sem_reducao_preserva_os_pontos() -> None:
    resultado = aplicar_atraso(Decimal("120"), 4, PoliticaAtraso.SEM_REDUCAO)
    assert resultado.pontuacao_final == Decimal("120.00")
    assert resultado.fator_reducao == Decimal("1.000000")
    assert resultado.pontos_perdidos == Decimal("0.00")


def test_pontos_perdidos_por_atraso() -> None:
    resultado = aplicar_atraso(Decimal("120"), 1, PADRAO)
    assert resultado.pontos_perdidos == Decimal("60.00")


def test_fator_tem_seis_casas_decimais() -> None:
    assert fator_reducao(2, PADRAO) == Decimal("0.333333")
    assert fator_reducao(6, PADRAO) == Decimal("0.142857")


def test_pontuacao_zero_continua_zero() -> None:
    assert aplicar_atraso(Decimal("0"), 3, PADRAO).pontuacao_final == Decimal("0.00")


def test_aceita_int_float_e_str() -> None:
    assert aplicar_atraso(120, 1, PADRAO).pontuacao_final == Decimal("60.00")
    assert aplicar_atraso("120", 1, PADRAO).pontuacao_final == Decimal("60.00")
    assert aplicar_atraso(120.0, 1, PADRAO).pontuacao_final == Decimal("60.00")
