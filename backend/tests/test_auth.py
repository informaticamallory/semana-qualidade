"""Autenticacao: login, bloqueio, refresh e troca de senha."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import PerfilUsuario, SessaoRefresh, Usuario
from app.services.autenticacao import JANELA_REUSO_SEGUNDOS
from tests.conftest import SENHA_PADRAO


def test_login_com_credenciais_validas(client: TestClient, criar_usuario) -> None:
    criar_usuario(matricula="0123", nome="Ana Souza")

    resposta = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["usuario"]["matricula"] == "0123"
    assert corpo["usuario"]["nome_completo"] == "Ana Souza"
    assert corpo["token_type"] == "bearer"
    assert corpo["access_token"]
    assert "jornada_refresh" in resposta.cookies


def test_matricula_preserva_zeros_a_esquerda(client: TestClient, criar_usuario) -> None:
    """Matricula e texto: 0123 e 123 sao cadastros diferentes (secao 4)."""
    criar_usuario(matricula="0123", nome="Com zero")
    criar_usuario(matricula="123", nome="Sem zero")

    com_zero = client.post("/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO})
    sem_zero = client.post("/api/v1/auth/login", json={"matricula": "123", "senha": SENHA_PADRAO})

    assert com_zero.json()["usuario"]["nome_completo"] == "Com zero"
    assert sem_zero.json()["usuario"]["nome_completo"] == "Sem zero"


def test_prefixo_00_do_cracha_antigo_e_opcional(client: TestClient, criar_usuario) -> None:
    """O "00" do crachá antigo saiu: 000174 e 0174 chegam à mesma conta."""
    criar_usuario(matricula="0174", nome="Pessoa 174")

    for digitada in ("0174", "000174", " 000174 "):
        resposta = client.post(
            "/api/v1/auth/login", json={"matricula": digitada, "senha": SENHA_PADRAO}
        )
        assert resposta.status_code == 200, digitada
        assert resposta.json()["usuario"]["matricula"] == "0174"


def test_so_o_prefixo_00_de_seis_digitos_sai() -> None:
    from app.core.matricula import canonica

    assert canonica("000174") == "0174"
    assert canonica("001234") == "1234"
    assert canonica("0017") == "0017"  # 4 dígitos: fica como está
    assert canonica("00174") == "00174"  # 5 dígitos: não é o crachá antigo
    assert canonica("0000174") == "0000174"
    assert canonica("00ab12") == "00AB12"  # não numérica: não mexe
    assert canonica("123456") == "123456"


def test_senha_incorreta_nao_revela_se_a_matricula_existe(
    client: TestClient, criar_usuario
) -> None:
    criar_usuario(matricula="0123")

    existente = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": "SenhaErrada1"}
    )
    inexistente = client.post(
        "/api/v1/auth/login", json={"matricula": "999999", "senha": "SenhaErrada1"}
    )

    assert existente.status_code == 401
    assert inexistente.status_code == 401
    assert existente.json()["detail"] == inexistente.json()["detail"]


def test_conta_nao_ativada_nao_faz_login(client: TestClient, criar_usuario) -> None:
    criar_usuario(matricula="0123", ativado=False)

    resposta = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )

    assert resposta.status_code == 401
    assert "não foi ativada" in resposta.json()["detail"]


def test_conta_inativa_nao_faz_login(client: TestClient, criar_usuario) -> None:
    criar_usuario(matricula="0123", ativo=False)

    resposta = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )

    assert resposta.status_code == 401
    assert "inativa" in resposta.json()["detail"]


def test_bloqueio_apos_tentativas_incorretas(
    client: TestClient, criar_usuario, db: Session
) -> None:
    """LOGIN_MAX_TENTATIVAS vale 3 nos testes."""
    criar_usuario(matricula="0123")

    for _ in range(2):
        falha = client.post(
            "/api/v1/auth/login", json={"matricula": "0123", "senha": "Errada123"}
        )
        assert falha.status_code == 401

    bloqueio = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": "Errada123"}
    )
    assert bloqueio.status_code == 429

    # Mesmo com a senha certa, continua bloqueado.
    correta = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )
    assert correta.status_code == 429

    usuario = db.query(Usuario).filter_by(matricula="0123").one()
    assert usuario.bloqueado_ate is not None


def test_login_bem_sucedido_zera_o_contador(client: TestClient, criar_usuario, db: Session) -> None:
    criar_usuario(matricula="0123")

    client.post("/api/v1/auth/login", json={"matricula": "0123", "senha": "Errada123"})
    client.post("/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO})

    db.expire_all()
    usuario = db.query(Usuario).filter_by(matricula="0123").one()
    assert usuario.tentativas_login == 0
    assert usuario.ultimo_acesso_em is not None


def test_rota_protegida_exige_token(client: TestClient) -> None:
    assert client.get("/api/v1/auth/eu").status_code == 401


def test_token_invalido_e_recusado(client: TestClient) -> None:
    resposta = client.get("/api/v1/auth/eu", headers={"Authorization": "Bearer token.falso.aqui"})
    assert resposta.status_code == 401


def test_eu_retorna_o_usuario_autenticado(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="0123", nome="Ana Souza")
    cabecalho = autenticar("0123")

    resposta = client.get("/api/v1/auth/eu", headers=cabecalho)

    assert resposta.status_code == 200
    assert resposta.json()["matricula"] == "0123"
    assert resposta.json()["conta_ativada"] is True


def test_refresh_rotaciona_o_token(client: TestClient, criar_usuario) -> None:
    criar_usuario(matricula="0123")
    login = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )
    primeiro_refresh = login.cookies["jornada_refresh"]

    renovacao = client.post("/api/v1/auth/refresh")

    assert renovacao.status_code == 200
    assert renovacao.cookies["jornada_refresh"] != primeiro_refresh


def test_reapresentacao_logo_apos_a_rotacao_e_tolerada(
    client: TestClient, criar_usuario
) -> None:
    """Duas chamadas concorrentes do proprio cliente nao derrubam a sessao.

    E o caso do StrictMode do React e de retransmissoes de rede: o mesmo token
    chega duas vezes em segundos. Tratar isso como roubo deslogaria o usuario
    sem motivo.
    """
    criar_usuario(matricula="0123")
    login = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )
    antigo = login.cookies["jornada_refresh"]

    client.post("/api/v1/auth/refresh")  # rotaciona; o antigo fica revogado

    client.cookies.set("jornada_refresh", antigo)
    repeticao = client.post("/api/v1/auth/refresh")
    assert repeticao.status_code == 200

    # A sessao segue viva.
    assert client.post("/api/v1/auth/refresh").status_code == 200


def test_reuso_tardio_de_refresh_revogado_derruba_todas_as_sessoes(
    client: TestClient, criar_usuario, db: Session
) -> None:
    """Fora da janela de tolerancia, reuso e tratado como token roubado."""
    criar_usuario(matricula="0123")
    login = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )
    antigo = login.cookies["jornada_refresh"]

    client.post("/api/v1/auth/refresh")

    # Envelhece a revogacao para alem da janela de tolerancia.
    revogada = (
        db.query(SessaoRefresh)
        .filter(SessaoRefresh.revogado_em.isnot(None))
        .order_by(SessaoRefresh.id)
        .first()
    )
    revogada.revogado_em = agora_utc() - timedelta(seconds=JANELA_REUSO_SEGUNDOS + 60)
    db.commit()

    client.cookies.set("jornada_refresh", antigo)
    reuso = client.post("/api/v1/auth/refresh")
    assert reuso.status_code == 401

    # A sessao nova tambem caiu.
    client.cookies.clear()
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_sem_cookie_e_recusado(client: TestClient) -> None:
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revoga_a_sessao(client: TestClient, criar_usuario) -> None:
    criar_usuario(matricula="0123")
    client.post("/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO})

    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_alterar_senha_exige_a_senha_atual(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="0123")
    cabecalho = autenticar("0123")

    resposta = client.post(
        "/api/v1/auth/alterar-senha",
        headers=cabecalho,
        json={
            "senha_atual": "SenhaErrada1",
            "senha_nova": "NovaSenha2026",
            "confirmacao_senha": "NovaSenha2026",
        },
    )

    assert resposta.status_code == 401


def test_alterar_senha_com_sucesso_e_relogin(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="0123")
    cabecalho = autenticar("0123")

    troca = client.post(
        "/api/v1/auth/alterar-senha",
        headers=cabecalho,
        json={
            "senha_atual": SENHA_PADRAO,
            "senha_nova": "NovaSenha2026",
            "confirmacao_senha": "NovaSenha2026",
        },
    )
    assert troca.status_code == 200

    antiga = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": SENHA_PADRAO}
    )
    assert antiga.status_code == 401

    nova = client.post(
        "/api/v1/auth/login", json={"matricula": "0123", "senha": "NovaSenha2026"}
    )
    assert nova.status_code == 200


def test_senha_fraca_e_rejeitada(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="0123")
    cabecalho = autenticar("0123")

    resposta = client.post(
        "/api/v1/auth/alterar-senha",
        headers=cabecalho,
        json={
            "senha_atual": SENHA_PADRAO,
            "senha_nova": "abc",
            "confirmacao_senha": "abc",
        },
    )

    assert resposta.status_code == 422


def test_perfil_vem_do_banco_e_nao_do_token(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    """Rebaixar um perfil tem efeito imediato, sem esperar o token expirar."""
    usuario = criar_usuario(matricula="0900", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("0900")

    assert client.get("/api/v1/usuarios", headers=cabecalho).status_code == 200

    usuario.perfil = PerfilUsuario.COLABORADOR
    db.commit()

    assert client.get("/api/v1/usuarios", headers=cabecalho).status_code == 403


def test_health_check_responde(client: TestClient) -> None:
    resposta = client.get("/api/health")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"
