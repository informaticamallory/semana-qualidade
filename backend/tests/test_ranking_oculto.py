"""Ranking oculto para os participantes, na hora ou programado (09/12/2026)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import Campanha, LogAuditoria
from app.services import visibilidade_ranking
from tests.test_ranking import lancar, preparar


def cenario(client, db, criar_usuario, criar_campanha, autenticar) -> Campanha:
    ana = criar_usuario(matricula="0001", nome="Ana Souza")
    bruno = criar_usuario(matricula="0002", nome="Bruno Lima")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, ana.id, "30.00")
    lancar(db, campanha.id, bruno.id, "80.00")
    return campanha


def definir(client, autenticar, campanha_id: int, **corpo):
    return client.put(
        f"/api/v1/campanhas/{campanha_id}/ranking/visibilidade",
        headers=autenticar("SGQ001"),
        json=corpo,
    )


def test_oculto_tira_classificacao_e_posicao_do_participante(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    resposta = definir(client, autenticar, campanha.id, modo="OCULTO")
    assert resposta.status_code == 200
    assert resposta.json()["oculto_agora"] is True

    url = f"/api/v1/campanhas/{campanha.id}/ranking"
    participante = autenticar("0001")
    ranking = client.get(url, headers=participante).json()
    gamificacao = client.get("/api/v1/jornada/gamificacao", headers=participante).json()
    telao = client.get(f"{url}/telao", headers=participante).json()

    assert ranking["oculto"] is True
    assert ranking["itens"] == [] and ranking["podio"] == []
    assert ranking["minha_colocacao"] is None
    assert gamificacao["ranking_oculto"] is True
    assert gamificacao["posicao"] is None and gamificacao["posicao_acima"] is None
    # Os próprios pontos continuam aparecendo.
    assert gamificacao["pontos_confirmados"] == "30.00"
    assert telao["oculto"] is True and telao["podio"] == [] and telao["demais"] == []

    # A gestão continua vendo tudo; o telão, mesmo aberto por ela, segue oculto.
    gestor = autenticar("SGQ001")
    da_gestao = client.get(url, headers=gestor).json()
    assert da_gestao["oculto"] is False
    assert len(da_gestao["itens"]) == 2
    assert client.get(f"{url}/telao", headers=gestor).json()["oculto"] is True

    assert db.query(LogAuditoria).filter_by(acao="RANKING_VISIBILIDADE_ALTERADA").count() == 1


def test_visivel_de_novo_mostra_o_ranking(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    definir(client, autenticar, campanha.id, modo="OCULTO")
    resposta = definir(client, autenticar, campanha.id, modo="VISIVEL")

    assert resposta.json() == {
        "modo": "VISIVEL",
        "ocultar_em": None,
        "mostrar_em": None,
        "oculto_agora": False,
        "volta_em": None,
    }
    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()
    assert corpo["oculto"] is False
    assert corpo["minha_colocacao"]["posicao"] == 2


def test_programado_oculta_so_dentro_do_periodo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    agora = agora_utc()
    url = f"/api/v1/campanhas/{campanha.id}/ranking"

    futuro = definir(
        client, autenticar, campanha.id, modo="PROGRAMADO",
        ocultar_em=(agora + timedelta(hours=2)).isoformat(),
    ).json()
    assert futuro["modo"] == "PROGRAMADO" and futuro["oculto_agora"] is False
    assert client.get(url, headers=autenticar("0001")).json()["oculto"] is False

    volta = agora + timedelta(hours=3)
    ja_comecou = definir(
        client, autenticar, campanha.id, modo="PROGRAMADO",
        ocultar_em=(agora - timedelta(minutes=1)).isoformat(),
        mostrar_em=volta.isoformat(),
    ).json()
    assert ja_comecou["oculto_agora"] is True
    corpo = client.get(url, headers=autenticar("0001")).json()
    assert corpo["oculto"] is True and corpo["volta_em"] is not None


def test_situacao_respeita_o_relogio() -> None:
    agora = agora_utc()
    campanha = Campanha(
        ranking_oculto=False,
        ranking_ocultar_em=agora + timedelta(hours=1),
        ranking_mostrar_em=agora + timedelta(hours=2),
    )

    assert visibilidade_ranking.situacao(campanha, agora).oculto is False
    dentro = visibilidade_ranking.situacao(campanha, agora + timedelta(minutes=90))
    assert dentro.oculto is True and dentro.volta_em == campanha.ranking_mostrar_em
    assert visibilidade_ranking.situacao(campanha, agora + timedelta(hours=2)).oculto is False
    # Sem a volta, fica oculto até a gestão mudar.
    campanha.ranking_mostrar_em = None
    assert visibilidade_ranking.situacao(campanha, agora + timedelta(days=9)).oculto is True
    # A gestão nunca tem o ranking oculto.
    assert visibilidade_ranking.oculto_para(campanha, gestao=True).oculto is False


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ({"modo": "PROGRAMADO"}, "Informe a data"),
        ({"modo": "PROGRAMADO", "ocultar_em": "+2", "mostrar_em": "+1"}, "depois da hora"),
        ({"modo": "PROGRAMADO", "ocultar_em": "-3", "mostrar_em": "-1"}, "já passou"),
    ],
)
def test_programacao_invalida_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, corpo, mensagem
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    agora = agora_utc()
    for chave in ("ocultar_em", "mostrar_em"):
        if chave in corpo:
            corpo[chave] = (agora + timedelta(hours=int(corpo[chave]))).isoformat()

    resposta = definir(client, autenticar, campanha.id, **corpo)

    assert resposta.status_code == 400
    assert mensagem in resposta.json()["detail"]


def test_participante_nao_muda_a_visibilidade(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    url = f"/api/v1/campanhas/{campanha.id}/ranking/visibilidade"

    assert client.put(url, headers=autenticar("0001"), json={"modo": "OCULTO"}).status_code == 403
    assert client.get(url, headers=autenticar("0001")).status_code == 403
    db.refresh(campanha)
    assert campanha.ranking_oculto is False


def test_hora_sem_fuso_e_horario_de_sao_paulo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = cenario(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = definir(
        client, autenticar, campanha.id, modo="PROGRAMADO", ocultar_em="2030-12-11T18:00"
    ).json()

    # 18:00 em São Paulo (UTC-3) são 21:00 em UTC.
    assert corpo["ocultar_em"].startswith("2030-12-11T21:00")
