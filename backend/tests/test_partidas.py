"""Partida única por estação e apresentação das perguntas (dossiê SDQ26)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import hoje_local
from app.models import Alternativa, Campanha, Partida, PerfilUsuario, Questao, Usuario
from app.services import ranking
from app.services import relatorios as servico_relatorios
from tests.test_ranking import lancar
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar


def preparar(client, criar_usuario, criar_campanha, autenticar, db, *, estacoes=1):
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(
        gestor, estacoes=estacoes, hora_local=0, inicio=hoje_local() - timedelta(days=estacoes)
    )
    questoes = [
        adicionar_questao(db, campanha.id, estacao_de(db, campanha.id, ordem).id)
        for ordem in range(1, estacoes + 1)
    ]
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, questoes


def comecar(client: TestClient, estacao_id: int, cabecalho: dict):
    return client.post(f"/api/v1/jornada/estacoes/{estacao_id}/comecar", headers=cabecalho)


# --------------------------------------------------------------------------
# Começar
# --------------------------------------------------------------------------
def test_comecar_abre_uma_unica_partida(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db)
    estacao = estacao_de(db, campanha.id)
    cabecalho = autenticar("000123")

    antes = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()
    assert antes["partida"] is None

    primeira = comecar(client, estacao.id, cabecalho)
    segunda = comecar(client, estacao.id, cabecalho)

    assert primeira.status_code == 200, primeira.text
    assert segunda.json()["iniciada_em"] == primeira.json()["iniciada_em"]
    assert db.query(Partida).count() == 1
    depois = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()
    assert depois["partida"]["iniciada_em"] == primeira.json()["iniciada_em"]
    assert depois["partida"]["encerrada_em"] is None


def test_nao_comeca_estacao_ainda_fechada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    for ordem in (1, 2):
        adicionar_questao(db, campanha.id, estacao_de(db, campanha.id, ordem).id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    amanha = estacao_de(db, campanha.id, 2)

    resposta = comecar(client, amanha.id, autenticar("000123"))

    assert resposta.status_code in (403, 409)
    assert db.query(Partida).count() == 0


def test_gestao_nao_comeca_partida(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db)

    resposta = comecar(client, estacao_de(db, campanha.id).id, autenticar("SGQ001"))

    assert resposta.status_code == 403


def test_responder_sem_comecar_abre_e_encerra_a_partida(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, [questao] = preparar(client, criar_usuario, criar_campanha, autenticar, db)

    envio = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert envio.status_code == 201, envio.text
    partida = db.query(Partida).one()
    assert partida.encerrada_em is not None
    assert partida.motivo_fim == "concluida"


# --------------------------------------------------------------------------
# "Concluída = partida iniciada" (dossiê, seção 4)
# --------------------------------------------------------------------------
def test_partida_comecada_conta_no_desempate(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    # Criado antes da publicação, para entrar inscrito na campanha.
    bruno = criar_usuario(matricula="000124", nome="Bruno Lima")
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db, estacoes=2)
    ana = db.query(Usuario).filter_by(matricula="000123").one()

    # Ana começou a estação 2 e fechou a página: a estação já conta para ela.
    comecar(client, estacao_de(db, campanha.id, 2).id, autenticar("000123"))
    lancar(db, campanha.id, ana.id, "40.00")
    lancar(db, campanha.id, bruno.id, "40.00")

    linhas = ranking.calcular(db, db.get(Campanha, campanha.id))

    assert [linha.usuario.id for linha in linhas[:2]] == [ana.id, bruno.id]
    assert [linha.posicao for linha in linhas[:2]] == [1, 2]


def test_quem_so_comecou_conta_como_iniciou(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db)
    comecar(client, estacao_de(db, campanha.id).id, autenticar("000123"))

    [linha] = servico_relatorios.participacao(db, db.get(Campanha, campanha.id))

    assert linha.situacao != "NAO_INICIADA"
    assert linha.iniciado_em is not None


# --------------------------------------------------------------------------
# Apresentação: embaralhar por pessoa e estilo "Fato ou Achismo"
# --------------------------------------------------------------------------
def _questao_com_alternativas(db: Session, campanha_id: int, estacao_id: int, **config):
    questao = adicionar_questao(db, campanha_id, estacao_id, config=config)
    for indice in range(3, 6):
        db.add(Alternativa(questao_id=questao.id, ordem=indice, texto=f"Opção {indice}"))
    db.commit()
    return questao


def test_alternativas_embaralhadas_por_pessoa_e_estaveis(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = _questao_com_alternativas(
        db, campanha.id, estacao.id, embaralhar_alternativas=True
    )
    matriculas = [f"00090{numero}" for numero in range(6)]
    for matricula in matriculas:
        criar_usuario(matricula=matricula)
    publicar(client, campanha.id, autenticar("SGQ001"))
    db.refresh(questao)
    cadastrada = [item.id for item in sorted(questao.alternativas, key=lambda a: a.ordem)]

    ordens = []
    for matricula in matriculas:
        cabecalho = autenticar(matricula)
        vistas = []
        for _ in range(2):
            corpo = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()
            vistas.append([item["id"] for item in corpo["itens"][0]["questao"]["alternativas"]])
        assert vistas[0] == vistas[1]  # recarregar não reembaralha
        assert sorted(vistas[0]) == sorted(cadastrada)
        ordens.append(tuple(vistas[0]))

    assert len(set(ordens)) > 1


def test_estilo_fato_ou_achismo_chega_a_tela(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    adicionar_questao(db, campanha.id, estacao.id, config={"estilo": "fato_ou_achismo"})
    adicionar_questao(db, campanha.id, estacao.id, config={"estilo": "<script>"})
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get(
        f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("000123")
    ).json()

    estilos = sorted(str(item["questao"]["estilo"]) for item in corpo["itens"])
    assert estilos == ["None", "fato_ou_achismo"]


def test_grupo_embaralha_so_dentro_do_grupo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Fase 1 do Fato ou Achismo embaralha por pessoa; a fase 2 fica no fim."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    fase1 = [
        adicionar_questao(
            db, campanha.id, estacao.id, titulo=f"Frase {i}", config={"grupo_embaralhar": "fase1"}
        )
        for i in range(6)
    ]
    caso = adicionar_questao(db, campanha.id, estacao.id, titulo="Caso final")
    for ordem, questao in enumerate([*fase1, caso], start=1):
        db.query(Questao).filter_by(id=questao.id).update({"ordem": ordem})
    db.commit()
    matriculas = [f"00080{numero}" for numero in range(5)]
    for matricula in matriculas:
        criar_usuario(matricula=matricula)
    publicar(client, campanha.id, autenticar("SGQ001"))

    ordens = []
    for matricula in matriculas:
        corpo = client.get(
            f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar(matricula)
        ).json()
        titulos = [item["questao"]["titulo"] for item in corpo["itens"]]
        assert titulos[-1] == "Caso final"
        assert sorted(titulos[:-1]) == sorted(f"Frase {i}" for i in range(6))
        ordens.append(tuple(titulos))

    assert len(set(ordens)) > 1
