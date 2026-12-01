"""Endurecimento da aplicação (seções 25 e 29).

Os demais arquivos cobrem autorização caso a caso. Aqui ficam as garantias que
valem para a aplicação inteira: cabeçalhos de resposta, recusa de configuração
insegura em produção e a barreira contra leitura de arquivo fora do
armazenamento.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.armazenamento import caminho_absoluto
from app.core.config import SECRET_KEY_PADRAO, Settings
from tests.test_perfil_foto import enviar_foto, imagem_png

CHAVE_FORTE = "a" * 64
BASE_PRODUCAO = {
    "app_env": "production",
    "secret_key": CHAVE_FORTE,
    "cookie_secure": True,
    "cors_origins": ["https://qualidade.mallory.com.br"],
    "database_url": "postgresql+psycopg://u:s@db:5432/jornada",
}


def producao(**mudancas) -> Settings:
    """Monta as configurações de produção com uma alteração pontual.

    ``_env_file=None`` isola o teste do ``.env`` da máquina: sem isso, o
    arquivo local decidiria o resultado.
    """
    return Settings(**{**BASE_PRODUCAO, **mudancas}, _env_file=None)


# --------------------------------------------------------------------------
# Cabeçalhos de resposta
# --------------------------------------------------------------------------
def test_respostas_da_api_trazem_cabecalhos_de_seguranca(client: TestClient) -> None:
    resposta = client.get("/api/health")

    assert resposta.headers["x-content-type-options"] == "nosniff"
    assert resposta.headers["x-frame-options"] == "DENY"
    assert resposta.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in resposta.headers["permissions-policy"]


def test_resposta_da_api_nao_vai_para_cache(client: TestClient) -> None:
    """Dados de pessoas identificadas não podem ficar em cache (seção 24)."""
    resposta = client.get("/api/health")

    assert resposta.headers["cache-control"] == "no-store"


def test_hsts_so_aparece_em_producao(client: TestClient) -> None:
    """Em desenvolvimento o HSTS travaria o navegador em HTTPS no localhost."""
    resposta = client.get("/api/health")

    assert "strict-transport-security" not in resposta.headers


def test_imagem_assinada_mantem_o_proprio_cache_control(
    client: TestClient, criar_usuario, autenticar
) -> None:
    """A foto pode ser cacheada no navegador de quem tem a URL assinada.

    O middleware aplica ``no-store`` por padrão, mas com ``setdefault``: quem
    já definiu o seu mantém. Sem isso, cada avatar seria rebaixado a cada
    renderização do ranking.
    """
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    envio = enviar_foto(client, cabecalho, imagem_png())
    assert envio.status_code == 201, envio.text

    imagem = client.get(envio.json()["foto_url"])

    assert imagem.status_code == 200
    assert imagem.headers["cache-control"] == "private, max-age=3600"
    assert imagem.headers["x-content-type-options"] == "nosniff"


# --------------------------------------------------------------------------
# Configuração de produção (seção 29)
# --------------------------------------------------------------------------
def test_producao_aceita_configuracao_completa() -> None:
    config = producao()

    assert config.producao is True
    assert config.cookie_secure is True


def test_producao_recusa_a_chave_de_exemplo() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(secret_key=SECRET_KEY_PADRAO)

    assert "SECRET_KEY ainda é a de exemplo" in str(erro.value)


def test_producao_recusa_chave_curta() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(secret_key="curta-demais-para-producao")

    assert "SECRET_KEY tem menos de" in str(erro.value)


def test_producao_recusa_cookie_sem_secure() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(cookie_secure=False)

    assert "COOKIE_SECURE" in str(erro.value)


def test_producao_recusa_cors_curinga() -> None:
    """Curinga com credenciais abriria a API para qualquer site."""
    with pytest.raises(ValidationError) as erro:
        producao(cors_origins=["*"])

    assert "CORS_ORIGINS não pode ser '*'" in str(erro.value)


def test_producao_recusa_cors_vazio() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(cors_origins=[])

    assert "CORS_ORIGINS está vazio" in str(erro.value)


def test_producao_recusa_sqlite() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(database_url="sqlite+pysqlite:///./jornada.sqlite3")

    assert "SQLite" in str(erro.value)


def test_producao_recusa_samesite_none_sem_secure() -> None:
    with pytest.raises(ValidationError) as erro:
        producao(cookie_samesite="none", cookie_secure=False)

    assert "COOKIE_SECURE" in str(erro.value)


def test_desenvolvimento_nao_exige_nada_disso() -> None:
    """Fora de produção, a mesma configuração que seria recusada sobe."""
    config = Settings(
        app_env="development",
        secret_key=SECRET_KEY_PADRAO,
        cookie_secure=False,
        cors_origins=["*"],
        database_url="sqlite+pysqlite:///./jornada.sqlite3",
        _env_file=None,
    )

    assert config.producao is False
    assert config.secret_key == SECRET_KEY_PADRAO


# --------------------------------------------------------------------------
# Leitura de arquivos
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "caminho",
    [
        "../../.env",
        "..\\..\\.env",
        "fotos/../../../etc/passwd",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
    ],
)
def test_caminho_fora_do_armazenamento_e_recusado(caminho: str) -> None:
    """Nenhum caminho relativo escapa da pasta de armazenamento."""
    with pytest.raises(ValueError):
        caminho_absoluto(caminho)


def test_caminho_dentro_do_armazenamento_e_aceito() -> None:
    assert caminho_absoluto("fotos/123.webp").name == "123.webp"
