"""Administração de usuários e permissões: exclusiva do Superadmin.

Contas nascem pelo cadastro próprio, como participante. O Superadmin promove,
rebaixa, bloqueia e desbloqueia; o gestor da qualidade não administra contas.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import LogAuditoria, PerfilUsuario, Usuario
from tests.conftest import SENHA_PADRAO


def test_colaborador_nao_acessa_administracao_de_usuarios(
    client: TestClient, criar_usuario, autenticar
) -> None:
    alvo = criar_usuario(matricula="0124")
    criar_usuario(matricula="0123")
    cabecalho = autenticar("0123")

    assert client.get("/api/v1/usuarios", headers=cabecalho).status_code == 403
    assert (
        client.put(
            f"/api/v1/usuarios/{alvo.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/auditoria", headers=cabecalho).status_code == 403


def test_gestor_nao_administra_usuarios(client: TestClient, criar_usuario, autenticar) -> None:
    """O gestor administra campanhas, não contas (nem as de participantes)."""
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    alvo = criar_usuario(matricula="0123")
    cabecalho = autenticar("SGQ001")

    assert client.get("/api/v1/usuarios", headers=cabecalho).status_code == 403
    assert client.get(f"/api/v1/usuarios/{alvo.id}", headers=cabecalho).status_code == 403
    assert (
        client.put(
            f"/api/v1/usuarios/{alvo.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/usuarios/{alvo.id}/bloquear", headers=cabecalho).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/usuarios/{alvo.id}/desbloquear", headers=cabecalho).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/usuarios/{alvo.id}/codigo-ativacao", headers=cabecalho).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/usuarios/{alvo.id}", headers=cabecalho, json={"nome_completo": "Outro"}
        ).status_code
        == 403
    )
    assert client.get("/api/v1/auditoria", headers=cabecalho).status_code == 403


def test_nao_existe_cadastro_administrativo_de_contas(
    client: TestClient, criar_usuario, autenticar
) -> None:
    """Nem o Superadmin cria contas: elas nascem pelo cadastro próprio."""
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")

    resposta = client.post(
        "/api/v1/usuarios",
        headers=cabecalho,
        json={"matricula": "0999", "nome_completo": "Teste Silva"},
    )

    assert resposta.status_code == 405


def test_superadmin_promove_e_rebaixa(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    admin = criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    alvo = criar_usuario(matricula="0123")
    cabecalho = autenticar("ADM001")

    promovido = client.put(
        f"/api/v1/usuarios/{alvo.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
    )
    assert promovido.status_code == 200, promovido.text
    assert promovido.json()["perfil"] == "SGQ"
    assert "GERIR_CAMPANHAS" in promovido.json()["permissoes"]
    assert promovido.json()["participa"] is False

    rebaixado = client.put(
        f"/api/v1/usuarios/{alvo.id}/perfil", headers=cabecalho, json={"perfil": "COLABORADOR"}
    )
    assert rebaixado.status_code == 200
    assert rebaixado.json()["perfil"] == "COLABORADOR"
    assert "GERIR_CAMPANHAS" not in rebaixado.json()["permissoes"]

    acoes = [
        log.acao
        for log in db.query(LogAuditoria).filter_by(entidade="usuarios", entidade_id=alvo.id)
    ]
    assert acoes == ["USUARIO_PROMOVIDO", "USUARIO_REBAIXADO"]
    assert all(
        log.usuario_id == admin.id
        for log in db.query(LogAuditoria).filter_by(entidade="usuarios", entidade_id=alvo.id)
    )


def test_ninguem_altera_o_proprio_perfil(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="ADM002", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    eu = client.get("/api/v1/auth/eu", headers=cabecalho).json()

    resposta = client.put(
        f"/api/v1/usuarios/{eu['id']}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
    )

    assert resposta.status_code == 409
    assert "próprio perfil" in resposta.json()["detail"]


def test_perfil_nao_muda_pela_edicao_cadastral(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    """Perfil só muda pela rota própria, auditada; o PATCH recusa o campo."""
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    alvo = criar_usuario(matricula="0123")
    cabecalho = autenticar("ADM001")

    resposta = client.patch(
        f"/api/v1/usuarios/{alvo.id}", headers=cabecalho, json={"perfil": "ADMIN"}
    )

    assert resposta.status_code == 422
    db.expire_all()
    assert db.get(Usuario, alvo.id).perfil is PerfilUsuario.COLABORADOR


def test_ultimo_superadmin_nao_pode_ser_rebaixado_nem_bloqueado(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    primeiro = criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    segundo = criar_usuario(matricula="ADM002", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM002")

    # Com dois Superadmins, rebaixar o outro é permitido.
    assert (
        client.put(
            f"/api/v1/usuarios/{primeiro.id}/perfil",
            headers=cabecalho,
            json={"perfil": "COLABORADOR"},
        ).status_code
        == 200
    )

    # Agora só resta o próprio: nem ele mesmo se rebaixa ou se bloqueia.
    assert (
        client.put(
            f"/api/v1/usuarios/{segundo.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
        ).status_code
        == 409
    )
    assert (
        client.post(f"/api/v1/usuarios/{segundo.id}/bloquear", headers=cabecalho).status_code
        == 409
    )
    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="ADM002").one().perfil is PerfilUsuario.ADMIN


def test_ultimo_superadmin_ativo_e_protegido_no_servico(db: Session, criar_usuario) -> None:
    """A proteção vale mesmo sem passar pela rota (ex.: outro admin bloqueado)."""
    import pytest

    from app.core.erros import Conflito
    from app.services import usuarios

    autor = criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    ultimo = criar_usuario(matricula="ADM002", perfil=PerfilUsuario.ADMIN)
    # O autor está bloqueado: ADM002 é o único Superadmin ativo.
    autor.ativo = False
    db.commit()

    with pytest.raises(Conflito):
        usuarios.alterar_perfil(db, autor=autor, usuario=ultimo, perfil=PerfilUsuario.SGQ)
    with pytest.raises(Conflito):
        usuarios.bloquear(db, autor=autor, usuario=ultimo)


def test_superadmin_nao_bloqueia_a_propria_conta(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="ADM002", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    eu = client.get("/api/v1/auth/eu", headers=cabecalho).json()

    resposta = client.post(f"/api/v1/usuarios/{eu['id']}/bloquear", headers=cabecalho)

    assert resposta.status_code == 409
    assert "própria conta" in resposta.json()["detail"]


def test_bloqueio_tira_o_acesso_e_desbloqueio_devolve(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    alvo = criar_usuario(matricula="0123")
    cabecalho_alvo = autenticar("0123")
    cabecalho_admin = autenticar("ADM001")

    assert client.get("/api/v1/auth/eu", headers=cabecalho_alvo).status_code == 200

    bloqueio = client.post(f"/api/v1/usuarios/{alvo.id}/bloquear", headers=cabecalho_admin)
    assert bloqueio.status_code == 200
    assert bloqueio.json()["ativo"] is False
    assert client.get("/api/v1/auth/eu", headers=cabecalho_alvo).status_code == 401
    # Nem um login novo, com a senha certa, entra.
    assert (
        client.post(
            "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
        ).status_code
        != 200
    )

    desbloqueio = client.post(f"/api/v1/usuarios/{alvo.id}/desbloquear", headers=cabecalho_admin)
    assert desbloqueio.status_code == 200
    assert desbloqueio.json()["ativo"] is True
    autenticar("0123")

    acoes = {log.acao for log in db.query(LogAuditoria).filter_by(entidade_id=alvo.id)}
    assert {"USUARIO_BLOQUEADO", "USUARIO_DESBLOQUEADO"} <= acoes


def test_somente_superadmin_cadastra_setores(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    cabecalho = autenticar("SGQ001")

    assert client.post("/api/v1/setores", headers=cabecalho, json={"nome": "Novo"}).status_code == 403
    assert client.get("/api/v1/setores", headers=cabecalho).status_code == 200


def test_listagem_de_usuarios_filtra_por_busca_e_perfil(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN, nome="Admin Geral")
    cabecalho = autenticar("ADM001")
    criar_usuario(matricula="0123", nome="Ana Souza")
    criar_usuario(matricula="0124", nome="Bruno Lima")
    criar_usuario(matricula="SGQ001", nome="Carla Dias", perfil=PerfilUsuario.SGQ)

    por_nome = client.get("/api/v1/usuarios", headers=cabecalho, params={"busca": "Ana"})
    assert por_nome.status_code == 200
    assert [item["nome_completo"] for item in por_nome.json()["itens"]] == ["Ana Souza"]

    por_matricula = client.get("/api/v1/usuarios", headers=cabecalho, params={"busca": "0124"})
    assert [item["nome_completo"] for item in por_matricula.json()["itens"]] == ["Bruno Lima"]

    por_perfil = client.get("/api/v1/usuarios", headers=cabecalho, params={"perfil": "SGQ"})
    assert [item["nome_completo"] for item in por_perfil.json()["itens"]] == ["Carla Dias"]

    item = por_nome.json()["itens"][0]
    # Dados que a tela de administração mostra.
    for campo in ("matricula", "perfil", "criado_em", "ativo", "conta_ativada", "permissoes"):
        assert campo in item


def test_historico_administrativo_e_exclusivo_do_superadmin(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN, nome="Admin Geral")
    alvo = criar_usuario(matricula="0123", nome="Ana Souza")
    cabecalho = autenticar("ADM001")
    client.put(f"/api/v1/usuarios/{alvo.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"})

    resposta = client.get(
        "/api/v1/auditoria", headers=cabecalho, params={"acao": "USUARIO_PROMOVIDO"}
    )

    assert resposta.status_code == 200
    registro = resposta.json()["itens"][0]
    assert registro["responsavel"]["matricula"] == "ADM001"
    assert registro["alvo"] == "Ana Souza"
    assert registro["dados_anteriores"]["perfil"] == "COLABORADOR"
    assert registro["dados_novos"]["perfil"] == "SGQ"
    assert "USUARIO_PROMOVIDO" in client.get("/api/v1/auditoria/acoes", headers=cabecalho).json()


def test_superadmin_corrige_nome_setor_e_turno_da_conta(
    client: TestClient, criar_usuario, autenticar, db: Session, criar_setor, criar_turno
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    producao = criar_setor("Producao")
    pintura = criar_setor("Pintura")
    turno = criar_turno("1o Turno")
    alvo = criar_usuario(matricula="0555", nome="Bruno", setor_id=producao.id, turno_id=turno.id)

    resposta = client.patch(
        f"/api/v1/usuarios/{alvo.id}",
        headers=cabecalho,
        json={"nome_completo": "Bruno  Lima", "setor_id": pintura.id, "turno_id": None},
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["nome_completo"] == "Bruno Lima"
    assert corpo["setor"]["id"] == pintura.id
    assert corpo["turno"] is None
    assert corpo["matricula"] == "0555"
    registro = db.query(LogAuditoria).filter_by(acao="USUARIO_ATUALIZADO").one()
    assert registro.dados_anteriores["setor_id"] == producao.id

    inexistente = client.patch(
        f"/api/v1/usuarios/{alvo.id}", headers=cabecalho, json={"setor_id": 9999}
    )
    assert inexistente.status_code == 404
    # Matrícula e perfil não mudam por esta rota.
    assert (
        client.patch(
            f"/api/v1/usuarios/{alvo.id}", headers=cabecalho, json={"matricula": "0556"}
        ).status_code
        == 422
    )