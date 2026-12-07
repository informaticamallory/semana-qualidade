"""Entrega de arquivos privados por URL assinada."""

from __future__ import annotations

from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from app.api.deps import SessaoDB
from app.core.armazenamento import (
    PASTA_FOTOS,
    PASTA_IDEIAS,
    PASTA_QUESTOES,
    assinatura_valida,
    caminho_absoluto,
)
from app.core.erros import NaoEncontrado, SemPermissao
from app.models.questao import Questao
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario

router = APIRouter(prefix="/arquivos", tags=["Arquivos"])


def _entregar(caminho_relativo: str | None) -> FileResponse:
    if not caminho_relativo:
        raise NaoEncontrado("Arquivo de imagem indisponível.")
    try:
        caminho = caminho_absoluto(caminho_relativo)
    except ValueError as exc:
        raise NaoEncontrado("Arquivo de imagem indisponível.") from exc
    if not caminho.is_file():
        raise NaoEncontrado("Arquivo de imagem indisponível.")
    return FileResponse(
        caminho,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get(f"/{PASTA_FOTOS}/{{usuario_id}}")
def foto_de_perfil(
    usuario_id: int,
    db: SessaoDB,
    exp: Annotated[int, Query(description="Validade da assinatura")],
    sig: Annotated[str, Query(description="Assinatura HMAC")],
) -> FileResponse:
    """Serve a foto de perfil.

    A autorizacao vem da assinatura na URL, nao do cabecalho Authorization:
    a tag <img> do navegador nao envia cabecalhos personalizados. A assinatura
    expira, entao um link vazado nao vale para sempre.
    """
    if not assinatura_valida(PASTA_FOTOS, usuario_id, exp, sig):
        raise SemPermissao("Link de imagem invalido ou expirado.")

    usuario = db.get(Usuario, usuario_id)
    if usuario is None or not usuario.foto_path:
        raise NaoEncontrado("Este colaborador não possui foto.")

    return _entregar(usuario.foto_path)


@router.get(f"/{PASTA_QUESTOES}/{{questao_id}}")
def imagem_de_questao(
    questao_id: int,
    db: SessaoDB,
    exp: Annotated[int, Query(description="Validade da assinatura")],
    sig: Annotated[str, Query(description="Assinatura HMAC")],
) -> FileResponse:
    """Serve a imagem de um desafio.

    A imagem é conteúdo do desafio, não gabarito: as coordenadas dos erros
    continuam no servidor.
    """
    if not assinatura_valida(PASTA_QUESTOES, questao_id, exp, sig):
        raise SemPermissao("Link de imagem inválido ou expirado.")

    questao = db.get(Questao, questao_id)
    if questao is None or not questao.imagem_path:
        raise NaoEncontrado("Esta pergunta não possui imagem.")

    return _entregar(questao.imagem_path)


@router.get(f"/{PASTA_IDEIAS}/{{sugestao_id}}")
def anexo_da_ideia(
    sugestao_id: int,
    db: SessaoDB,
    exp: Annotated[int, Query(description="Validade da assinatura")],
    sig: Annotated[str, Query(description="Assinatura HMAC")],
) -> FileResponse:
    """Serve o anexo de uma ideia (imagem ou PDF, pedido de 07/12/2026).

    O link assinado só sai nas respostas para o autor, a gestão e os
    avaliadores. A imagem abre no navegador; o PDF vem como download, para
    não rodar como página do sistema.
    """
    if not assinatura_valida(PASTA_IDEIAS, sugestao_id, exp, sig):
        raise SemPermissao("Link do anexo inválido ou expirado.")

    sugestao = db.get(Sugestao, sugestao_id)
    if sugestao is None or not sugestao.anexo_path:
        raise NaoEncontrado("Esta ideia não tem anexo.")
    try:
        caminho = caminho_absoluto(sugestao.anexo_path)
    except ValueError as exc:
        raise NaoEncontrado("Anexo indisponível.") from exc
    if not caminho.is_file():
        raise NaoEncontrado("Anexo indisponível.")

    pdf = sugestao.anexo_tipo == "PDF"
    nome = sugestao.anexo_nome or ("anexo.pdf" if pdf else "imagem")
    # A imagem foi reescrita em WebP: o nome baixado acompanha o conteúdo.
    if not pdf:
        nome = f"{PurePath(nome).stem or 'imagem'}.webp"
    return FileResponse(
        caminho,
        media_type="application/pdf" if pdf else "image/webp",
        filename=nome,
        content_disposition_type="attachment" if pdf else "inline",
        headers={"Cache-Control": "private, max-age=3600"},
    )
