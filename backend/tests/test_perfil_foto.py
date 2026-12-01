"""Meu Perfil: edição de dados, foto e controle de acesso às imagens."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.armazenamento import caminho_absoluto
from app.models import PerfilUsuario, Usuario
from app.services.imagens import ImagemInvalida, processar_foto_perfil


def imagem_png(largura: int = 600, altura: int = 400, cor: str = "navy") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), cor).save(buffer, format="PNG")
    return buffer.getvalue()


def enviar_foto(client: TestClient, cabecalho: dict[str, str], dados: bytes, nome="foto.png"):
    return client.put(
        "/api/v1/perfil/foto",
        headers=cabecalho,
        files={"arquivo": (nome, dados, "image/png")},
    )


# --------------------------------------------------------------------------
# Processamento da imagem
# --------------------------------------------------------------------------
def test_foto_e_normalizada_para_quadrado_webp() -> None:
    processada = processar_foto_perfil(imagem_png(900, 300))

    resultado = Image.open(io.BytesIO(processada))
    assert resultado.format == "WEBP"
    assert resultado.size == (400, 400)


def test_metadados_exif_sao_descartados() -> None:
    original = Image.new("RGB", (500, 500), "teal")
    buffer = io.BytesIO()
    exif = original.getexif()
    exif[0x010E] = "comentario sensivel"  # ImageDescription
    original.save(buffer, format="JPEG", exif=exif)

    processada = processar_foto_perfil(buffer.getvalue(), "foto.jpg")

    assert dict(Image.open(io.BytesIO(processada)).getexif()) == {}


def test_arquivo_que_nao_e_imagem_e_recusado() -> None:
    with pytest.raises(ImagemInvalida):
        processar_foto_perfil(b"GIF89a isto nao e uma imagem de verdade")


def test_extensao_mentirosa_nao_engana_o_servidor() -> None:
    """Content-Type e extensao sao do cliente; o conteudo e decodificado."""
    with pytest.raises(ImagemInvalida):
        processar_foto_perfil(b"%PDF-1.7 conteudo de pdf", "retrato.png")


def test_imagem_pequena_demais_e_recusada() -> None:
    with pytest.raises(ImagemInvalida):
        processar_foto_perfil(imagem_png(32, 32))


def test_arquivo_grande_demais_e_recusado() -> None:
    with pytest.raises(ImagemInvalida):
        processar_foto_perfil(b"x" * (9 * 1024 * 1024))


def test_arquivo_vazio_e_recusado() -> None:
    with pytest.raises(ImagemInvalida):
        processar_foto_perfil(b"")


# --------------------------------------------------------------------------
# Fluxo pela API
# --------------------------------------------------------------------------
def test_perfil_comeca_sem_foto(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    resposta = client.get("/api/v1/perfil", headers=cabecalho)

    assert resposta.status_code == 200
    assert resposta.json()["foto_url"] is None


def test_enviar_e_depois_baixar_a_foto(
    client: TestClient, criar_usuario, autenticar, db
) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    envio = enviar_foto(client, cabecalho, imagem_png())
    assert envio.status_code == 201

    url = envio.json()["foto_url"]
    assert url and url.startswith("/api/v1/arquivos/fotos/")

    download = client.get(url)
    assert download.status_code == 200
    assert download.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(download.content)).size == (400, 400)

    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="000123").one().foto_path is not None


def test_url_da_foto_sem_assinatura_e_recusada(
    client: TestClient, criar_usuario, autenticar
) -> None:
    usuario = criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")
    enviar_foto(client, cabecalho, imagem_png())

    assert client.get(f"/api/v1/arquivos/fotos/{usuario.id}").status_code == 422


def test_url_da_foto_com_assinatura_adulterada_e_recusada(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")
    url = enviar_foto(client, cabecalho, imagem_png()).json()["foto_url"]

    adulterada = url.replace("sig=", "sig=0")
    assert client.get(adulterada).status_code == 403


def test_assinatura_de_um_usuario_nao_serve_para_outro(
    client: TestClient, criar_usuario, autenticar
) -> None:
    """A assinatura cobre o identificador, entao trocar o id invalida o link."""
    criar_usuario(matricula="000123")
    outro = criar_usuario(matricula="000456")
    cabecalho = autenticar("000123")
    url = enviar_foto(client, cabecalho, imagem_png()).json()["foto_url"]

    trocada = url.split("?")[0].rsplit("/", 1)[0] + f"/{outro.id}?" + url.split("?")[1]
    assert client.get(trocada).status_code == 403


def test_url_expirada_e_recusada(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")
    url = enviar_foto(client, cabecalho, imagem_png()).json()["foto_url"]

    exp_atual = url.split("exp=")[1].split("&")[0]
    expirada = url.replace(f"exp={exp_atual}", "exp=1000000000")
    assert client.get(expirada).status_code == 403


def test_substituir_a_foto_apaga_o_arquivo_anterior(
    client: TestClient, criar_usuario, autenticar, db
) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    enviar_foto(client, cabecalho, imagem_png(cor="navy"))
    db.expire_all()
    primeiro = db.query(Usuario).filter_by(matricula="000123").one().foto_path

    enviar_foto(client, cabecalho, imagem_png(cor="crimson"))
    db.expire_all()
    segundo = db.query(Usuario).filter_by(matricula="000123").one().foto_path

    assert primeiro != segundo
    assert not caminho_absoluto(primeiro).exists()
    assert caminho_absoluto(segundo).exists()


def test_remover_foto_volta_ao_avatar_padrao(
    client: TestClient, criar_usuario, autenticar, db
) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")
    enviar_foto(client, cabecalho, imagem_png())

    db.expire_all()
    caminho = db.query(Usuario).filter_by(matricula="000123").one().foto_path

    remocao = client.delete("/api/v1/perfil/foto", headers=cabecalho)
    assert remocao.status_code == 200

    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="000123").one().foto_path is None
    assert not caminho_absoluto(caminho).exists()
    assert client.get("/api/v1/perfil", headers=cabecalho).json()["foto_url"] is None


def test_foto_exige_autenticacao(client: TestClient) -> None:
    assert enviar_foto(client, {}, imagem_png()).status_code == 401


# --------------------------------------------------------------------------
# Edição de dados
# --------------------------------------------------------------------------
def test_colaborador_altera_o_proprio_nome(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="000123", nome="Ana Souza")
    cabecalho = autenticar("000123")

    resposta = client.patch(
        "/api/v1/perfil", headers=cabecalho, json={"nome_completo": "  Ana  Souza Lima "}
    )

    assert resposta.status_code == 200
    assert resposta.json()["nome_completo"] == "Ana Souza Lima"


def test_matricula_nao_pode_ser_alterada_pelo_colaborador(
    client: TestClient, criar_usuario, autenticar, db
) -> None:
    """Secao 5.2: a matricula identifica o cadastro e e ignorada aqui."""
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    resposta = client.patch(
        "/api/v1/perfil", headers=cabecalho, json={"matricula": "999999"}
    )

    assert resposta.status_code == 200
    assert resposta.json()["matricula"] == "000123"
    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="000123").one_or_none() is not None


def test_colaborador_nao_eleva_o_proprio_perfil(
    client: TestClient, criar_usuario, autenticar, db
) -> None:
    criar_usuario(matricula="000123", perfil=PerfilUsuario.COLABORADOR)
    cabecalho = autenticar("000123")

    resposta = client.patch("/api/v1/perfil", headers=cabecalho, json={"perfil": "ADMIN"})

    assert resposta.status_code == 200
    assert resposta.json()["perfil"] == "COLABORADOR"
    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="000123").one().perfil is PerfilUsuario.COLABORADOR


def test_colaborador_nao_troca_o_proprio_setor(
    client: TestClient, criar_usuario, criar_setor, autenticar, db
) -> None:
    """Mudanca de lotacao segue as permissoes administrativas (secao 5.2)."""
    setor = criar_setor("Produção")
    outro = criar_setor("Qualidade")
    criar_usuario(matricula="000123", setor_id=setor.id)
    cabecalho = autenticar("000123")

    client.patch("/api/v1/perfil", headers=cabecalho, json={"setor_id": outro.id})

    db.expire_all()
    assert db.query(Usuario).filter_by(matricula="000123").one().setor_id == setor.id


def test_ocultar_foto_do_ranking(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    resposta = client.patch(
        "/api/v1/perfil", headers=cabecalho, json={"ocultar_foto_ranking": True}
    )

    assert resposta.status_code == 200
    assert resposta.json()["ocultar_foto_ranking"] is True
