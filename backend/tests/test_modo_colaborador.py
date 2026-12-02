"""Modo colaborador do Gestor da Qualidade.

O gestor (SGQ) pode jogar a campanha real para ter o próprio passaporte, mas
fica fora de tudo o que a gestão mede: ranking, indicadores, relatórios,
premiação. O Superadmin não tem o modo, e o cabeçalho sozinho não dá
permissão a ninguém.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Inscricao, LancamentoPonto, Passaporte, PerfilUsuario, Usuario
from tests.test_campanha_teste import criar_teste
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar

MODO = {"X-Modo-Jornada": "colaborador"}


def _preparar(db: Session, client: TestClient, criar_usuario, criar_campanha, autenticar):
    gestor = criar_usuario(matricula="SGQ001", nome="Gestora", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", nome="Admin", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="000123", nome="Colaborador")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    questao = adicionar_questao(db, campanha.id, estacao_de(db, campanha.id).id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, questao


def _com_modo(cabecalho: dict) -> dict:
    return {**cabecalho, **MODO}


def test_gestor_no_modo_colaborador_joga_e_ganha_passaporte(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao = _preparar(db, client, criar_usuario, criar_campanha, autenticar)
    gestora = db.query(Usuario).filter_by(matricula="SGQ001").one()
    # A publicação não inscreve a gestão: só quem entra no modo ganha passaporte.
    assert db.query(Inscricao).filter_by(usuario_id=gestora.id).count() == 0

    cabecalho = _com_modo(autenticar("SGQ001"))
    minha = client.get("/api/v1/jornada/minha", headers=cabecalho)
    assert minha.status_code == 200, minha.text
    assert minha.json()["campanha"]["id"] == campanha.id
    assert db.query(Passaporte).filter_by(usuario_id=gestora.id).count() == 1

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    assert resposta.status_code in (200, 201), resposta.text

    passaporte = client.get("/api/v1/jornada/passaporte", headers=cabecalho).json()
    assert passaporte["estacoes_concluidas"] == 1
    assert passaporte["pontos_confirmados"] == "20.00"
    # Os pontos existem, mas só no passaporte dele.
    assert db.query(LancamentoPonto).filter_by(usuario_id=gestora.id).one().pontos == Decimal(
        "20.00"
    )


def test_gestor_fica_fora_do_ranking_e_dos_indicadores(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao = _preparar(db, client, criar_usuario, criar_campanha, autenticar)
    cabecalho = _com_modo(autenticar("SGQ001"))
    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    gestao = autenticar("ADM001")

    ranking = client.get(f"/api/v1/campanhas/{campanha.id}/ranking", headers=gestao).json()
    assert [item["participante"]["nome_completo"] for item in ranking["itens"]] == [
        "Colaborador"
    ]
    painel = client.get(f"/api/v1/campanhas/{campanha.id}/painel", headers=gestao).json()
    assert painel["total_inscritos"] == 1
    assert painel["total_iniciaram"] == 0
    participacao = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao", headers=gestao
    ).json()
    assert [linha["matricula"] for linha in participacao] == ["000123"]
    respostas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/respostas", headers=gestao
    ).json()
    assert all(questao_item["total_respostas"] == 0 for questao_item in respostas)
    recebidas = client.get(f"/api/v1/campanhas/{campanha.id}/respostas", headers=gestao).json()
    assert recebidas["total"] == 0
    pontuacao = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/pontuacao", headers=gestao
    ).json()
    assert pontuacao == []
    gestora = db.query(Usuario).filter_by(matricula="SGQ001").one()
    extrato = client.get(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/extrato/{gestora.id}", headers=gestao
    )
    assert extrato.status_code == 404
    editor = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao.id}", headers=gestao
    ).json()
    assert editor["total_respostas"] == 0


def test_sem_o_modo_a_gestao_continua_fora_da_campanha_real(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    _preparar(db, client, criar_usuario, criar_campanha, autenticar)

    assert client.get("/api/v1/jornada/minha", headers=autenticar("SGQ001")).status_code == 403
    # O Superadmin não tem o modo: o cabeçalho não muda nada para ele.
    admin = _com_modo(autenticar("ADM001"))
    assert client.get("/api/v1/jornada/minha", headers=admin).status_code == 403


def test_modo_colaborador_e_teste_nao_se_misturam(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _ = _preparar(db, client, criar_usuario, criar_campanha, autenticar)
    teste_id = criar_teste(client, campanha.id, autenticar("SGQ001")).json()["id"]

    no_modo = client.get("/api/v1/jornada/minha", headers=_com_modo(autenticar("SGQ001")))
    sem_modo = client.get("/api/v1/jornada/minha", headers=autenticar("SGQ001"))

    assert no_modo.json()["campanha"]["id"] == campanha.id
    assert sem_modo.json()["campanha"]["id"] == teste_id


def test_colaborador_nao_e_afetado_pelo_cabecalho(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _ = _preparar(db, client, criar_usuario, criar_campanha, autenticar)

    minha = client.get("/api/v1/jornada/minha", headers=_com_modo(autenticar("000123")))

    assert minha.status_code == 200
    assert minha.json()["campanha"]["id"] == campanha.id
