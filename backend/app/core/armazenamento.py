"""Armazenamento de arquivos e URLs assinadas para imagens privadas.

As fotos de perfil nao sao servidas como arquivos estaticos. Cada URL carrega
uma assinatura HMAC com prazo de validade, verificada no servidor antes de
entregar o arquivo (secao 25: controle de acesso a imagens privadas).

Por que assinatura e nao o cabecalho Authorization: a tag <img> do navegador
nao envia cabecalhos personalizados. Um nome de arquivo aleatorio tambem nao
resolveria - obscuridade nao e controle de acesso.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

from app.core.config import settings
from app.core.tempo import agora_utc

PASTA_FOTOS = "fotos"
PASTA_QUESTOES = "questoes"
PASTA_CAMPANHAS = "campanhas"
PASTA_IDEIAS = "ideias"

VALIDADE_URL_SEGUNDOS = 3600


def raiz() -> Path:
    return settings.storage_dir


def garantir_pastas() -> None:
    for pasta in (PASTA_FOTOS, PASTA_QUESTOES, PASTA_CAMPANHAS, PASTA_IDEIAS):
        (raiz() / pasta).mkdir(parents=True, exist_ok=True)


def caminho_absoluto(relativo: str) -> Path:
    """Resolve um caminho relativo guardado no banco.

    Levanta ValueError se o resultado escapar do diretorio de armazenamento,
    protegendo contra travessia de diretorio caso o valor seja adulterado.
    """
    base = raiz().resolve()
    destino = (base / relativo).resolve()
    if destino != base and base not in destino.parents:
        raise ValueError("Caminho de arquivo fora do diretorio de armazenamento.")
    return destino


def nome_aleatorio(extensao: str = "webp") -> str:
    return f"{secrets.token_urlsafe(16)}.{extensao.lstrip('.')}"


def remover(relativo: str | None) -> None:
    """Apaga um arquivo do armazenamento, ignorando ausencia."""
    if not relativo:
        return
    try:
        caminho_absoluto(relativo).unlink(missing_ok=True)
    except (ValueError, OSError):
        # Arquivo orfao nao pode derrubar a operacao de negocio em andamento.
        pass


# --------------------------------------------------------------------------
# URLs assinadas
# --------------------------------------------------------------------------
def _assinatura(recurso: str, identificador: int, expira_em: int) -> str:
    mensagem = f"{recurso}:{identificador}:{expira_em}".encode()
    return hmac.new(settings.secret_key.encode(), mensagem, hashlib.sha256).hexdigest()[:32]


def url_assinada(recurso: str, identificador: int, versao: str | None = None) -> str:
    """Monta a URL relativa de um arquivo privado.

    ``versao`` entra apenas como quebra de cache: muda a cada upload, porque o
    nome do arquivo e sorteado. Nao faz parte da assinatura.
    """
    expira_em = int(agora_utc().timestamp()) + VALIDADE_URL_SEGUNDOS
    assinatura = _assinatura(recurso, identificador, expira_em)
    url = f"/api/v1/arquivos/{recurso}/{identificador}?exp={expira_em}&sig={assinatura}"
    if versao:
        url = f"{url}&v={versao}"
    return url


def assinatura_valida(recurso: str, identificador: int, expira_em: int, assinatura: str) -> bool:
    if expira_em < int(agora_utc().timestamp()):
        return False
    return hmac.compare_digest(_assinatura(recurso, identificador, expira_em), assinatura)


def url_foto(usuario_id: int, foto_path: str | None) -> str | None:
    """URL assinada da foto de perfil, ou None se o usuario nao tem foto."""
    if not foto_path:
        return None
    versao = Path(foto_path).stem[:8]
    return url_assinada(PASTA_FOTOS, usuario_id, versao)


def url_imagem_questao(questao_id: int, imagem_path: str | None) -> str | None:
    """URL assinada da imagem de um desafio."""
    if not imagem_path:
        return None
    versao = Path(imagem_path).stem[:8]
    return url_assinada(PASTA_QUESTOES, questao_id, versao)


def url_anexo_ideia(sugestao_id: int, anexo_path: str | None) -> str | None:
    """URL assinada do anexo de uma ideia (só vai para quem pode ver a ideia)."""
    if not anexo_path:
        return None
    versao = Path(anexo_path).stem[:8]
    return url_assinada(PASTA_IDEIAS, sugestao_id, versao)
