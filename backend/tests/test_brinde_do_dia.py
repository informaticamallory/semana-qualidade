"""Brinde do dia: quem iniciou todas as estações daquele dia (dossiê SDQ26)."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import FUSO_LOCAL, hoje_local
from app.models import AtitudeEstacao, DesafioDiario, PerfilUsuario
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar


def preparar(client, db, criar_usuario, criar_campanha, autenticar):
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    for matricula, nome in (("000001", "Ana Souza"), ("000002", "Bruno Lima"), ("000003", "Carla")):
        criar_usuario(matricula=matricula, nome=nome)
    campanha = criar_campanha(
        gestor, estacoes=3, hora_local=0, inicio=hoje_local() - timedelta(days=2)
    )
    for ordem in (1, 2, 3):
        adicionar_questao(db, campanha.id, estacao_de(db, campanha.id, ordem).id)
    # Estações 2 e 3 no mesmo dia, como terça e quarta no Diário de Bordo.
    ontem = hoje_local() - timedelta(days=1)
    db.query(DesafioDiario).filter_by(estacao_id=estacao_de(db, campanha.id, 3).id).update(
        {
            "liberar_em": datetime.combine(ontem, time(0, 0), tzinfo=FUSO_LOCAL).astimezone(UTC),
            "dia": 2,
        }
    )
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, ontem


def comecar(client, db, campanha_id, ordem, matricula, autenticar):
    resposta = client.post(
        f"/api/v1/jornada/estacoes/{estacao_de(db, campanha_id, ordem).id}/comecar",
        headers=autenticar(matricula),
    )
    assert resposta.status_code == 200, resposta.text


def test_concorre_quem_iniciou_todas_as_estacoes_do_dia(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, ontem = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    comecar(client, db, campanha.id, 2, "000001", autenticar)
    comecar(client, db, campanha.id, 3, "000001", autenticar)
    comecar(client, db, campanha.id, 2, "000002", autenticar)  # faltou a estação 3

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/premiacao/brinde-do-dia",
        headers=autenticar("SGQ001"),
        params={"dia": ontem.isoformat()},
    ).json()

    assert corpo["estacoes"] == ["Estação 2", "Estação 3"]
    assert corpo["total"] == 1
    [pessoa] = corpo["participantes"]
    assert pessoa["nome_completo"] == "Ana Souza"
    assert pessoa["matricula"] == "000001"


def test_melhoria_do_dia_exige_o_jogo_e_a_ideia(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    for matricula, nome in (("000001", "Ana Souza"), ("000002", "Bruno Lima"), ("000003", "Carla")):
        criar_usuario(matricula=matricula, nome=nome)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0, inicio=hoje_local())
    melhorar = estacao_de(db, campanha.id, 1)
    melhorar.atitude = AtitudeEstacao.MELHORAR
    questao = adicionar_questao(db, campanha.id, melhorar.id)
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    ideia = {
        "onde": "Expedição",
        "problema": "Etiquetas parecidas causam troca de material.",
        "descricao": "Usar cores diferentes nas etiquetas de cada material.",
        "beneficios": [],
    }

    # Melhoria sem jogo: a parte 1 conta com a resposta, não com o "Começar".
    comecar(client, db, campanha.id, 1, "000001", autenticar)
    respondida = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000001"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    assert respondida.status_code in (200, 201), respondida.text
    enviada = client.post("/api/v1/jornada/sugestoes", headers=autenticar("000001"), json=ideia)
    assert enviada.status_code == 201, enviada.text
    comecar(client, db, campanha.id, 1, "000002", autenticar)  # nem respondeu
    # Só a ideia: ela abre a partida, mas a parte 1 não foi começada.
    enviada = client.post("/api/v1/jornada/sugestoes", headers=autenticar("000003"), json=ideia)
    assert enviada.status_code == 201, enviada.text

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/premiacao/brinde-do-dia",
        headers=autenticar("SGQ001"),
        params={"dia": hoje_local().isoformat()},
    ).json()

    assert [pessoa["matricula"] for pessoa in corpo["participantes"]] == ["000001"]


def test_dia_sem_estacao_nao_tem_brinde(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/premiacao/brinde-do-dia",
        headers=autenticar("SGQ001"),
        params={"dia": (hoje_local() + timedelta(days=5)).isoformat()},
    ).json()

    assert corpo == {
        "dia": (hoje_local() + timedelta(days=5)).isoformat(),
        "estacoes": [],
        "total": 0,
        "participantes": [],
    }


def test_planilha_do_brinde_e_so_da_gestao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, ontem = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    url = f"/api/v1/campanhas/{campanha.id}/premiacao/brinde-do-dia.xlsx"

    planilha = client.get(url, headers=autenticar("SGQ001"), params={"dia": ontem.isoformat()})
    participante = client.get(url, headers=autenticar("000001"))

    assert planilha.status_code == 200
    assert planilha.content.startswith(b"PK")  # xlsx é um zip
    assert participante.status_code == 403
