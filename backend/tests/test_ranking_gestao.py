"""Ranking visto pela gestão: por setor e turno, e o ranking de áreas."""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import (
    Area,
    Campanha,
    Estacao,
    LogAuditoria,
    Partida,
    PerfilUsuario,
    Setor,
)
from tests.test_ranking import concluir_passaporte, lancar, preparar


def iniciar(db: Session, campanha: Campanha, usuario_id: int) -> None:
    """Começar uma partida é o que conta como "iniciou" (dossiê SDQ26)."""
    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    agora = agora_utc()
    db.add(
        Partida(
            campanha_id=campanha.id,
            usuario_id=usuario_id,
            estacao_id=estacao.id,
            iniciada_em=agora,
            atualizada_em=agora,
            estado={},
            eventos=[],
        )
    )
    db.commit()


def setor(db: Session, nome: str) -> Setor:
    existente = db.query(Setor).filter_by(nome=nome).one_or_none()
    if existente is None:
        existente = Setor(nome=nome, ativo=True)
        db.add(existente)
        db.commit()
    return existente


def test_gestao_ve_qualquer_setor_e_sempre_com_o_nome(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    producao, qualidade = setor(db, "Produção"), setor(db, "Qualidade")
    um = criar_usuario(matricula="000001", nome="Da Produção", setor_id=producao.id)
    dois = criar_usuario(matricula="000002", nome="Da Qualidade", setor_id=qualidade.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, um.id, "10.00")
    lancar(db, campanha.id, dois.id, "90.00")
    # Desligado para os participantes; não vale para a gestão.
    db.query(Campanha).filter_by(id=campanha.id).update(
        {"ranking_por_setor": False, "exibe_setor_no_ranking": False}
    )
    db.commit()
    gestor = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}/ranking"

    sem_escolha = client.get(url, headers=gestor, params={"escopo": "setor"})
    corpo = client.get(
        url, headers=gestor, params={"escopo": "setor", "setor_id": qualidade.id}
    ).json()
    geral = client.get(url, headers=gestor).json()

    assert sem_escolha.status_code == 409
    assert [item["participante"]["nome_completo"] for item in corpo["itens"]] == ["Da Qualidade"]
    assert corpo["itens"][0]["posicao"] == 1
    assert {item["participante"]["setor"] for item in geral["itens"]} == {"Produção", "Qualidade"}
    # Para o participante, a preferência da campanha continua valendo.
    do_participante = client.get(url, headers=autenticar("000001")).json()
    assert do_participante["itens"][0]["participante"]["setor"] is None


def area(db: Session, nome: str, *setores: Setor) -> Area:
    nova = Area(nome=nome)
    db.add(nova)
    db.flush()
    for item in setores:
        item.area_id = nova.id
    db.commit()
    return nova


def test_comparacao_agrupa_setores_em_areas_pela_participacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session, na_base_rh
) -> None:
    # Produção: 4 na base do RH e mais 1 cadastrado fora dela = 5 colaboradores.
    for matricula, nome in (
        ("000001", "Ana"),
        ("000002", "Bruno"),
        ("000003", "Caio"),
        ("000004", "Duda"),
    ):
        na_base_rh(matricula, nome, setor="Produção", turno="")
    na_base_rh("000005", "Eva", setor="Qualidade", turno="")
    na_base_rh("000007", "Gil", setor="Compras", turno="")
    producao = setor(db, "Produção")
    qualidade = setor(db, "Qualidade")
    compras = setor(db, "Compras")
    area(db, "Fábrica", producao, qualidade)  # Compras fica sem área

    ana = criar_usuario(matricula="000001", nome="Ana", setor_id=producao.id)
    criar_usuario(matricula="000002", nome="Bruno", setor_id=producao.id)
    fabio = criar_usuario(matricula="000006", nome="Fábio", setor_id=producao.id)
    eva = criar_usuario(matricula="000005", nome="Eva", setor_id=qualidade.id)
    gil = criar_usuario(matricula="000007", nome="Gil", setor_id=compras.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    for pessoa in (ana, fabio, eva, gil):
        iniciar(db, campanha, pessoa.id)
    concluir_passaporte(db, campanha.id, ana.id, agora_utc())
    lancar(db, campanha.id, ana.id, "100.00")
    lancar(db, campanha.id, fabio.id, "50.00")
    lancar(db, campanha.id, eva.id, "30.00")
    db.commit()

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking-areas", headers=autenticar("SGQ001")
    )

    assert resposta.status_code == 200, resposta.text
    fabrica, sem_area = resposta.json()
    assert fabrica["nome"] == "Fábrica"
    assert fabrica["posicao"] == 1
    assert fabrica["colaboradores"] == 6
    assert fabrica["iniciaram"] == 3
    assert fabrica["percentual_participacao"] == 50
    assert Decimal(fabrica["pontos"]) == Decimal("180")
    # Dentro da área, os setores também são comparados.
    qualidade_setor, producao_setor = fabrica["setores"]
    assert (qualidade_setor["nome"], qualidade_setor["posicao"]) == ("Qualidade", 1)
    assert qualidade_setor["id"] == qualidade.id
    assert producao_setor["nome"] == "Produção"
    assert producao_setor["posicao"] == 2
    assert producao_setor["colaboradores"] == 5
    assert producao_setor["cadastrados"] == 3
    assert producao_setor["concluiram"] == 1
    assert producao_setor["percentual_participacao"] == 40
    assert producao_setor["percentual_conclusao"] == 20
    assert Decimal(producao_setor["media_pontos"]) == Decimal("30")
    # Setor sem área: no fim, fora da comparação, mesmo com 100% de participação.
    assert sem_area["nome"] == "Sem área"
    assert sem_area["posicao"] is None
    assert [item["nome"] for item in sem_area["setores"]] == ["Compras"]


