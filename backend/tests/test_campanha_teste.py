"""Ambiente de teste: cópia da campanha que só a gestão joga."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, garantir_utc, hoje_local
from app.models import (
    Campanha,
    DesafioDiario,
    Inscricao,
    LancamentoPonto,
    LogAuditoria,
    PerfilUsuario,
    Questao,
    Resposta,
    StatusCampanha,
)
from app.services import campanhas, ranking
from app.services.cadastro import inscrever_nas_campanhas_publicadas
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar


def preparar(db: Session, client: TestClient, criar_usuario, criar_campanha, autenticar):
    """Campanha real publicada, que só começa daqui a cinco dias."""
    criar_usuario(matricula="SGQ001", nome="Gestora", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", nome="Admin", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="000123", nome="Colaborador")
    gestor = db.query(campanhas.Usuario).filter_by(matricula="SGQ001").one()
    real = criar_campanha(gestor, estacoes=2, inicio=hoje_local() + timedelta(days=5))
    for ordem in (1, 2):
        adicionar_questao(db, real.id, estacao_de(db, real.id, ordem).id, titulo=f"P{ordem}")
    publicar(client, real.id, autenticar("SGQ001"))
    db.refresh(real)
    return real


def criar_teste(client: TestClient, campanha_id: int, cabecalho: dict):
    return client.post(f"/api/v1/campanhas/{campanha_id}/teste", headers=cabecalho)


def questao_do_teste(db: Session, teste_id: int, ordem: int = 1) -> Questao:
    estacao = estacao_de(db, teste_id, ordem)
    return db.query(Questao).filter_by(campanha_id=teste_id, estacao_id=estacao.id).one()


def responder(client: TestClient, db: Session, questao: Questao, cabecalho: dict):
    return client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )


def test_cria_a_copia_aberta_so_com_a_gestao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)

    criada = criar_teste(client, real.id, autenticar("SGQ001"))

    assert criada.status_code == 201, criada.text
    corpo = criada.json()
    assert corpo["eh_teste"] is True
    assert corpo["campanha_origem_id"] == real.id
    assert corpo["nome"] == f"TESTE — {real.nome}"
    assert corpo["status"] == "PUBLICADA"

    teste = db.get(Campanha, corpo["id"])
    # As perguntas vieram com o gabarito; a real ficou como estava.
    assert db.query(Questao).filter_by(campanha_id=teste.id).count() == 2
    assert db.query(Questao).filter_by(campanha_id=real.id).count() == 2
    # Tudo aberto na hora, mesmo com a real começando daqui a cinco dias.
    for desafio in db.query(DesafioDiario).filter_by(campanha_id=teste.id):
        assert garantir_utc(desafio.liberar_em) <= agora_utc()
        assert desafio.encerrar_em is None
    # Inscritos: só a gestão.
    inscritos = {
        usuario.matricula for usuario in db.scalars(campanhas.consulta_participantes(teste.id))
    }
    assert inscritos == {"SGQ001", "ADM001"}
    assert db.query(LogAuditoria).filter_by(acao="CAMPANHA_TESTE_CRIADA").count() == 1

    # Uma cópia por vez.
    assert criar_teste(client, real.id, autenticar("SGQ001")).status_code == 409


def test_gestao_joga_o_teste_e_entra_no_ranking_dele(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    teste_id = criar_teste(client, real.id, autenticar("SGQ001")).json()["id"]
    cabecalho = autenticar("SGQ001")

    minha = client.get("/api/v1/jornada/minha", headers=cabecalho)
    assert minha.status_code == 200, minha.text
    assert minha.json()["campanha"]["id"] == teste_id
    assert minha.json()["campanha"]["eh_teste"] is True

    resposta = responder(client, db, questao_do_teste(db, teste_id), cabecalho)
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["pontuacao_final"] == "20.00"

    teste = db.get(Campanha, teste_id)
    linhas = ranking.calcular(db, teste)
    assert [linha.usuario.nome_completo for linha in linhas if linha.pontos_total > 0] == ["Gestora"]
    # Nada disso chegou à campanha real.
    assert db.query(LancamentoPonto).filter_by(campanha_id=real.id).count() == 0
    assert db.query(Resposta).filter_by(campanha_id=real.id).count() == 0


def test_gestao_continua_fora_da_campanha_real(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("SGQ001")

    # Sem teste aberto, a jornada continua fechada para a gestão.
    assert client.get("/api/v1/jornada/minha", headers=cabecalho).status_code == 403

    criar_teste(client, real.id, cabecalho)
    pergunta_real = db.query(Questao).filter_by(campanha_id=real.id).first()
    recusada = responder(client, db, pergunta_real, cabecalho)
    assert recusada.status_code == 404
    assert db.query(Resposta).filter_by(campanha_id=real.id).count() == 0


def test_colaborador_nunca_ve_nem_joga_o_teste(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    teste_id = criar_teste(client, real.id, autenticar("SGQ001")).json()["id"]
    cabecalho = autenticar("000123")

    minha = client.get("/api/v1/jornada/minha", headers=cabecalho)
    assert minha.status_code == 200
    assert minha.json()["campanha"]["id"] == real.id

    recusada = responder(client, db, questao_do_teste(db, teste_id), cabecalho)
    assert recusada.status_code == 404

    # Primeiro acesso e sincronização também não o colocam no teste.
    colaborador = db.query(campanhas.Usuario).filter_by(matricula="000123").one()
    inscrever_nas_campanhas_publicadas(db, colaborador)
    sincronizada = client.post(
        f"/api/v1/campanhas/{teste_id}/inscricoes/sincronizar", headers=autenticar("SGQ001")
    )
    assert sincronizada.status_code == 200
    db.commit()
    assert (
        db.query(Inscricao).filter_by(campanha_id=teste_id, usuario_id=colaborador.id).count()
        == 0
    )


def test_recomecar_zera_e_abre_tudo_de_novo(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    teste_id = criar_teste(client, real.id, autenticar("SGQ001")).json()["id"]
    cabecalho = autenticar("SGQ001")
    responder(client, db, questao_do_teste(db, teste_id), cabecalho)
    # Fechada pela gestão no meio do ensaio.
    desafio = db.query(DesafioDiario).filter_by(campanha_id=teste_id).first()
    desafio.bloqueado_manualmente_em = agora_utc()
    db.commit()

    zerado = client.post(f"/api/v1/campanhas/{teste_id}/teste/recomecar", headers=cabecalho)

    assert zerado.status_code == 200, zerado.text
    db.expire_all()
    assert db.query(Resposta).filter_by(campanha_id=teste_id).count() == 0
    assert db.query(LancamentoPonto).filter_by(campanha_id=teste_id).count() == 0
    assert db.query(DesafioDiario).filter_by(
        campanha_id=teste_id, bloqueado_manualmente_em=None
    ).count() == 2
    assert db.query(Inscricao).filter_by(campanha_id=teste_id).count() == 2
    # Dá para jogar de novo, do zero.
    de_novo = responder(client, db, questao_do_teste(db, teste_id), cabecalho)
    assert de_novo.status_code == 201
    assert de_novo.json()["pontuacao_final"] == "20.00"


def test_excluir_o_teste_nao_toca_na_real(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("SGQ001")
    teste_id = criar_teste(client, real.id, cabecalho).json()["id"]
    responder(client, db, questao_do_teste(db, teste_id), cabecalho)

    excluido = client.delete(f"/api/v1/campanhas/{teste_id}/teste", headers=cabecalho)

    assert excluido.status_code == 200, excluido.text
    db.expire_all()
    assert db.get(Campanha, teste_id) is None
    assert db.get(Campanha, real.id).status is StatusCampanha.PUBLICADA
    assert db.query(Questao).filter_by(campanha_id=real.id).count() == 2
    assert db.query(LogAuditoria).filter_by(acao="CAMPANHA_TESTE_EXCLUIDA").count() == 1
    # Sem teste aberto, a gestão volta a ficar fora da jornada.
    assert client.get("/api/v1/jornada/minha", headers=cabecalho).status_code == 403
    # E pode criar outro.
    assert criar_teste(client, real.id, cabecalho).status_code == 201


def test_recomecar_e_excluir_recusam_a_campanha_real(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("SGQ001")

    assert client.post(
        f"/api/v1/campanhas/{real.id}/teste/recomecar", headers=cabecalho
    ).status_code == 409
    assert client.delete(f"/api/v1/campanhas/{real.id}/teste", headers=cabecalho).status_code == 409
    db.expire_all()
    assert db.get(Campanha, real.id) is not None


def test_so_a_gestao_cria_o_teste(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)

    assert criar_teste(client, real.id, autenticar("000123")).status_code == 403
    assert db.query(Campanha).filter_by(eh_teste=True).count() == 0


def test_imagem_compartilhada_fica_no_disco(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """A cópia aponta para a mesma imagem; excluir o teste não a apaga."""
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    pergunta = db.query(Questao).filter_by(campanha_id=real.id).first()
    pergunta.imagem_path = "questoes/cena.png"
    db.commit()
    cabecalho = autenticar("SGQ001")
    teste_id = criar_teste(client, real.id, cabecalho).json()["id"]
    assert db.query(Questao).filter_by(
        campanha_id=teste_id, imagem_path="questoes/cena.png"
    ).count() == 1

    from app.services import campanha_teste

    caminhos = campanha_teste.excluir(db, db.get(Campanha, teste_id))
    assert caminhos == ["questoes/cena.png"]
    assert campanhas.arquivos_sem_uso(db, caminhos) == []
    db.rollback()


def test_nota_do_ajuste_vale_para_a_gestao_no_teste(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """No teste, um gestor lança ajuste para outro, como faria com um colaborador."""
    real = preparar(db, client, criar_usuario, criar_campanha, autenticar)
    teste_id = criar_teste(client, real.id, autenticar("SGQ001")).json()["id"]
    admin = db.query(campanhas.Usuario).filter_by(matricula="ADM001").one()

    ajuste = client.post(
        f"/api/v1/campanhas/{teste_id}/pontuacao/ajuste",
        headers=autenticar("SGQ001"),
        json={"usuario_id": admin.id, "pontos": "5.00", "motivo": "Ensaio do ajuste"},
    )

    assert ajuste.status_code in (200, 201), ajuste.text
    assert db.query(LancamentoPonto).filter_by(
        campanha_id=teste_id, usuario_id=admin.id
    ).one().pontos == Decimal("5.00")
