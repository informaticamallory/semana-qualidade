"""Regras de liberação e prazo dos desafios (seções 8 e 9)."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from app.core.tempo import FUSO_LOCAL
from app.models.campanha import Campanha, DesafioDiario
from app.models.enums import PoliticaAtraso
from app.services.calendario import (
    SituacaoDesafio,
    esta_liberado,
    estado,
    inicio_do_prazo,
    liberado_em,
)


def _instante(ano: int, mes: int, dia: int, hora: int = 8, minuto: int = 0) -> datetime:
    """Instante a partir do horário local de São Paulo."""
    return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO_LOCAL).astimezone(UTC)


def _campanha(**ajustes) -> Campanha:
    campanha = Campanha(
        nome="Teste",
        data_inicio=datetime(2026, 5, 11).date(),
        data_fim=datetime(2026, 5, 16).date(),
        politica_atraso=PoliticaAtraso.DIVISOR_DIAS_MAIS_UM,
        permite_resposta_atrasada=True,
    )
    for campo, valor in ajustes.items():
        setattr(campanha, campo, valor)
    return campanha


def _desafio(**ajustes) -> DesafioDiario:
    desafio = DesafioDiario(
        estacao_id=1,
        campanha_id=1,
        dia=1,
        liberar_em=_instante(2026, 5, 11, 8),
        aceita_resposta_atrasada=True,
        pontuacao_maxima=Decimal("120.00"),
    )
    for campo, valor in ajustes.items():
        setattr(desafio, campo, valor)
    return desafio


# --------------------------------------------------------------------------
def test_antes_da_liberacao_o_desafio_fica_bloqueado() -> None:
    resultado = estado(_desafio(), _campanha(), agora=_instante(2026, 5, 11, 7, 59))

    assert resultado.situacao is SituacaoDesafio.BLOQUEADO
    assert resultado.liberado is False
    assert resultado.aceita_resposta is False


def test_no_horario_da_liberacao_o_desafio_abre() -> None:
    resultado = estado(_desafio(), _campanha(), agora=_instante(2026, 5, 11, 8, 0))

    assert resultado.situacao is SituacaoDesafio.DISPONIVEL
    assert resultado.dias_atraso == 0
    assert resultado.percentual_disponivel == Decimal("100.00")
    assert resultado.atrasado is False


def test_resposta_no_mesmo_dia_vale_pontuacao_integral() -> None:
    resultado = estado(_desafio(), _campanha(), agora=_instante(2026, 5, 11, 23, 50))

    assert resultado.dias_atraso == 0
    assert resultado.percentual_disponivel == Decimal("100.00")


def test_dia_seguinte_reduz_para_metade_independente_da_hora() -> None:
    logo_apos = estado(_desafio(), _campanha(), agora=_instante(2026, 5, 12, 0, 5))
    fim_do_dia = estado(_desafio(), _campanha(), agora=_instante(2026, 5, 12, 23, 59))

    for resultado in (logo_apos, fim_do_dia):
        assert resultado.dias_atraso == 1
        assert resultado.percentual_disponivel == Decimal("50.00")
        assert resultado.atrasado is True
        assert resultado.aceita_resposta is True


def test_percentual_acompanha_os_dias_de_atraso() -> None:
    esperado = {0: "100.00", 1: "50.00", 2: "33.33", 3: "25.00", 4: "20.00"}
    for dias, percentual in esperado.items():
        resultado = estado(
            _desafio(), _campanha(), agora=_instante(2026, 5, 11 + dias, 10)
        )
        assert resultado.percentual_disponivel == Decimal(percentual)


def test_campanha_que_nao_aceita_atraso_fecha_a_resposta() -> None:
    resultado = estado(
        _desafio(),
        _campanha(permite_resposta_atrasada=False),
        agora=_instante(2026, 5, 12, 10),
    )

    assert resultado.situacao is SituacaoDesafio.DISPONIVEL
    assert resultado.atrasado is True
    assert resultado.aceita_resposta is False


def test_desafio_que_nao_aceita_atraso_fecha_a_resposta() -> None:
    """A regra pode ser do desafio, não só da campanha (seção 8.1)."""
    resultado = estado(
        _desafio(aceita_resposta_atrasada=False),
        _campanha(),
        agora=_instante(2026, 5, 12, 10),
    )

    assert resultado.aceita_resposta is False


def test_apos_o_encerramento_ninguem_mais_responde() -> None:
    desafio = _desafio(encerrar_em=_instante(2026, 5, 13, 23, 59))

    antes = estado(desafio, _campanha(), agora=_instante(2026, 5, 13, 20))
    depois = estado(desafio, _campanha(), agora=_instante(2026, 5, 14, 0, 10))

    assert antes.situacao is SituacaoDesafio.DISPONIVEL
    assert antes.aceita_resposta is True
    assert depois.situacao is SituacaoDesafio.ENCERRADO
    assert depois.aceita_resposta is False


def test_liberacao_manual_antecipa_a_abertura() -> None:
    desafio = _desafio(liberado_manualmente_em=_instante(2026, 5, 10, 14))

    assert liberado_em(desafio) == _instante(2026, 5, 10, 14)
    assert estado(desafio, _campanha(), agora=_instante(2026, 5, 10, 15)).liberado is True


def test_liberacao_manual_nunca_atrasa_a_abertura() -> None:
    """Um registro posterior à data programada não adia o desafio."""
    desafio = _desafio(liberado_manualmente_em=_instante(2026, 5, 20, 9))

    assert liberado_em(desafio) == _instante(2026, 5, 11, 8)


def test_antecipar_nao_adianta_o_atraso() -> None:
    """Liberado antes da hora: o atraso só começa no dia programado.

    Antes, a contagem partia da liberação manual — quem respondia no próprio
    dia programado saía com um dia de atraso. A regra mudou por decisão do
    negócio: antecipar dá acesso, não encurta o prazo.
    """
    desafio = _desafio(liberado_manualmente_em=_instante(2026, 5, 8, 14))

    antes_do_dia = estado(desafio, _campanha(), agora=_instante(2026, 5, 10, 9))
    no_dia = estado(desafio, _campanha(), agora=_instante(2026, 5, 11, 9))
    dia_seguinte = estado(desafio, _campanha(), agora=_instante(2026, 5, 12, 9))

    assert antes_do_dia.liberado is True
    assert antes_do_dia.dias_atraso == 0
    assert antes_do_dia.percentual_disponivel == Decimal("100.00")
    assert no_dia.dias_atraso == 0
    assert dia_seguinte.dias_atraso == 1
    assert antes_do_dia.prazo_desde == _instante(2026, 5, 11, 8)


def test_bloqueado_pela_gestao_fecha_mesmo_depois_da_data() -> None:
    desafio = _desafio(bloqueado_manualmente_em=_instante(2026, 5, 12, 9))

    resultado = estado(desafio, _campanha(), agora=_instante(2026, 5, 13, 10))

    assert resultado.situacao is SituacaoDesafio.BLOQUEADO
    assert resultado.liberado is False
    assert resultado.aceita_resposta is False
    assert resultado.bloqueado_pela_gestao is True
    assert esta_liberado(desafio, _instante(2026, 5, 13, 10)) is False


def test_reabrir_depois_do_bloqueio_recomeca_o_atraso() -> None:
    """Os dias em que a estação ficou fechada não penalizam ninguém."""
    # Programado para 11/05, bloqueado e reaberto pela gestão em 14/05.
    desafio = _desafio(liberado_manualmente_em=_instante(2026, 5, 14, 9))

    no_dia_da_reabertura = estado(desafio, _campanha(), agora=_instante(2026, 5, 14, 15))
    dia_seguinte = estado(desafio, _campanha(), agora=_instante(2026, 5, 15, 15))

    assert no_dia_da_reabertura.dias_atraso == 0
    assert dia_seguinte.dias_atraso == 1
    assert inicio_do_prazo(desafio) == _instante(2026, 5, 14, 9)


def test_politica_sem_reducao_mantem_cem_por_cento() -> None:
    resultado = estado(
        _desafio(),
        _campanha(politica_atraso=PoliticaAtraso.SEM_REDUCAO),
        agora=_instante(2026, 5, 15, 10),
    )

    assert resultado.dias_atraso == 4
    assert resultado.percentual_disponivel == Decimal("100.00")


def test_liberacao_a_meia_noite_abre_no_dia_certo() -> None:
    """Horário limite: 00:00 local não pode abrir o desafio um dia antes."""
    desafio = _desafio(
        liberar_em=datetime.combine(
            datetime(2026, 5, 11).date(), time(0, 0), tzinfo=FUSO_LOCAL
        ).astimezone(UTC)
    )

    assert estado(desafio, _campanha(), agora=_instante(2026, 5, 10, 23, 59)).liberado is False
    assert estado(desafio, _campanha(), agora=_instante(2026, 5, 11, 0, 1)).liberado is True


def test_bloqueado_nao_revela_percentual_de_atraso() -> None:
    """Antes de abrir, o participante não vê nada sobre pontuação."""
    resultado = estado(
        _desafio(liberar_em=_instante(2026, 5, 11, 8)),
        _campanha(),
        agora=_instante(2026, 5, 9, 8),
    )

    assert resultado.dias_atraso == 0
    assert resultado.percentual_disponivel == Decimal("100.00")
    assert resultado.situacao is SituacaoDesafio.BLOQUEADO


def test_semana_inteira_de_atraso_continua_calculando() -> None:
    resultado = estado(
        _desafio(), _campanha(), agora=_instante(2026, 5, 11) + timedelta(days=6)
    )

    assert resultado.dias_atraso == 6
    assert resultado.percentual_disponivel == Decimal("14.29")
