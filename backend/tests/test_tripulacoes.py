"""Ranking das tripulações da #SDQ26: só a gestão vê.

As tripulações seguem a arte da campanha: setores agrupados, e Injeção /
Moinho / Abastecimento e Montagem divididos por turno. A classificação é a
média de pontos por integrante, contando quem não jogou como zero.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import PerfilUsuario
from app.services.tripulacoes import TRIPULACOES, tripulacao_de
from tests.test_ranking import lancar, preparar
from tests.test_ranking_gestao import iniciar


@pytest.mark.parametrize(
    ("setor", "turno", "esperado"),
    [
        ("INJEÇÃO", "1º Turno", "TRIP01"),
        ("MOINHO", "2º Turno", "TRIP02"),
        ("MATERIA-PRIMA / ABASTECIMENTO", "3º Turno", "TRIP03"),
        ("MONTAGEM", "1º Turno", "TRIP04"),
        ("TEMPORÁRIOS MONTAGEM", "2º Turno", "TRIP05"),
        # A arte não tem Montagem do 3º turno nem Injeção em horário comercial.
        ("MONTAGEM", "3º Turno", None),
        ("INJEÇÃO", "Comercial", None),
        ("INJEÇÃO", None, None),
        # Nos demais setores o turno não importa.
        ("Manutenção", "Comercial", "TRIP08"),
        ("ECOMMERCE", "3º Turno", "TRIP11"),
        ("ADM. DE VENDAS", "1º Turno", "TRIP13"),
        ("Comercial", "Comercial", "TRIP13"),
        ("TRADE MARKETING/REGIÃO NORTE E NORDESTE", None, "TRIP15"),
        ("Segurança do Trabalho", "2º Turno", "TRIP16"),
        ("CONTROLADORIA/AUDITORIA", "1º Turno", "TRIP19"),
        # Fora da arte.
        ("Qualidade", "1º Turno", None),
        ("AFASTADOS/AFASTADOS", "1º Turno", None),
        (None, None, None),
    ],
)
def test_setor_e_turno_definem_a_tripulacao(setor, turno, esperado) -> None:
    assert tripulacao_de(setor, turno) == esperado


def test_classifica_pela_media_por_integrante(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    # Ferramentaria: 4 integrantes, 120 pontos → média 30.
    for matricula, nome in (("000001", "Ana"), ("000002", "Bia"), ("000003", "Caio")):
        na_base_rh(matricula, nome, setor="FERRAMENTARIA", turno="Comercial")
    na_base_rh("000004", "Duda", setor="FERRAMENTARIA", turno="1º Turno")
    # Manutenção: 1 integrante, 50 pontos → média 50, mesmo somando menos.
    na_base_rh("000005", "Eva", setor="Manutenção", turno="2º Turno")
    # Injeção do 1º turno e quem não se encaixa (Injeção comercial, Qualidade).
    na_base_rh("000006", "Fábio", setor="INJEÇÃO", turno="1º Turno")
    na_base_rh("000007", "Gil", setor="INJEÇÃO", turno="Comercial")
    na_base_rh("000008", "Hugo", setor="Qualidade", turno="1º Turno")

    from app.models import BaseColaborador

    def conta(matricula: str, nome: str):
        pessoa = db.query(BaseColaborador).filter_by(matricula=matricula).one()
        return criar_usuario(
            matricula=matricula, nome=nome, setor_id=pessoa.setor_id, turno_id=pessoa.turno_id
        )

    ana, bia, eva = conta("000001", "Ana"), conta("000002", "Bia"), conta("000005", "Eva")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    # A gestora também está na base do RH, mas não conta como integrante.
    na_base_rh("SGQ001", "Gestora", setor="FERRAMENTARIA", turno="Comercial")
    for pessoa in (ana, bia, eva):
        iniciar(db, campanha, pessoa.id)
    lancar(db, campanha.id, ana.id, "100.00")
    lancar(db, campanha.id, bia.id, "20.00")
    lancar(db, campanha.id, eva.id, "50.00")

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking-tripulacoes", headers=autenticar("SGQ001")
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    por_codigo = {item["codigo"]: item for item in corpo}
    assert set(por_codigo) == {codigo for codigo, _ in TRIPULACOES} | {None}

    manutencao, ferramentaria, injecao = corpo[0], corpo[1], corpo[2]
    assert (manutencao["codigo"], manutencao["posicao"]) == ("TRIP08", 1)
    assert Decimal(manutencao["media_pontos"]) == Decimal("50")
    assert (ferramentaria["codigo"], ferramentaria["posicao"]) == ("TRIP06", 2)
    assert ferramentaria["colaboradores"] == 4  # sem a gestora
    assert ferramentaria["cadastrados"] == 2
    assert ferramentaria["iniciaram"] == 2
    assert Decimal(ferramentaria["pontos"]) == Decimal("120")
    assert Decimal(ferramentaria["media_pontos"]) == Decimal("30")
    assert (injecao["codigo"], injecao["posicao"]) == ("TRIP01", 3)
    assert injecao["colaboradores"] == 1

    # Tripulação sem ninguém fica sem posição, na ordem dos códigos.
    assert por_codigo["TRIP02"]["posicao"] is None
    assert por_codigo["TRIP02"]["colaboradores"] == 0

    # Quem não se encaixa aparece no fim, com o motivo visível no setor.
    sem = corpo[-1]
    assert (sem["nome"], sem["codigo"], sem["posicao"]) == ("Sem tripulação", None, None)
    assert sorted(setor["nome"] for setor in sem["setores"]) == [
        "INJEÇÃO · Comercial",
        "Qualidade",
    ]
    assert all(setor["posicao"] is None for setor in sem["setores"])


def test_tripulacoes_empatadas_dividem_a_posicao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    na_base_rh("000001", "Ana", setor="FERRAMENTARIA", turno="")
    na_base_rh("000002", "Bia", setor="Manutenção", turno="")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking-tripulacoes", headers=autenticar("SGQ001")
    ).json()

    assert [(item["codigo"], item["posicao"]) for item in corpo[:2]] == [
        ("TRIP06", 1),
        ("TRIP08", 1),
    ]


def test_ranking_de_tripulacoes_e_so_da_gestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="000001", nome="Ana")
    criar_usuario(matricula="ADM001", nome="Admin", perfil=PerfilUsuario.ADMIN)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    url = f"/api/v1/campanhas/{campanha.id}/ranking-tripulacoes"

    assert client.get(url, headers=autenticar("000001")).status_code == 403
    assert client.get(url).status_code == 401
    assert client.get(url, headers=autenticar("ADM001")).status_code == 200


# --------------------------------------------------------------------------
# Ajustes da gestão: nomes e setores
# --------------------------------------------------------------------------
def _setor(client: TestClient, autenticar, nome: str) -> dict:
    corpo = client.get(
        "/api/v1/tripulacoes/configuracao", headers=autenticar("SGQ001")
    ).json()
    return next(item for item in corpo["setores"] if item["nome"] == nome)


def _por_codigo(client: TestClient, autenticar, campanha_id: int) -> dict:
    corpo = client.get(
        f"/api/v1/campanhas/{campanha_id}/ranking-tripulacoes", headers=autenticar("SGQ001")
    ).json()
    return {item["codigo"]: item for item in corpo}


def test_gestao_move_setor_e_renomeia_tripulacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    na_base_rh("000001", "Ana", setor="T.I", turno="Comercial")
    na_base_rh("000002", "Bia", setor="INFORMÁTICA", turno="Comercial")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    ti = _setor(client, autenticar, "T.I")
    assert (ti["padrao"], ti["escolha"], ti["efetiva"], ti["integrantes"]) == (
        None,
        None,
        None,
        1,
    )
    assert _por_codigo(client, autenticar, campanha.id)["TRIP14"]["colaboradores"] == 1

    movido = client.put(
        f"/api/v1/tripulacoes/setores/{ti['id']}",
        headers=autenticar("SGQ001"),
        json={"tripulacao": "TRIP14"},
    )
    assert movido.status_code == 200, movido.text
    renomeado = client.patch(
        "/api/v1/tripulacoes/TRIP14",
        headers=autenticar("SGQ001"),
        json={"nome": "  Engenharia /   TI "},
    )
    assert renomeado.status_code == 200, renomeado.text
    trip14 = next(t for t in renomeado.json()["tripulacoes"] if t["codigo"] == "TRIP14")
    assert trip14["nome"] == "Engenharia / TI"
    assert trip14["nome_da_arte"] == "Engenharia / Informática"
    assert sorted(trip14["setores"]) == ["INFORMÁTICA", "T.I"]

    ranking = _por_codigo(client, autenticar, campanha.id)
    assert ranking["TRIP14"]["nome"] == "Engenharia / TI"
    assert ranking["TRIP14"]["colaboradores"] == 2
    assert None not in ranking  # ninguém mais sem tripulação

    from app.models import LogAuditoria

    acoes = {log.acao for log in db.query(LogAuditoria).all()}
    assert {"TRIPULACAO_SETOR_DEFINIDO", "TRIPULACAO_RENOMEADA"} <= acoes


def test_setor_sai_da_tripulacao_e_volta_para_a_arte(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    na_base_rh("000001", "Ana", setor="Manutenção", turno="Comercial")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    setor = _setor(client, autenticar, "Manutenção")
    url = f"/api/v1/tripulacoes/setores/{setor['id']}"

    client.put(url, headers=autenticar("SGQ001"), json={"tripulacao": "FORA"})
    assert _setor(client, autenticar, "Manutenção")["efetiva"] is None
    sem = _por_codigo(client, autenticar, campanha.id)[None]
    assert [item["nome"] for item in sem["setores"]] == ["Manutenção"]

    # Escolher o que a arte já diz grava vazio: o setor volta a seguir a arte.
    client.put(url, headers=autenticar("SGQ001"), json={"tripulacao": "TRIP08"})
    de_volta = _setor(client, autenticar, "Manutenção")
    assert (de_volta["escolha"], de_volta["efetiva"]) == (None, "TRIP08")

    client.put(url, headers=autenticar("SGQ001"), json={"tripulacao": "TRIP06"})
    client.put(url, headers=autenticar("SGQ001"), json={"tripulacao": "padrao"})
    assert _setor(client, autenticar, "Manutenção")["escolha"] is None


def test_setor_dividido_por_turno_nao_tem_escolha(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    na_base_rh("000001", "Ana", setor="INJEÇÃO", turno="1º Turno")
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    injecao = _setor(client, autenticar, "INJEÇÃO")
    assert injecao["por_turno"] is True

    resposta = client.put(
        f"/api/v1/tripulacoes/setores/{injecao['id']}",
        headers=autenticar("SGQ001"),
        json={"tripulacao": "TRIP06"},
    )

    assert resposta.status_code == 409
    assert "turno" in resposta.json()["detail"]


def test_nome_da_tripulacao_e_validado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    gestor = autenticar("SGQ001")

    assert (
        client.patch("/api/v1/tripulacoes/TRIP99", headers=gestor, json={"nome": "Nova"})
    ).status_code == 404
    assert (
        client.patch("/api/v1/tripulacoes/TRIP01", headers=gestor, json={"nome": "Manutenção"})
    ).status_code == 409
    assert (
        client.put("/api/v1/tripulacoes/setores/999", headers=gestor, json={"tripulacao": "TRIP01"})
    ).status_code == 404

    # Voltar ao nome da arte apaga o ajuste.
    client.patch("/api/v1/tripulacoes/TRIP06", headers=gestor, json={"nome": "Ferramentaria 2"})
    client.patch("/api/v1/tripulacoes/TRIP06", headers=gestor, json={"nome": "Ferramentaria"})
    from app.models import NomeTripulacao

    assert db.query(NomeTripulacao).count() == 0


def test_ajuste_das_tripulacoes_e_so_da_gestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    na_base_rh("000001", "Ana", setor="Manutenção", turno="Comercial")
    criar_usuario(matricula="000001", nome="Ana")
    criar_usuario(matricula="ADM001", nome="Admin", perfil=PerfilUsuario.ADMIN)
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    setor = _setor(client, autenticar, "Manutenção")
    colaborador = autenticar("000001")

    assert client.get("/api/v1/tripulacoes/configuracao", headers=colaborador).status_code == 403
    assert (
        client.patch("/api/v1/tripulacoes/TRIP01", headers=colaborador, json={"nome": "X Y"})
    ).status_code == 403
    assert (
        client.put(
            f"/api/v1/tripulacoes/setores/{setor['id']}",
            headers=colaborador,
            json={"tripulacao": "FORA"},
        )
    ).status_code == 403
    assert client.get("/api/v1/tripulacoes/configuracao").status_code == 401
    assert (
        client.patch(
            "/api/v1/tripulacoes/TRIP01", headers=autenticar("ADM001"), json={"nome": "Turma 1"}
        )
    ).status_code == 200
