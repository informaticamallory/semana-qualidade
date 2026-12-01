"""Primeiro acesso, codigos de ativacao e recuperacao assistida (secao 4)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import CodigoAtivacao, PerfilUsuario, Usuario
from tests.conftest import SENHA_PADRAO


def _gerar_codigo(client: TestClient, cabecalho: dict[str, str], usuario_id: int) -> str:
    resposta = client.post(
        f"/api/v1/usuarios/{usuario_id}/codigo-ativacao", headers=cabecalho
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["codigo"]


def test_fluxo_completo_de_primeiro_acesso(
    client: TestClient, criar_usuario, criar_setor, criar_turno, autenticar
) -> None:
    """Conta sem senha (vinda de uma carga antiga) recebe código do Superadmin.

    Não há mais cadastro administrativo de contas; o código serve para contas
    já existentes sem senha e para a recuperação assistida.
    """
    admin = criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    setor = criar_setor("Producao")
    turno = criar_turno("1o Turno")

    novo = criar_usuario(
        matricula="000456",
        nome="Bruno Lima",
        ativado=False,
        setor_id=setor.id,
        turno_id=turno.id,
    )
    assert novo.conta_ativada is False

    codigo = _gerar_codigo(client, cabecalho, novo.id)

    # Etapa 1: conferir os dados
    verificacao = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000456", "codigo": codigo},
    )
    assert verificacao.status_code == 200
    assert verificacao.json() == {
        "matricula": "000456",
        "nome_completo": "Bruno Lima",
        "setor": "Producao",
        "turno": "1o Turno",
    }

    # Etapa 2: definir a senha e ja entrar
    conclusao = client.post(
        "/api/v1/auth/ativacao/concluir",
        json={
            "matricula": "000456",
            "codigo": codigo,
            "senha": "MinhaSenha2026",
            "confirmacao_senha": "MinhaSenha2026",
        },
    )
    assert conclusao.status_code == 201
    assert conclusao.json()["usuario"]["conta_ativada"] is True
    assert "jornada_refresh" in conclusao.cookies

    # E consegue logar normalmente depois
    login = client.post(
        "/api/v1/auth/login", json={"matricula": "000456", "senha": "MinhaSenha2026"}
    )
    assert login.status_code == 200
    assert admin.perfil is PerfilUsuario.ADMIN


def test_codigo_e_de_uso_unico(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)
    codigo = _gerar_codigo(client, cabecalho, alvo.id)

    corpo = {
        "matricula": "000456",
        "codigo": codigo,
        "senha": "MinhaSenha2026",
        "confirmacao_senha": "MinhaSenha2026",
    }
    assert client.post("/api/v1/auth/ativacao/concluir", json=corpo).status_code == 201

    segunda = client.post("/api/v1/auth/ativacao/concluir", json=corpo)
    assert segunda.status_code == 409


def test_gerar_novo_codigo_invalida_o_anterior(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)

    primeiro = _gerar_codigo(client, cabecalho, alvo.id)
    segundo = _gerar_codigo(client, cabecalho, alvo.id)
    assert primeiro != segundo

    antigo = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000456", "codigo": primeiro},
    )
    assert antigo.status_code == 409

    novo = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000456", "codigo": segundo},
    )
    assert novo.status_code == 200


def test_codigo_expirado_e_recusado(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)
    codigo = _gerar_codigo(client, cabecalho, alvo.id)

    registro = db.query(CodigoAtivacao).filter_by(usuario_id=alvo.id).one()
    registro.expira_em = agora_utc() - timedelta(days=1)
    db.commit()

    resposta = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000456", "codigo": codigo},
    )
    assert resposta.status_code == 409


def test_codigo_errado_e_recusado(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)
    _gerar_codigo(client, cabecalho, alvo.id)

    resposta = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000456", "codigo": "XXXX-XXXX"},
    )
    assert resposta.status_code == 409


def test_codigo_de_outro_colaborador_nao_serve(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    primeiro = criar_usuario(matricula="000111", ativado=False)
    criar_usuario(matricula="000222", ativado=False)

    codigo = _gerar_codigo(client, cabecalho, primeiro.id)

    resposta = client.post(
        "/api/v1/auth/ativacao/verificar",
        json={"matricula": "000222", "codigo": codigo},
    )
    assert resposta.status_code == 409


def test_conta_ja_ativada_nao_refaz_o_primeiro_acesso(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=True)

    codigo = _gerar_codigo(client, cabecalho, alvo.id)

    # Gerar codigo para conta ativada = recuperacao: a senha anterior cai.
    assert (
        client.post(
            "/api/v1/auth/login", json={"matricula": "000456", "senha": SENHA_PADRAO}
        ).status_code
        == 401
    )

    # E o colaborador refaz o primeiro acesso com o codigo novo.
    conclusao = client.post(
        "/api/v1/auth/ativacao/concluir",
        json={
            "matricula": "000456",
            "codigo": codigo,
            "senha": "OutraSenha2026",
            "confirmacao_senha": "OutraSenha2026",
        },
    )
    assert conclusao.status_code == 201


def test_recuperacao_assistida_nao_revela_a_senha_anterior(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=True)
    hash_anterior = alvo.senha_hash

    resposta = client.post(
        f"/api/v1/usuarios/{alvo.id}/codigo-ativacao", headers=cabecalho
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert hash_anterior not in str(corpo)
    assert set(corpo) == {
        "matricula",
        "nome_completo",
        "codigo",
        "expira_em",
        "exige_codigo",
        "aviso",
    }

    db.expire_all()
    atualizado = db.query(Usuario).filter_by(matricula="000456").one()
    assert atualizado.senha_hash is None


def test_codigo_em_claro_nao_fica_no_banco(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)

    codigo = _gerar_codigo(client, cabecalho, alvo.id)

    registro = db.query(CodigoAtivacao).filter_by(usuario_id=alvo.id).one()
    assert registro.codigo_hash != codigo
    assert codigo not in registro.codigo_hash


def test_confirmacao_de_senha_precisa_conferir(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("ADM001")
    alvo = criar_usuario(matricula="000456", ativado=False)
    codigo = _gerar_codigo(client, cabecalho, alvo.id)

    resposta = client.post(
        "/api/v1/auth/ativacao/concluir",
        json={
            "matricula": "000456",
            "codigo": codigo,
            "senha": "MinhaSenha2026",
            "confirmacao_senha": "OutraCoisa2026",
        },
    )
    assert resposta.status_code == 422
