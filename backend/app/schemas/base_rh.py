"""Base de colaboradores do RH na área do Superadmin.

Nenhum destes esquemas leva data de nascimento, CPF ou o código de
conferência: a tela só vê quem está na base e em que situação.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.comum import SchemaBase
from app.schemas.usuario import _normalizar_matricula


class ColaboradorBase(SchemaBase):
    id: int
    matricula: str
    nome_completo: str
    setor: str | None = None
    turno: str | None = None
    # Para a tela de edição já abrir com o setor e o turno atuais.
    setor_id: int | None = None
    turno_id: int | None = None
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


class EdicaoBase(BaseModel):
    """Correção de uma pessoa da base. Só vai o que mudou.

    A matrícula segue a mesma regra do resto do sistema (sem o "00" do
    crachá antigo) e, se a pessoa já tem conta, muda nela também. Data de
    nascimento e CPF vêm juntos, porque o código de conferência é calculado
    dos dois; eles não são gravados nem devolvidos.
    """

    model_config = ConfigDict(extra="forbid")

    matricula: str | None = Field(default=None, max_length=32)
    nome_completo: str | None = Field(default=None, min_length=3, max_length=160)
    setor_id: int | None = None
    turno_id: int | None = None
    data_nascimento: date | None = None
    cpf_inicio: str | None = Field(default=None, pattern=r"^\d{5}$")

    @field_validator("matricula")
    @classmethod
    def _valida_matricula(cls, valor: str | None) -> str | None:
        return _normalizar_matricula(valor) if valor is not None else None

    @field_validator("nome_completo")
    @classmethod
    def _limpa_nome(cls, valor: str | None) -> str | None:
        return " ".join(valor.split()) if valor is not None else None

    @field_validator("data_nascimento")
    @classmethod
    def _data_possivel(cls, valor: date | None) -> date | None:
        if valor is not None and not date(1900, 1, 1) <= valor <= date.today():
            raise ValueError("Data de nascimento fora do intervalo possível.")
        return valor

    @model_validator(mode="after")
    def _conferencia_completa(self) -> EdicaoBase:
        if (self.data_nascimento is None) != (self.cpf_inicio is None):
            raise ValueError("Informe a data de nascimento e o início do CPF juntos.")
        return self


class ConfirmacaoApagar(BaseModel):
    confirmacao: str = Field(description='Digite "APAGAR" para confirmar.')


class BaseApagada(BaseModel):
    removidos: int
