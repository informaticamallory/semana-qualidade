"""Validação e otimização de imagens enviadas pelos usuários.

Nada do que chega do navegador é confiável: o conteúdo é decodificado pelo
Pillow, não apenas conferido pela extensão ou pelo Content-Type. A imagem é
sempre reescrita em WebP, o que também descarta metadados EXIF — inclusive
coordenadas de GPS, que não têm razão para entrar no sistema (LGPD, seção 25).
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.armazenamento import caminho_absoluto, nome_aleatorio
from app.core.config import settings
from app.core.erros import ErroDominio

FORMATOS_ACEITOS = {"JPEG", "PNG", "WEBP"}
EXTENSOES_ACEITAS = {".jpg", ".jpeg", ".png", ".webp"}

LADO_FOTO_PERFIL = 400
QUALIDADE_WEBP = 82

# Limite de pixels antes da decodificação, contra "decompression bombs":
# um PNG de poucos KB pode declarar dimensões gigantescas.
MAX_PIXELS = 50_000_000


class ImagemInvalida(ErroDominio):
    """Arquivo recusado por formato, tamanho ou conteúdo."""


def _abrir_com_seguranca(dados: bytes) -> Image.Image:
    try:
        verificador = Image.open(io.BytesIO(dados))
        verificador.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImagemInvalida(
            "O arquivo enviado não é uma imagem válida. Use JPG, PNG ou WebP."
        ) from exc

    if verificador.format not in FORMATOS_ACEITOS:
        raise ImagemInvalida(
            f"Formato {verificador.format or 'desconhecido'} não aceito. Use JPG, PNG ou WebP."
        )

    largura, altura = verificador.size
    if largura * altura > MAX_PIXELS:
        raise ImagemInvalida("A imagem tem dimensões grandes demais para ser processada.")
    if largura < 64 or altura < 64:
        raise ImagemInvalida("A imagem é pequena demais. O mínimo é 64 x 64 pixels.")

    # verify() consome o arquivo; é preciso reabrir para de fato usar a imagem.
    return Image.open(io.BytesIO(dados))


def validar_tamanho(dados: bytes) -> None:
    if not dados:
        raise ImagemInvalida("Nenhum arquivo foi enviado.")
    if len(dados) > settings.max_upload_bytes:
        raise ImagemInvalida(
            f"O arquivo excede o limite de {settings.max_upload_mb} MB."
        )


def validar_extensao(nome_arquivo: str | None) -> None:
    if not nome_arquivo:
        return
    extensao = Path(nome_arquivo).suffix.lower()
    if extensao and extensao not in EXTENSOES_ACEITAS:
        raise ImagemInvalida("Extensão não aceita. Use JPG, PNG ou WebP.")


def processar_foto_perfil(dados: bytes, nome_arquivo: str | None = None) -> bytes:
    """Devolve a foto normalizada: quadrada, 400 x 400, WebP, sem metadados."""
    validar_tamanho(dados)
    validar_extensao(nome_arquivo)

    imagem = _abrir_com_seguranca(dados)

    # Respeita a orientação da câmera antes de recortar, senão a foto sai deitada.
    imagem = ImageOps.exif_transpose(imagem)
    imagem = imagem.convert("RGB")

    # O recorte também acontece no navegador; aqui é garantia, não conveniência.
    imagem = ImageOps.fit(
        imagem,
        (LADO_FOTO_PERFIL, LADO_FOTO_PERFIL),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    saida = io.BytesIO()
    imagem.save(saida, format="WEBP", quality=QUALIDADE_WEBP, method=4)
    return saida.getvalue()


LARGURA_MAX_QUESTAO = 1600


def processar_imagem_questao(dados: bytes, nome_arquivo: str | None = None) -> bytes:
    """Normaliza a imagem de um desafio.

    Ao contrário da foto de perfil, aqui a proporção é preservada: recortar
    alteraria o enquadramento sobre o qual o gestor marcou os pontos de
    atenção. Só há redução quando a imagem é maior que o necessário.
    """
    validar_tamanho(dados)
    validar_extensao(nome_arquivo)

    imagem = _abrir_com_seguranca(dados)
    imagem = ImageOps.exif_transpose(imagem)
    imagem = imagem.convert("RGB")

    if imagem.width > LARGURA_MAX_QUESTAO:
        altura = round(imagem.height * LARGURA_MAX_QUESTAO / imagem.width)
        imagem = imagem.resize(
            (LARGURA_MAX_QUESTAO, altura), resample=Image.Resampling.LANCZOS
        )

    saida = io.BytesIO()
    imagem.save(saida, format="WEBP", quality=QUALIDADE_WEBP, method=4)
    return saida.getvalue()


LARGURA_MAX_ANEXO = 2400


def processar_imagem_anexo(dados: bytes) -> bytes:
    """Imagem anexada a uma ideia: proporção mantida, WebP, sem metadados.

    O tamanho do envio é conferido por quem chama (o anexo tem limite
    próprio, services.anexos_ideia). Reescrever em WebP descarta o EXIF,
    inclusive a localização da foto (LGPD, seção 25).
    """
    imagem = _abrir_com_seguranca(dados)
    imagem = ImageOps.exif_transpose(imagem)
    imagem = imagem.convert("RGB")
    if imagem.width > LARGURA_MAX_ANEXO:
        altura = round(imagem.height * LARGURA_MAX_ANEXO / imagem.width)
        imagem = imagem.resize((LARGURA_MAX_ANEXO, altura), resample=Image.Resampling.LANCZOS)
    saida = io.BytesIO()
    imagem.save(saida, format="WEBP", quality=QUALIDADE_WEBP, method=4)
    return saida.getvalue()


def salvar_imagem_questao(questao_id: int, dados: bytes, nome_arquivo: str | None = None) -> str:
    """Processa e grava a imagem do desafio. Devolve o caminho relativo."""
    processada = processar_imagem_questao(dados, nome_arquivo)

    relativo = f"questoes/{questao_id}/{nome_aleatorio('webp')}"
    destino = caminho_absoluto(relativo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(processada)
    return relativo


def salvar_foto_perfil(usuario_id: int, dados: bytes, nome_arquivo: str | None = None) -> str:
    """Processa e grava a foto. Devolve o caminho relativo a gravar no banco."""
    processada = processar_foto_perfil(dados, nome_arquivo)

    relativo = f"fotos/{usuario_id}/{nome_aleatorio('webp')}"
    destino = caminho_absoluto(relativo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(processada)
    return relativo
