"""Utilitarios de data e hora.

Regra do projeto: tudo e **armazenado em UTC** e **exibido/calculado em
America/Sao_Paulo**. O calculo de atraso usa dias de calendario no fuso local
(secao 9.2 do escopo), nunca o horario enviado pelo navegador.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings

FUSO_LOCAL = ZoneInfo(settings.timezone)


def agora_utc() -> datetime:
    """Instante atual, com tzinfo UTC."""
    return datetime.now(UTC)


def garantir_utc(valor: datetime) -> datetime:
    """Normaliza um datetime para UTC.

    Valores ingenuos (sem tzinfo) sao tratados como ja estando em UTC, que e
    como o SQLAlchemy devolve colunas de bancos sem suporte a timezone.
    """
    if valor.tzinfo is None:
        return valor.replace(tzinfo=UTC)
    return valor.astimezone(UTC)


def para_local(valor: datetime) -> datetime:
    """Converte um datetime para o fuso de exibicao."""
    return garantir_utc(valor).astimezone(FUSO_LOCAL)


def data_local(valor: datetime) -> date:
    """Data de calendario no fuso local."""
    return para_local(valor).date()


def hoje_local() -> date:
    return data_local(agora_utc())


def dias_de_atraso(liberado_em: datetime, respondido_em: datetime) -> int:
    """Dias de atraso entre a liberacao e a resposta.

    Compara datas de calendario locais. Um desafio liberado na segunda e
    respondido na terca tem 1 dia de atraso, qualquer que seja o horario.
    Nunca retorna valor negativo.
    """
    delta = (data_local(respondido_em) - data_local(liberado_em)).days
    return max(0, delta)
