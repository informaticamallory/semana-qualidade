"""Aplicacao FastAPI."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.v1.router import router as router_v1
from app.core.armazenamento import garantir_pastas
from app.core.config import settings
from app.db.session import engine

logger = logging.getLogger("jornada")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Garante o diretorio de uploads (volume persistente em producao)."""
    garantir_pastas()
    yield


app = FastAPI(
    lifespan=lifespan,
    title=f"{settings.app_name} - API",
    version="0.1.0",
    description=(
        "API da Jornada da Qualidade Mallory 2026. "
        "Todas as regras de pontuação e autorização são aplicadas no servidor."
    ),
    docs_url="/api/docs" if not settings.producao else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if not settings.producao else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------
# Cabecalhos de seguranca
# --------------------------------------------------------------------------
# O Nginx ja protege as paginas; estes cabecalhos protegem as respostas da API,
# que saem direto do uvicorn e nao passam por ele.
CABECALHOS_SEGURANCA = {
    # Impede que o navegador adivinhe o tipo e execute um JSON como script.
    "X-Content-Type-Options": "nosniff",
    # A API nao tem pagina para ser enquadrada.
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Nenhum endpoint usa camera, microfone ou localizacao pelo lado do servidor.
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@app.middleware("http")
async def cabecalhos_de_seguranca(request: Request, call_next):
    """Aplica os cabeçalhos de segurança e impede cache de resposta da API.

    Respostas da API carregam dados de pessoas identificadas: nenhuma delas
    pode ficar em cache compartilhado. Quem já define o próprio
    ``Cache-Control`` — imagens assinadas, planilhas — mantém o seu.
    """
    resposta: Response = await call_next(request)

    for nome, valor in CABECALHOS_SEGURANCA.items():
        resposta.headers.setdefault(nome, valor)

    if settings.producao:
        resposta.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )

    if request.url.path.startswith("/api/"):
        resposta.headers.setdefault("Cache-Control", "no-store")

    return resposta


# --------------------------------------------------------------------------
# Tratamento de erros: mensagens em portugues, sem vazar detalhes internos.
# --------------------------------------------------------------------------
@app.exception_handler(RequestValidationError)
def erro_de_validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
    problemas = []
    for erro in exc.errors():
        caminho = ".".join(str(parte) for parte in erro["loc"] if parte not in ("body", "query"))
        problemas.append({"campo": caminho or "formulario", "mensagem": erro["msg"]})
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Verifique os dados informados.", "problemas": problemas},
    )


@app.exception_handler(IntegrityError)
def erro_de_integridade(request: Request, exc: IntegrityError) -> JSONResponse:
    logger.warning("Violacao de integridade em %s: %s", request.url.path, exc.orig)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": "A operação conflita com um registro já existente."},
    )


@app.exception_handler(SQLAlchemyError)
def erro_de_banco(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.exception("Erro de banco em %s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Erro ao acessar os dados. Tente novamente em instantes."},
    )


# --------------------------------------------------------------------------
# Health check
# --------------------------------------------------------------------------
@app.get("/api/health", tags=["Infraestrutura"])
def health(response: Response) -> dict[str, str]:
    """Verifica a aplicacao e a conexao com o banco."""
    try:
        with engine.connect() as conexao:
            conexao.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Health check falhou ao consultar o banco")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degradado", "banco": "indisponivel"}
    return {"status": "ok", "banco": "ok", "ambiente": settings.app_env}


app.include_router(router_v1)
