"""Visão da jornada pelo colaborador (seções 8.3 e 17)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import Estacao, PerfilUsuario, ProgressoEstacao


def _publicar(client: TestClient, campanha_id: int, cabecalho: dict[str, str]) -> None:
    resposta = client.post(f"/api/v1/campanhas/{campanha_id}/publicar", headers=cabecalho)
    assert resposta.status_code == 200, resposta.text


def test_sem_campanha_publicada_a_jornada_informa_o_motivo(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="000123")

    resposta = client.get("/api/v1/jornada/minha", headers=autenticar("000123"))

    assert resposta.status_code == 404
    assert "não está inscrito" in resposta.json()["detail"]


def test_jornada_lista_as_estacoes_com_situacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=3, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["campanha"]["nome"] == campanha.nome
    assert corpo["total_estacoes"] == 3
    assert corpo["estacoes_concluidas"] == 0
    assert corpo["percentual_progresso"] == 0
    assert corpo["jornada_concluida"] is False

    # A estação 1 abre hoje à meia-noite; as outras, nos dias seguintes.
    assert corpo["estacoes"][0]["status"] == "DISPONIVEL"
    assert corpo["estacoes"][1]["status"] == "BLOQUEADA"
    assert corpo["estacoes"][2]["status"] == "BLOQUEADA"


def test_estacao_bloqueada_nao_revela_conteudo(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Seção 8.3: desafio futuro não entrega mensagem nem pontuação."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()
    bloqueada = corpo["estacoes"][1]

    assert bloqueada["status"] == "BLOQUEADA"
    assert bloqueada["mensagem_educativa"] is None
    assert bloqueada["pontuacao_maxima"] is None
    assert bloqueada["percentual_disponivel"] is None
    assert bloqueada["aceita_resposta"] is False
    # A data de abertura é informada: o participante precisa saber quando volta.
    assert bloqueada["liberado_em"] is not None


def test_estacao_liberada_revela_conteudo_e_pontuacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()
    disponivel = corpo["estacoes"][0]

    assert disponivel["status"] == "DISPONIVEL"
    assert disponivel["mensagem_educativa"] is not None
    assert disponivel["pontuacao_maxima"] == "100.00"
    assert disponivel["percentual_disponivel"] == "100.00"
    assert disponivel["aceita_resposta"] is True


def test_proxima_liberacao_aponta_a_estacao_seguinte(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=3, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["proxima_liberacao"] is not None
    assert corpo["proxima_liberacao"] == corpo["estacoes"][1]["liberado_em"]


def test_progresso_reflete_estacoes_concluidas(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    primeira = (
        db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    )
    db.add(
        ProgressoEstacao(
            campanha_id=campanha.id,
            usuario_id=participante.id,
            estacao_id=primeira.id,
            iniciado_em=agora_utc(),
            concluido_em=agora_utc(),
            questoes_respondidas=1,
            questoes_obrigatorias=1,
        )
    )
    db.commit()

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["estacoes_concluidas"] == 1
    assert corpo["percentual_progresso"] == 50
    assert corpo["estacoes"][0]["status"] == "CONCLUIDA"


def test_estacao_concluida_continua_concluida_apos_o_prazo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 17: uma estação concluída permanece registrada."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    estacao.desafio.encerrar_em = agora_utc() - timedelta(minutes=5)
    db.add(
        ProgressoEstacao(
            campanha_id=campanha.id,
            usuario_id=participante.id,
            estacao_id=estacao.id,
            iniciado_em=agora_utc(),
            concluido_em=agora_utc(),
        )
    )
    db.commit()

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["estacoes"][0]["status"] == "CONCLUIDA"


def test_jornada_concluida_entrega_a_mensagem_final(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    db.query(type(campanha)).filter_by(id=campanha.id).update(
        {"mensagem_final": "Parabéns pela jornada."}
    )
    db.commit()
    _publicar(client, campanha.id, autenticar("SGQ001"))

    for estacao in db.query(Estacao).filter_by(campanha_id=campanha.id):
        db.add(
            ProgressoEstacao(
                campanha_id=campanha.id,
                usuario_id=participante.id,
                estacao_id=estacao.id,
                iniciado_em=agora_utc(),
                concluido_em=agora_utc(),
            )
        )
    db.commit()

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["jornada_concluida"] is True
    assert corpo["percentual_progresso"] == 100
    assert corpo["mensagem_final"] == "Parabéns pela jornada."


def test_mensagem_final_so_aparece_no_fim(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    db.query(type(campanha)).filter_by(id=campanha.id).update(
        {"mensagem_final": "Parabéns pela jornada."}
    )
    db.commit()
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["mensagem_final"] is None


def test_dia_atual_comeca_em_um(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["dia_atual"] == 1


def test_campanha_futura_ainda_nao_tem_dia_atual(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(
        gestor, estacoes=2, com_questoes=True, inicio=hoje_local() + timedelta(days=5)
    )
    _publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/minha", headers=autenticar("000123")).json()

    assert corpo["dia_atual"] is None
    assert all(estacao["status"] == "BLOQUEADA" for estacao in corpo["estacoes"])


def test_gestor_nao_faz_a_jornada_mas_acompanha(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Perfis de gestão não participam: acompanham pelo modo de gestão."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    cabecalho = autenticar("SGQ001")
    _publicar(client, campanha.id, cabecalho)

    assert client.get("/api/v1/jornada/minha", headers=cabecalho).status_code == 403

    acompanhamento = client.get(
        f"/api/v1/campanhas/{campanha.id}/acompanhamento", headers=cabecalho
    )
    assert acompanhamento.status_code == 200
    assert acompanhamento.json()["total_inscritos"] == 1
    assert len(acompanhamento.json()["estacoes"]) == 1


def test_campanha_em_rascunho_nao_aparece_para_o_participante(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    criar_campanha(gestor, estacoes=1, com_questoes=True)

    resposta = client.get("/api/v1/jornada/minha", headers=autenticar("000123"))

    assert resposta.status_code == 404
