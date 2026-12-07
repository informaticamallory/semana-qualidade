"""Anexo da ideia: uma imagem ou um PDF, opcional (pedido de 07/12/2026).

Regras:

* um anexo por ideia, de até 10 MB, enviado pelo próprio autor logo depois
  da ideia; trocar é possível enquanto a ideia não foi avaliada;
* nada do navegador é confiável: o tipo é conferido pelo conteúdo, não pela
  extensão. Imagem (JPG, PNG ou WebP) é aberta pelo Pillow e reescrita em
  WebP, o que descarta metadados como a localização da foto; PDF precisa
  começar com a assinatura ``%PDF-`` e é guardado como veio;
* o arquivo não é público: o link é assinado e expira
  (``armazenamento.url_anexo_ideia``) e só aparece para quem pode ver a
  ideia — o autor, a gestão e os avaliadores. O PDF sai como download, para
  não ser aberto como página do sistema.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.core.armazenamento import PASTA_IDEIAS, caminho_absoluto, nome_aleatorio, remover
from app.core.erros import Conflito, ErroDominio
from app.models.sugestao import Sugestao
from app.services.imagens import ImagemInvalida, processar_imagem_anexo

LIMITE_MB = 10
LIMITE_BYTES = LIMITE_MB * 1024 * 1024

IMAGEM = "IMAGEM"
PDF = "PDF"
EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
EXTENSOES_ACEITAS = EXTENSOES_IMAGEM | {".pdf"}


class AnexoInvalido(ErroDominio):
    """Arquivo recusado por tipo, tamanho ou conteúdo."""


def _nome_para_exibir(nome: str | None, tipo: str) -> str:
    """Só o nome do arquivo, sem pastas nem caracteres de controle."""
    base = Path((nome or "").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    if not base:
        base = "anexo.pdf" if tipo == PDF else "imagem.webp"
    return base[:160]


def _eh_pdf(dados: bytes) -> bool:
    # A especificação admite lixo antes da assinatura; os leitores procuram
    # nos primeiros 1024 bytes.
    return b"%PDF-" in dados[:1024]


def anexar(sugestao: Sugestao, dados: bytes, nome_arquivo: str | None) -> str | None:
    """Grava o anexo na ideia. Devolve o caminho do anexo anterior, se havia.

    Quem chama apaga o anterior depois do commit (``remover``), para que uma
    falha no banco não deixe a ideia apontando para um arquivo apagado.
    """
    if sugestao.avaliado_em is not None:
        raise Conflito("A ideia já foi avaliada: o anexo não muda mais.")
    if not dados:
        raise AnexoInvalido("Nenhum arquivo foi enviado.")
    if len(dados) > LIMITE_BYTES:
        raise AnexoInvalido(f"O arquivo passa de {LIMITE_MB} MB. Envie um arquivo menor.")

    extensao = Path(nome_arquivo or "").suffix.lower()
    if extensao and extensao not in EXTENSOES_ACEITAS:
        raise AnexoInvalido("Envie uma imagem (JPG, PNG ou WebP) ou um PDF.")

    if _eh_pdf(dados):
        if extensao and extensao != ".pdf":
            raise AnexoInvalido("O conteúdo do arquivo não confere com a extensão.")
        tipo, gravado, sufixo = PDF, dados, "pdf"
    else:
        if extensao == ".pdf":
            raise AnexoInvalido("O arquivo não é um PDF válido.")
        try:
            gravado = processar_imagem_anexo(dados)
        except ImagemInvalida as exc:
            raise AnexoInvalido(
                "O arquivo não é uma imagem válida nem um PDF. "
                "Envie JPG, PNG, WebP ou PDF."
            ) from exc
        tipo, sufixo = IMAGEM, "webp"

    relativo = f"{PASTA_IDEIAS}/{sugestao.id}/{nome_aleatorio(sufixo)}"
    destino = caminho_absoluto(relativo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(gravado)

    anterior = sugestao.anexo_path
    sugestao.anexo_path = relativo
    sugestao.anexo_nome = _nome_para_exibir(nome_arquivo, tipo)
    sugestao.anexo_tipo = tipo
    sugestao.anexo_tamanho = len(gravado)
    return anterior


def apagar_arquivo(caminho: str | None) -> None:
    """Apaga o arquivo do anexo (depois do commit)."""
    remover(caminho)
