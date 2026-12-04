"""Curiosidade do dia: o "Você sabia?" da tela inicial (decisão de 04/12/2026)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from fastapi.testclient import TestClient

from app.core.tempo import FUSO_LOCAL, hoje_local
from app.models import Campanha, Estacao, PerfilUsuario
from app.models.enums import AtitudeEstacao
from app.services import curiosidades

SEGUNDA = date(2026, 3, 16)


def _abertura(dia: date, hora: int = 8) -> datetime:
    return datetime.combine(dia, time(hora, 0), tzinfo=FUSO_LOCAL).astimezone(UTC)


def _estacao(ordem: int, atitude: AtitudeEstacao, curiosidade: str | None = None) -> Estacao:
    return Estacao(ordem=ordem, nome=f"Estação {ordem}", atitude=atitude, curiosidade=curiosidade)


# --------------------------------------------------------------------------
# Regra do dia (sem banco)
# --------------------------------------------------------------------------
def test_antes_da_primeira_abertura_sem_aquecimento_nao_ha_curiosidade() -> None:
    assert curiosidades.do_dia(Campanha(), [], todas_liberadas=False, hoje=SEGUNDA) == []
    em_branco = Campanha(curiosidade_aquecimento="  ")
    assert curiosidades.do_dia(em_branco, [], todas_liberadas=False, hoje=SEGUNDA) == []


def test_antes_da_primeira_abertura_vem_o_aquecimento_e_depois_some() -> None:
    campanha = Campanha(curiosidade_aquecimento="Segunda começa!")
    perceber = _estacao(1, AtitudeEstacao.PERCEBER)

    antes = curiosidades.do_dia(campanha, [], todas_liberadas=False, hoje=SEGUNDA)
    depois = curiosidades.do_dia(
        campanha, [(perceber, _abertura(SEGUNDA))], todas_liberadas=False, hoje=SEGUNDA
    )

    assert [(item.tipo, item.texto, item.estacao) for item in antes] == [
        ("AQUECIMENTO", "Segunda começa!", None)
    ]
    assert [(item.tipo, item.estacao) for item in depois] == [("ESTACAO", perceber)]


def test_duas_estacoes_no_mesmo_dia_mostram_as_duas_em_ordem() -> None:
    perceber = _estacao(1, AtitudeEstacao.PERCEBER)
    fazer = _estacao(2, AtitudeEstacao.FAZER)
    decidir = _estacao(3, AtitudeEstacao.DECIDIR)
    terca = SEGUNDA + timedelta(days=1)
    liberadas = [
        (decidir, _abertura(terca, 14)),
        (perceber, _abertura(SEGUNDA)),
        (fazer, _abertura(terca)),
    ]

    itens = curiosidades.do_dia(Campanha(), liberadas, todas_liberadas=False, hoje=terca)

    assert [item.estacao for item in itens] == [fazer, decidir]
    assert itens[0].texto == curiosidades.SUGESTOES[AtitudeEstacao.FAZER]


def test_enquanto_a_proxima_nao_abre_vale_a_do_ultimo_dia() -> None:
    """Terça antes das 8h: a de segunda continua, em vez de cartão vazio."""
    perceber = _estacao(1, AtitudeEstacao.PERCEBER)

    itens = curiosidades.do_dia(
        Campanha(),
        [(perceber, _abertura(SEGUNDA))],
        todas_liberadas=False,
        hoje=SEGUNDA + timedelta(days=1),
    )

    assert [item.estacao for item in itens] == [perceber]


def test_com_todas_abertas_no_dia_seguinte_vem_o_encerramento() -> None:
    perceber = _estacao(1, AtitudeEstacao.PERCEBER)
    liberadas = [(perceber, _abertura(SEGUNDA))]

    no_dia = curiosidades.do_dia(Campanha(), liberadas, todas_liberadas=True, hoje=SEGUNDA)
    depois = curiosidades.do_dia(
        Campanha(), liberadas, todas_liberadas=True, hoje=SEGUNDA + timedelta(days=1)
    )

    assert [item.estacao for item in no_dia] == [perceber]
    assert len(depois) == 1
    assert depois[0].estacao is None
    assert depois[0].tipo == "ENCERRAMENTO"
    assert depois[0].texto == curiosidades.SUGESTAO_ENCERRAMENTO


def test_texto_da_gestao_substitui_a_sugestao_e_em_branco_volta_a_sugestao() -> None:
    propria = _estacao(1, AtitudeEstacao.PERCEBER, "Texto da Qualidade.")
    em_branco = _estacao(2, AtitudeEstacao.AVALIAR, "   ")

    assert curiosidades.da_estacao(propria) == "Texto da Qualidade."
    assert curiosidades.da_estacao(em_branco) == curiosidades.SUGESTOES[AtitudeEstacao.AVALIAR]
    assert curiosidades.do_encerramento(Campanha(curiosidade_encerramento="Fim.")) == "Fim."
    assert (
        curiosidades.do_encerramento(Campanha(curiosidade_encerramento=""))
        == curiosidades.SUGESTAO_ENCERRAMENTO
    )


def test_toda_atitude_tem_sugestao() -> None:
    assert set(curiosidades.SUGESTOES) == set(AtitudeEstacao)
    assert all(texto.strip() for texto in curiosidades.SUGESTOES.values())


# --------------------------------------------------------------------------
# Pela API
# --------------------------------------------------------------------------
def test_jornada_traz_a_curiosidade_da_estacao_aberta_hoje(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=3, hora_local=0, com_questoes=True)
    gestao = autenticar("SGQ001")
    assert client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=gestao).status_code == 200

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("0123")).json()

    # Só a estação 1 abriu (hoje, meia-noite): nada das que ainda vão abrir.
    assert corpo["curiosidades_do_dia"] == [
        {
            "tipo": "ESTACAO",
            "texto": curiosidades.SUGESTOES[AtitudeEstacao.PERCEBER],
            "estacao_id": campanha.estacoes[0].id,
            "estacao_nome": "Estação 1",
            "atitude": "PERCEBER",
        }
    ]


def test_gestao_troca_a_curiosidade_e_volta_para_a_sugestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0, com_questoes=True)
    gestao = autenticar("SGQ001")
    assert client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=gestao).status_code == 200
    estacao_id = campanha.estacoes[0].id
    url = f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}"

    trocada = client.patch(url, json={"curiosidade": "Texto da Qualidade."}, headers=gestao)
    assert trocada.status_code == 200, trocada.text
    assert trocada.json()["curiosidade"] == "Texto da Qualidade."
    assert trocada.json()["curiosidade_sugerida"] == curiosidades.SUGESTOES[AtitudeEstacao.PERCEBER]

    participante = autenticar("0123")
    corpo = client.get("/api/v1/jornada/minha", headers=participante).json()
    assert corpo["curiosidades_do_dia"][0]["texto"] == "Texto da Qualidade."

    assert client.patch(url, json={"curiosidade": None}, headers=gestao).status_code == 200
    corpo = client.get("/api/v1/jornada/minha", headers=participante).json()
    assert (
        corpo["curiosidades_do_dia"][0]["texto"]
        == curiosidades.SUGESTOES[AtitudeEstacao.PERCEBER]
    )


def test_participante_nao_altera_a_curiosidade(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)

    resposta = client.patch(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{campanha.estacoes[0].id}",
        json={"curiosidade": "Invasão"},
        headers=autenticar("0123"),
    )

    assert resposta.status_code == 403


def test_detalhe_da_campanha_traz_a_curiosidade_do_encerramento(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    gestao = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}"

    antes = client.get(url, headers=gestao).json()
    assert antes["curiosidade_encerramento"] is None
    assert antes["curiosidade_encerramento_sugerida"] == curiosidades.SUGESTAO_ENCERRAMENTO

    resposta = client.patch(url, json={"curiosidade_encerramento": "Fim."}, headers=gestao)
    assert resposta.status_code == 200, resposta.text
    assert client.get(url, headers=gestao).json()["curiosidade_encerramento"] == "Fim."


def test_jornada_mostra_o_aquecimento_antes_da_primeira_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    # Começa amanhã: nenhuma estação abriu ainda.
    amanha = hoje_local() + timedelta(days=1)
    campanha = criar_campanha(gestor, estacoes=2, inicio=amanha, com_questoes=True)
    gestao = autenticar("SGQ001")
    assert client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=gestao).status_code == 200
    participante = autenticar("0123")

    # Sem texto da gestão, nada aparece.
    corpo = client.get("/api/v1/jornada/minha", headers=participante).json()
    assert corpo["curiosidades_do_dia"] == []

    resposta = client.patch(
        f"/api/v1/campanhas/{campanha.id}",
        json={"curiosidade_aquecimento": "Segunda começa a Semana da Qualidade!"},
        headers=gestao,
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["curiosidade_aquecimento"] == "Segunda começa a Semana da Qualidade!"

    corpo = client.get("/api/v1/jornada/minha", headers=participante).json()
    assert corpo["curiosidades_do_dia"] == [
        {
            "tipo": "AQUECIMENTO",
            "texto": "Segunda começa a Semana da Qualidade!",
            "estacao_id": None,
            "estacao_nome": None,
            "atitude": None,
        }
    ]
