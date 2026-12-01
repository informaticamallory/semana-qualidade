"""Excluir conta: só quem nunca participou, e nunca Superadmin nem a própria."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import (
    Estacao,
    Inscricao,
    LogAuditoria,
    PerfilUsuario,
    ProgressoEstacao,
    Usuario,
)
from app.services import auditoria
from tests.test_cadastro import identificar
from tests.test_ranking import lancar


def excluir(client: TestClient, cabecalho: dict, usuario: Usuario, matricula: str | None = None):
    return client.post(
        f"/api/v1/usuarios/{usuario.id}/excluir",
        headers=cabecalho,
        json={"matricula": usuario.matricula if matricula is None else matricula},
    )


def superadmin(criar_usuario, autenticar) -> tuple[Usuario, dict]:
    admin = criar_usuario(matricula="ADM001", nome="Superadmin", perfil=PerfilUsuario.ADMIN)
    return admin, autenticar("ADM001")


def test_exclui_conta_sem_participacao_e_a_pessoa_cadastra_de_novo(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar, na_base_rh
) -> None:
    admin, cabecalho = superadmin(criar_usuario, autenticar)
    na_base_rh("000777", "Ana Souza")
    pessoa = criar_usuario(matricula="000777", nome="Ana Souza")
    criar_campanha(criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ))
    pessoa_id = pessoa.id

    resposta = excluir(client, cabecalho, pessoa, matricula=" 000777 ")

    assert resposta.status_code == 200, resposta.text
    db.expire_all()
    assert db.get(Usuario, pessoa_id) is None
    assert db.query(Inscricao).filter_by(usuario_id=pessoa_id).count() == 0
    registro = db.query(LogAuditoria).filter_by(acao="USUARIO_EXCLUIDO").one()
    assert registro.usuario_id == admin.id
    assert registro.entidade_id == pessoa_id
    assert registro.dados_anteriores["matricula"] == "000777"
    assert "Ana Souza" in registro.descricao

    # Está na base do RH: pode fazer o primeiro acesso de novo, do zero.
    novo = identificar(client)
    assert novo.status_code == 200, novo.text
    assert novo.json()["etapa"] == "CRIAR_SENHA"


def test_quem_participou_so_pode_ser_bloqueado(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    _, cabecalho = superadmin(criar_usuario, autenticar)
    pessoa = criar_usuario(matricula="000777", nome="Ana Souza")
    campanha = criar_campanha(criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ))
    lancar(db, campanha.id, pessoa.id, "20.00")
    db.commit()

    resposta = excluir(client, cabecalho, pessoa)

    assert resposta.status_code == 409
    assert "lançamento(s) de pontos" in resposta.json()["detail"]
    assert "Bloquear" in resposta.json()["detail"]
    db.expire_all()
    assert db.get(Usuario, pessoa.id) is not None


def test_so_abrir_a_estacao_nao_e_participar(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Abrir a estação cria um progresso vazio; responder é que conta."""
    _, cabecalho = superadmin(criar_usuario, autenticar)
    pessoa = criar_usuario(matricula="000777", nome="Ana Souza")
    campanha = criar_campanha(criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ))
    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    db.add(
        ProgressoEstacao(campanha_id=campanha.id, usuario_id=pessoa.id, estacao_id=estacao.id)
    )
    db.commit()
    progresso = db.query(ProgressoEstacao).filter_by(usuario_id=pessoa.id).one()

    progresso.questoes_respondidas = 1
    db.commit()
    assert excluir(client, cabecalho, pessoa).status_code == 409

    progresso.questoes_respondidas = 0
    db.commit()
    assert excluir(client, cabecalho, pessoa).status_code == 200


def test_nao_exclui_superadmin_a_si_mesmo_nem_sem_confirmar(
    client: TestClient, db: Session, criar_usuario, autenticar
) -> None:
    admin, cabecalho = superadmin(criar_usuario, autenticar)
    outro_admin = criar_usuario(matricula="ADM002", perfil=PerfilUsuario.ADMIN)
    pessoa = criar_usuario(matricula="000777")

    assert excluir(client, cabecalho, admin).status_code == 409
    assert excluir(client, cabecalho, outro_admin).status_code == 409
    errada = excluir(client, cabecalho, pessoa, matricula="000778")
    assert errada.status_code == 409
    assert "matrícula" in errada.json()["detail"]
    db.expire_all()
    assert db.query(Usuario).count() == 3
    assert db.query(LogAuditoria).filter_by(acao="USUARIO_EXCLUIDO").count() == 0


def test_so_o_superadmin_exclui(client: TestClient, db: Session, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    pessoa = criar_usuario(matricula="000777")

    for matricula in ("SGQ001", "000123"):
        assert excluir(client, autenticar(matricula), pessoa).status_code == 403
    db.expire_all()
    assert db.get(Usuario, pessoa.id) is not None


def test_gestor_excluido_deixa_o_historico_sem_autor(
    client: TestClient, db: Session, criar_usuario, autenticar
) -> None:
    """O histórico fica; os registros feitos pela conta perdem só o autor."""
    _, cabecalho = superadmin(criar_usuario, autenticar)
    gestor = criar_usuario(matricula="SGQ001", nome="Gestor", perfil=PerfilUsuario.SGQ)
    auditoria.registrar(db, acao="CAMPANHA_CRIADA", entidade="campanhas", usuario_id=gestor.id)
    db.commit()

    assert excluir(client, cabecalho, gestor).status_code == 200

    db.expire_all()
    antigo = db.query(LogAuditoria).filter_by(acao="CAMPANHA_CRIADA").one()
    assert antigo.usuario_id is None


def test_unico_responsavel_por_campanha_nao_e_excluido(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Sem responsável, a campanha não pode ser publicada: outro assume antes."""
    _, cabecalho = superadmin(criar_usuario, autenticar)
    gestor = criar_usuario(matricula="SGQ001", nome="Gestor", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor)

    recusada = excluir(client, cabecalho, gestor)
    assert recusada.status_code == 409
    assert campanha.nome in recusada.json()["detail"]

    outro = criar_usuario(matricula="SGQ002", nome="Outro gestor", perfil=PerfilUsuario.SGQ)
    assumir = client.post(
        f"/api/v1/campanhas/{campanha.id}/gestores",
        headers=autenticar("SGQ002"),
        json={"usuario_id": outro.id, "responsavel": True},
    )
    assert assumir.status_code == 201, assumir.text
    assert excluir(client, cabecalho, gestor).status_code == 200
