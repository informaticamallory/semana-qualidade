"""PNG do passaporte: fontes do pacote SDQ26, com reserva nas do sistema."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image, ImageFont

from app.services import passaporte

DADOS = {
    "nome_completo": "Ana Souza Lima",
    "campanha": "Semana da Qualidade Mallory 2026",
    "matricula": "000123",
    "turno": "1º Turno",
    "setor": "Produção",
    "hashtag": "#SDQ26",
    "total_estacoes": 6,
    "estacoes_concluidas": 2,
    "pontos_confirmados": "171.00",
    "estacoes": [
        {"ordem": 1, "atitude": "PERCEBER", "status": "CONCLUIDA"},
        {"ordem": 2, "atitude": "FAZER", "status": "CONCLUIDA"},
        {"ordem": 3, "atitude": "DECIDIR", "status": "DISPONIVEL"},
        {"ordem": 4, "atitude": "AGIR", "status": "BLOQUEADA"},
        {"ordem": 5, "atitude": "AVALIAR", "status": "BLOQUEADA"},
        {"ordem": 6, "atitude": "MELHORAR", "status": "BLOQUEADA"},
    ],
    "selo": False,
    "_foto_path": None,
}


def _abrir(conteudo: bytes) -> Image.Image:
    imagem = Image.open(io.BytesIO(conteudo))
    imagem.load()
    return imagem


def test_cada_familia_tem_o_arquivo_e_a_licenca() -> None:
    for arquivo, _ in passaporte.FONTES_PACOTE.values():
        caminho = passaporte.PASTA_FONTES / arquivo
        assert caminho.is_file(), arquivo
        # A licença OFL exige que o texto dela acompanhe as fontes.
        assert (caminho.parent / "OFL.txt").is_file(), arquivo


@pytest.mark.parametrize("papel", sorted(passaporte.FONTES_PACOTE))
def test_cada_papel_usa_a_fonte_do_pacote(papel: str) -> None:
    fonte = passaporte._fonte_do_pacote(papel, 32)

    assert isinstance(fonte, ImageFont.FreeTypeFont)
    arquivo, _ = passaporte.FONTES_PACOTE[papel]
    assert Path(fonte.path) == passaporte.PASTA_FONTES / arquivo


def test_peso_das_fontes_variaveis_e_aplicado() -> None:
    # O Space Grotesk vem fino (300) por padrão; o título precisa sair em 700.
    arquivo, _ = passaporte.FONTES_PACOTE["titulo"]
    padrao = ImageFont.truetype(str(passaporte.PASTA_FONTES / arquivo), 40)
    titulo = passaporte._fonte_do_pacote("titulo", 40)
    texto = passaporte._fonte_do_pacote("texto", 40)
    texto_forte = passaporte._fonte_do_pacote("texto_forte", 40)

    assert titulo.getlength("Qualidade") > padrao.getlength("Qualidade")
    assert texto_forte.getlength("Qualidade") > texto.getlength("Qualidade")


def test_gera_png_no_tamanho_do_modelo() -> None:
    imagem = _abrir(passaporte.gerar(DADOS))

    assert imagem.format == "PNG"
    assert imagem.size == (passaporte.LARGURA, passaporte.ALTURA)


def test_sem_as_fontes_do_pacote_usa_as_do_sistema(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(passaporte, "PASTA_FONTES", tmp_path)

    assert passaporte._fonte_do_pacote("titulo", 32) is None
    imagem = _abrir(passaporte.gerar(DADOS))
    assert imagem.size == (passaporte.LARGURA, passaporte.ALTURA)
