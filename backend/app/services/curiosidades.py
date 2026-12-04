"""Curiosidade do dia: o "Você sabia?" da tela inicial do participante.

Cada estação tem a sua, mostrada no dia em que ela abre; o último dia da
campanha (encerramento, sem estação nova) tem a da campanha. A gestão pode
trocar qualquer uma; em branco, vale a sugestão daqui — assim o cartão
nunca fica vazio (decisão do cliente, 04/12/2026).

As sugestões são fatos históricos conhecidos, sem números ou estatísticas que
precisariam de fonte. Mesmo assim, a Qualidade deve conferi-las.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from app.core.tempo import data_local
from app.models.campanha import Campanha, Estacao
from app.models.enums import AtitudeEstacao

SUGESTOES: dict[AtitudeEstacao, str] = {
    AtitudeEstacao.PERCEBER: (
        "Na Toyota, o princípio “Genchi Genbutsu” (ir e ver) ensina que um problema de "
        "Qualidade se entende no lugar onde ele acontece, e não só pelo relatório."
    ),
    AtitudeEstacao.FAZER: (
        "O checklist da aviação nasceu em 1935: um avião de teste da Boeing caiu porque a "
        "trava dos comandos não foi solta antes da decolagem. Desde então, seguir o padrão "
        "virou regra."
    ),
    AtitudeEstacao.DECIDIR: (
        "Na Toyota, qualquer operador pode puxar a corda “Andon” e parar a linha ao ver um "
        "problema. Parar cedo custa menos do que deixar o defeito seguir."
    ),
    AtitudeEstacao.AGIR: (
        "O ciclo PDCA (Planejar, Fazer, Checar, Agir) foi popularizado por W. Edwards Deming "
        "no Japão do pós-guerra e até hoje é a base de muitos sistemas de Qualidade."
    ),
    AtitudeEstacao.AVALIAR: (
        "Em 1858, Florence Nightingale usou gráficos para mostrar que a maioria das mortes de "
        "soldados na Guerra da Crimeia vinha de doenças evitáveis. Os dados mudaram as "
        "decisões."
    ),
    AtitudeEstacao.MELHORAR: (
        "Os “5 Porquês” vêm de Sakichi Toyoda, fundador do grupo Toyota: perguntar "
        "“por quê?” várias vezes leva do sintoma à causa do problema."
    ),
}

SUGESTAO_ENCERRAMENTO = (
    "“Kaizen” quer dizer “mudança para melhor” em japonês: pequenas melhorias feitas "
    "todos os dias, por todas as pessoas."
)


def _texto(valor: str | None) -> str | None:
    limpo = (valor or "").strip()
    return limpo or None


def sugestao_da_estacao(estacao: Estacao) -> str:
    return SUGESTOES.get(estacao.atitude, SUGESTAO_ENCERRAMENTO)


def da_estacao(estacao: Estacao) -> str:
    """A da gestão, ou a sugestão da atitude."""
    return _texto(estacao.curiosidade) or sugestao_da_estacao(estacao)


def do_encerramento(campanha: Campanha) -> str:
    return _texto(campanha.curiosidade_encerramento) or SUGESTAO_ENCERRAMENTO


def do_aquecimento(campanha: Campanha) -> str | None:
    """Recado antes da primeira estação abrir. Sem sugestão: vazio, nada."""
    return _texto(campanha.curiosidade_aquecimento)


@dataclass(slots=True)
class Curiosidade:
    texto: str
    estacao: Estacao | None = None
    tipo: str = "ESTACAO"  # ESTACAO, AQUECIMENTO ou ENCERRAMENTO


def do_dia(
    campanha: Campanha,
    liberadas: Iterable[tuple[Estacao, datetime]],
    *,
    todas_liberadas: bool,
    hoje: date,
) -> list[Curiosidade]:
    """As curiosidades a mostrar hoje.

    ``liberadas``: as estações ativas já abertas, com o momento da abertura.
    Valem as do último dia em que alguma abriu — o dia de hoje, ou o anterior
    enquanto a próxima não abre (antes das 8h, por exemplo). Com todas abertas
    e esse dia já passado, é o encerramento. Antes da primeira abertura, o
    aquecimento, se a gestão escreveu um; senão, nada.
    """
    por_dia: dict[date, list[Estacao]] = {}
    for estacao, abertura in liberadas:
        por_dia.setdefault(data_local(abertura), []).append(estacao)
    if not por_dia:
        aquecimento = do_aquecimento(campanha)
        return [Curiosidade(texto=aquecimento, tipo="AQUECIMENTO")] if aquecimento else []

    ultimo_dia = max(por_dia)
    if todas_liberadas and hoje > ultimo_dia:
        return [Curiosidade(texto=do_encerramento(campanha), tipo="ENCERRAMENTO")]
    estacoes = sorted(por_dia[ultimo_dia], key=lambda item: item.ordem)
    return [Curiosidade(texto=da_estacao(item), estacao=item) for item in estacoes]
