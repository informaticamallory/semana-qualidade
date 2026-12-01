"""Base de colaboradores do RH na área do Superadmin.

Nenhum destes esquemas leva data de nascimento, CPF ou o código de
conferência: a tela só vê quem está na base e em que situação.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.comum import SchemaBase


class ColaboradorBase(SchemaBase):
    id: int
    matricula: str
    nome_completo: str
    setor: str | None = None
    turno: str | None = None
    ativo: bool
    # Errou a conferência demais e está esperando para tentar de novo.
    bloqueado: bool
    # Já criou a senha: a base não é mais necessária para essa pessoa entrar.
    conta_criada: bool
    carregado_em: datetime
    atualizado_em: datetime


class ResumoBase(BaseModel):
    total: int
    ativos: int
    contas_criadas: int


class PaginaBase(BaseModel):
    itens: list[ColaboradorBase]
    total: int
    pagina: int
    tamanho: int
    resumo: ResumoBase


class ResultadoCarga(BaseModel):
    """O que a carga fez (ou faria, na conferência)."""

    gravado: bool
    lidas: int
    novos: int
    atualizados: int
    desativados: int
    # Setores e turnos criados (ou a criar), como "setor Pintura".
    criados: list[str]


class ConfirmacaoApagar(BaseModel):
    confirmacao: str = Field(description='Digite "APAGAR" para confirmar.')


class BaseApagada(BaseModel):
    removidos: int
