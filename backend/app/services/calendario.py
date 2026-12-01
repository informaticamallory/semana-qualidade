"""Regras de liberação e prazo dos desafios diários (seções 8 e 9).

Tudo aqui é calculado a partir do relógio do **servidor**. O navegador nunca
informa que horas são, nem se um desafio está liberado.

Três datas definem um desafio, e cada uma tem um papel:

* ``liberar_em`` — o dia programado. É o "dia do desafio" para o atraso.
* ``liberado_manualmente_em`` — quando a gestão abriu à mão ("Liberar agora").
  Antes do dia programado, só antecipa o acesso; depois de um bloqueio, reabre.
* ``bloqueado_manualmente_em`` — enquanto preenchido, a estação fica fechada,
  qualquer que seja a data.

O atraso **nunca começa antes do dia programado**: antecipar não penaliza quem
responde antes do dia, e reabrir depois de um bloqueio recomeça a contagem dali
— os dias em que a estação ficou fechada não contam contra ninguém.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from app.core.tempo import agora_utc, data_local, dias_de_atraso, garantir_utc
from app.models.campanha import Campanha, DesafioDiario
from app.models.enums import PoliticaAtraso
from app.services.pontuacao import fator_reducao, percentual_recebido


class SituacaoDesafio(StrEnum):
    BLOQUEADO = "BLOQUEADO"
    DISPONIVEL = "DISPONIVEL"
    ENCERRADO = "ENCERRADO"


@dataclass(frozen=True, slots=True)
class EstadoDesafio:
    """Situação de um desafio num instante, do ponto de vista do participante."""

    situacao: SituacaoDesafio
    liberado_em: datetime
    encerra_em: datetime | None
    dias_atraso: int
    fator_reducao: Decimal
    percentual_disponivel: Decimal
    aceita_resposta: bool
    atrasado: bool
    # Fechado pela gestão: não abre sozinho na data programada.
    bloqueado_pela_gestao: bool = False
    # De quando conta o atraso (ver inicio_do_prazo). É o que respostas e
    # sugestões gravam como referência, para a memória de cálculo fechar com
    # os dias de atraso registrados.
    prazo_desde: datetime | None = None

    @property
    def liberado(self) -> bool:
        return self.situacao is not SituacaoDesafio.BLOQUEADO


def bloqueado_pela_gestao(desafio: DesafioDiario) -> bool:
    return desafio.bloqueado_manualmente_em is not None


def liberado_em(desafio: DesafioDiario) -> datetime:
    """Instante em que o acesso abre (ou abriu).

    A liberação manual antecipa a data programada, nunca a atrasa. O bloqueio
    pela gestão é tratado à parte: ver ``esta_liberado`` e ``estado``.
    """
    programado = garantir_utc(desafio.liberar_em)
    if desafio.liberado_manualmente_em is None:
        return programado
    return min(garantir_utc(desafio.liberado_manualmente_em), programado)


def inicio_do_prazo(desafio: DesafioDiario) -> datetime:
    """Referência do atraso: o dia programado, ou a reabertura, o que vier depois.

    * Liberado antes da hora: o atraso só começa no dia programado.
    * Reaberto depois de um bloqueio, já passado o dia programado: o atraso
      recomeça na reabertura, e os dias fechados não penalizam ninguém.
    """
    programado = garantir_utc(desafio.liberar_em)
    if desafio.liberado_manualmente_em is None:
        return programado
    return max(garantir_utc(desafio.liberado_manualmente_em), programado)


def estado(
    desafio: DesafioDiario,
    campanha: Campanha,
    agora: datetime | None = None,
) -> EstadoDesafio:
    """Calcula a situação do desafio e quantos pontos ainda valem."""
    instante = garantir_utc(agora) if agora is not None else agora_utc()
    abertura = liberado_em(desafio)
    encerramento = (
        garantir_utc(desafio.encerrar_em) if desafio.encerrar_em is not None else None
    )

    fechado_pela_gestao = bloqueado_pela_gestao(desafio)
    if fechado_pela_gestao or instante < abertura:
        # Fechado: nada é revelado — nem pontuação, nem conteúdo.
        return EstadoDesafio(
            situacao=SituacaoDesafio.BLOQUEADO,
            liberado_em=abertura,
            encerra_em=encerramento,
            dias_atraso=0,
            fator_reducao=Decimal("1.000000"),
            percentual_disponivel=Decimal("100.00"),
            aceita_resposta=False,
            atrasado=False,
            bloqueado_pela_gestao=fechado_pela_gestao,
            prazo_desde=inicio_do_prazo(desafio),
        )

    prazo_desde = inicio_do_prazo(desafio)
    atraso = dias_de_atraso(prazo_desde, instante)
    politica = campanha.politica_atraso

    # Dois encerramentos possíveis: o do próprio desafio e o fim da campanha.
    # Responder atrasado vale dentro do período (seção 8.3), não depois dele
    # (seção 19) — sem este corte, uma campanha esquecida como publicada
    # seguiria pontuando e mexendo no ranking indefinidamente.
    #
    # O fim da campanha é uma data local, então a comparação também é: às
    # 23h59 do último dia em São Paulo, em UTC já é o dia seguinte.
    fim_do_desafio = encerramento is not None and instante > encerramento
    fim_da_campanha = data_local(instante) > campanha.data_fim
    encerrado = fim_do_desafio or fim_da_campanha

    # Respostas atrasadas dependem da regra da campanha e do próprio desafio
    # (seção 8.1). Passado o encerramento, ninguém mais responde.
    atraso_permitido = campanha.permite_resposta_atrasada and desafio.aceita_resposta_atrasada
    aceita = not encerrado and (atraso == 0 or atraso_permitido)

    return EstadoDesafio(
        situacao=SituacaoDesafio.ENCERRADO if encerrado else SituacaoDesafio.DISPONIVEL,
        liberado_em=abertura,
        encerra_em=encerramento,
        dias_atraso=atraso,
        fator_reducao=fator_reducao(atraso, politica),
        percentual_disponivel=percentual_recebido(atraso, politica),
        aceita_resposta=aceita,
        atrasado=atraso > 0,
        prazo_desde=prazo_desde,
    )


def esta_liberado(desafio: DesafioDiario, agora: datetime | None = None) -> bool:
    """Atalho para checagens de autorização, sem precisar da campanha."""
    if bloqueado_pela_gestao(desafio):
        return False
    instante = garantir_utc(agora) if agora is not None else agora_utc()
    return instante >= liberado_em(desafio)


def politica_da_campanha(campanha: Campanha) -> PoliticaAtraso:
    return campanha.politica_atraso
