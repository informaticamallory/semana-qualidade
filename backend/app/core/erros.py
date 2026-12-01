"""Excecoes de dominio com mensagens em portugues."""

from __future__ import annotations

from fastapi import HTTPException, status


class ErroDominio(HTTPException):
    """Base para erros previsiveis de regra de negocio."""

    codigo_http = status.HTTP_400_BAD_REQUEST

    def __init__(self, detalhe: str, codigo_http: int | None = None) -> None:
        super().__init__(status_code=codigo_http or self.codigo_http, detail=detalhe)


class NaoAutenticado(ErroDominio):
    codigo_http = status.HTTP_401_UNAUTHORIZED

    def __init__(self, detalhe: str = "Sessão expirada ou inválida. Faça login novamente.") -> None:
        super().__init__(detalhe)


class SemPermissao(ErroDominio):
    codigo_http = status.HTTP_403_FORBIDDEN

    def __init__(self, detalhe: str = "Você não tem permissão para executar esta ação.") -> None:
        super().__init__(detalhe)


class NaoEncontrado(ErroDominio):
    codigo_http = status.HTTP_404_NOT_FOUND

    def __init__(self, detalhe: str = "Registro não encontrado.") -> None:
        super().__init__(detalhe)


class Conflito(ErroDominio):
    codigo_http = status.HTTP_409_CONFLICT


class ExcessoDeTentativas(ErroDominio):
    codigo_http = status.HTTP_429_TOO_MANY_REQUESTS
