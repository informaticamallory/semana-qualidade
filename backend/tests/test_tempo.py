"""Calculo de atraso em dias de calendario no fuso America/Sao_Paulo."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.tempo import FUSO_LOCAL, data_local, dias_de_atraso, garantir_utc, para_local


def _local(ano: int, mes: int, dia: int, hora: int = 0, minuto: int = 0) -> datetime:
    """Monta um instante a partir do horario local de Sao Paulo."""
    return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO_LOCAL)


def test_resposta_no_mesmo_dia_nao_tem_atraso() -> None:
    liberacao = _local(2026, 5, 11, 8, 0)
    resposta = _local(2026, 5, 11, 23, 59)
    assert dias_de_atraso(liberacao, resposta) == 0


def test_resposta_no_dia_seguinte_tem_um_dia_de_atraso_independente_da_hora() -> None:
    """Segunda 08:00 -> terca 00:05 ja conta como 1 dia (secao 9.2)."""
    liberacao = _local(2026, 5, 11, 8, 0)
    assert dias_de_atraso(liberacao, _local(2026, 5, 12, 0, 5)) == 1
    assert dias_de_atraso(liberacao, _local(2026, 5, 12, 23, 59)) == 1


def test_atraso_acumula_por_dia_de_calendario() -> None:
    liberacao = _local(2026, 5, 11, 8, 0)
    for dias in range(0, 8):
        resposta = _local(2026, 5, 11, 15, 0) + timedelta(days=dias)
        assert dias_de_atraso(liberacao, resposta) == dias


def test_resposta_antes_da_liberacao_nunca_gera_atraso_negativo() -> None:
    liberacao = _local(2026, 5, 11, 8, 0)
    resposta = _local(2026, 5, 10, 8, 0)
    assert dias_de_atraso(liberacao, resposta) == 0


def test_virada_de_dia_usa_o_fuso_local_e_nao_utc() -> None:
    """23:30 em Sao Paulo ja e o dia seguinte em UTC; o atraso usa o local."""
    liberacao = _local(2026, 5, 11, 9, 0)
    resposta_local_mesmo_dia = _local(2026, 5, 11, 23, 30)

    assert resposta_local_mesmo_dia.astimezone(UTC).date() != data_local(
        resposta_local_mesmo_dia
    )
    assert dias_de_atraso(liberacao, resposta_local_mesmo_dia) == 0


def test_datetime_ingenuo_e_tratado_como_utc() -> None:
    """E assim que o SQLAlchemy devolve colunas de bancos sem timezone."""
    ingenuo = datetime(2026, 5, 11, 12, 0)
    assert garantir_utc(ingenuo).tzinfo is UTC
    assert para_local(ingenuo).hour == 9  # UTC-3


def test_conversao_para_local_preserva_o_instante() -> None:
    utc = datetime(2026, 5, 11, 12, 0, tzinfo=UTC)
    assert para_local(utc).astimezone(UTC) == utc
