"""Schemas da área Meu Perfil."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.schemas.usuario import UsuarioDetalhe


class PerfilAtualizacao(BaseModel):
    """Campos que o próprio colaborador pode alterar.

    A matrícula não entra: ela identifica o cadastro e só muda por via
    administrativa (seção 5.2). Setor e turno também ficam de fora — mudanças
    de lotação seguem as permissões administrativas.
    """

    nome_completo: str | None = Field(default=None, min_length=3, max_length=160)
    ocultar_foto_ranking: bool | None = None

    @field_validator("nome_completo")
    @classmethod
    def _limpa_nome(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return " ".join(valor.split())


class PerfilSaida(UsuarioDetalhe):
    """Perfil do usuário autenticado.

    Os campos de jornada entram nas etapas seguintes; por enquanto vêm nulos
    para que o contrato da API não mude depois.
    """

    campanha_atual: str | None = None
    pontuacao_total: float | None = None
    posicao_ranking: int | None = None
    estacoes_concluidas: int | None = None
    total_estacoes: int | None = None
    medalhas: int | None = None


class FotoSaida(BaseModel):
    foto_url: str | None
    mensagem: str