def test_areas_empatadas_dividem_a_posicao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    producao, qualidade = setor(db, "Produção"), setor(db, "Qualidade")
    area(db, "Fábrica", producao)
    area(db, "Administrativo", qualidade)
    criar_usuario(matricula="000001", nome="Ana", setor_id=producao.id)
    criar_usuario(matricula="000002", nome="Bia", setor_id=qualidade.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    areas = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking-areas", headers=autenticar("SGQ001")
    ).json()

    assert [(item["nome"], item["posicao"]) for item in areas] == [
        ("Administrativo", 1),
        ("Fábrica", 1),
    ]


def test_ranking_de_pessoas_por_area(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    producao = setor(db, "Produção")
    qualidade = setor(db, "Qualidade")
    compras = setor(db, "Compras")
    fabrica = area(db, "Fábrica", producao, qualidade)
    um = criar_usuario(matricula="000001", nome="Da Produção", setor_id=producao.id)
    dois = criar_usuario(matricula="000002", nome="Da Qualidade", setor_id=qualidade.id)
    criar_usuario(matricula="000003", nome="Das Compras", setor_id=compras.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, um.id, "10.00")
    lancar(db, campanha.id, dois.id, "90.00")
    db.commit()
    url = f"/api/v1/campanhas/{campanha.id}/ranking"

    # Participante: a área é a do setor dele, sem escolher outra.
    minha = client.get(url, headers=autenticar("000001"), params={"escopo": "area"}).json()
    assert [item["participante"]["nome_completo"] for item in minha["itens"]] == [
        "Da Qualidade",
        "Da Produção",
    ]
    outra = client.get(
        url, headers=autenticar("000001"), params={"escopo": "area", "area_id": 999}
    ).json()
    assert outra["total_participantes"] == 2
    sem_area = client.get(url, headers=autenticar("000003"), params={"escopo": "area"})
    assert sem_area.status_code == 409
    assert "área" in sem_area.json()["detail"]

    # Gestão: escolhe a área.
    gestor = autenticar("SGQ001")
    assert client.get(url, headers=gestor, params={"escopo": "area"}).status_code == 409
    da_gestao = client.get(
        url, headers=gestor, params={"escopo": "area", "area_id": fabrica.id}
    ).json()
    assert da_gestao["total_participantes"] == 2


def test_superadmin_monta_as_areas_e_gestor_so_consulta(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    producao = setor(db, "Produção")
    admin, gestor = autenticar("ADM001"), autenticar("SGQ001")

    negada = client.post("/api/v1/areas", headers=gestor, json={"nome": "Fábrica"})
    assert negada.status_code == 403
    criada = client.post("/api/v1/areas", headers=admin, json={"nome": " Fábrica "})
    assert criada.status_code == 201, criada.text
    area_id = criada.json()["id"]
    repetida = client.post("/api/v1/areas", headers=admin, json={"nome": "FÁBRICA"})
    assert repetida.status_code == 409

    ligar = client.put(
        f"/api/v1/setores/{producao.id}/area", headers=admin, json={"area_id": area_id}
    )
    assert ligar.status_code == 200
    assert ligar.json()["area_id"] == area_id
    pelo_gestor = client.put(
        f"/api/v1/setores/{producao.id}/area", headers=gestor, json={"area_id": None}
    )
    assert pelo_gestor.status_code == 403

    lista = client.get("/api/v1/areas", headers=gestor).json()
    assert lista == [
        {
            "id": area_id,
            "nome": "Fábrica",
            "setores": [{"id": producao.id, "nome": "Produção", "area_id": area_id}],
        }
    ]

    renomeada = client.patch(
        f"/api/v1/areas/{area_id}", headers=admin, json={"nome": "Produção fabril"}
    )
    assert renomeada.json()["nome"] == "Produção fabril"

    excluida = client.delete(f"/api/v1/areas/{area_id}", headers=admin)
    assert excluida.status_code == 200
    db.expire_all()
    assert db.get(Setor, producao.id).area_id is None
    acoes = {registro.acao for registro in db.query(LogAuditoria)}
    assert {"AREA_CRIADA", "SETOR_AREA_DEFINIDA", "AREA_ATUALIZADA", "AREA_EXCLUIDA"} <= acoes


def test_ranking_de_areas_e_so_da_gestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="000001", nome="Ana")
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    url = f"/api/v1/campanhas/{campanha.id}/ranking-areas"

    assert client.get(url, headers=autenticar("000001")).status_code == 403
    assert client.get(url, headers=autenticar("ADM001")).status_code == 200
