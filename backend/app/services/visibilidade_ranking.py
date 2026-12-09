"""Ranking oculto para os participantes (pedido do cliente, 09/12/2026).

Na aba Ranking a gestão escolhe:

* **Visível**: como sempre foi;
* **Oculto**: some agora, até a gestão mudar;
* **Programar**: some a partir de uma data e hora e, se quiser, volta em
  outra. Quem decide é o relógio do servidor, sem ninguém precisar mexer.

Oculto, o participante não recebe a classificação nem a própria posição (na
aba Ranking, em Minha Gamificação e no telão, que segue o mesmo controle). Os
pontos da própria pessoa continuam aparecendo. A gestão vê tudo, sempre,
menos no modo colaborador, em que vê o que o participante vê.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.core.erros import ErroDominio
from app.core.tempo import agora_utc, garantir_utc
from app.models.campanha import Campanha

Modo = Literal["VISIVEL", "OCULTO", "PROGRAMADO"]


@dataclass(slots=True, frozen=True)
class Situacao:
    oculto: bool
    # Quando volta a aparecer, se estiver programado.
    volta_em: datetime | None = None


def modo(campanha: Campanha) -> Modo:
    if campanha.ranking_oculto:
        return "OCULTO"
    if campanha.ranking_ocultar_em is not None:
        return "PROGRAMADO"
    return "VISIVEL"


def situacao(campanha: Campanha, agora: datetime | None = None) -> Situacao:
    """Se o ranking está oculto para os participantes neste instante."""
    if campanha.ranking_oculto:
        return Situacao(oculto=True)
    inicio = campanha.ranking_ocultar_em
    if inicio is None:
        return Situacao(oculto=False)
    instante = garantir_utc(agora or agora_utc())
    fim = campanha.ranking_mostrar_em
    inicio = garantir_utc(inicio)
    fim = garantir_utc(fim) if fim is not None else None
    if instante >= inicio and (fim is None or instante < fim):
        return Situacao(oculto=True, volta_em=fim)
    return Situacao(oculto=False)


def oculto_para(campanha: Campanha, *, gestao: bool) -> Situacao:
    """A situação para quem consulta: a gestão nunca tem o ranking oculto."""
    if gestao:
        return Situacao(oculto=False)
    return situacao(campanha)


def definir(
    campanha: Campanha,
    novo: Modo,
    ocultar_em: datetime | None,
    mostrar_em: datetime | None,
    agora: datetime | None = None,
) -> None:
    """Grava a escolha da gestão. Só o modo programado guarda as datas."""
    if novo == "VISIVEL":
        campanha.ranking_oculto = False
        campanha.ranking_ocultar_em = None
        campanha.ranking_mostrar_em = None
        return
    if novo == "OCULTO":
        campanha.ranking_oculto = True
        campanha.ranking_ocultar_em = None
        campanha.ranking_mostrar_em = None
        return

    if ocultar_em is None:
        raise ErroDominio("Informe a data e a hora em que o ranking vai ficar oculto.")
    inicio = garantir_utc(ocultar_em)
    fim = garantir_utc(mostrar_em) if mostrar_em is not None else None
    if fim is not None:
        if fim <= inicio:
            raise ErroDominio("A volta do ranking precisa ser depois da hora de ocultar.")
        if fim <= garantir_utc(agora or agora_utc()):
            raise ErroDominio("A data de volta do ranking já passou.")
    campanha.ranking_oculto = False
    campanha.ranking_ocultar_em = inicio
    campanha.ranking_mostrar_em = fim
