"""Schemas de autenticacao e primeiro acesso."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.seguranca import validar_forca_senha
from app.schemas.usuario import UsuarioDetalhe, _normalizar_matricula


def _valida_senha(valor: str) -> str:
    problemas = validar_forca_senha(valor)
    if problemas:
        raise ValueError(" ".join(problemas))
    return valor


class LoginEntrada(BaseModel):
    matricula: str
    senha: str = Field(min_length=1, max_length=128)

    _valida_matricula = field_validator("matricula")(_normalizar_matricula)


class TokenSaida(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expira_em_segundos: int
    usuario: UsuarioDetalhe


class AtivacaoVerificarEntrada(BaseModel):
    matricula: str
    codigo: str = Field(min_length=4, max_length=32)

    _valida_matricula = field_validator("matricula")(_normalizar_matricula)


class AtivacaoDadosSaida(BaseModel):
    """Dados mostrados para o colaborador conferir antes de criar a senha."""

    matricula: str
    nome_completo: str
    setor: str | None = None
    turno: str | None = None


class AtivacaoConcluirEntrada(BaseModel):
    matricula: str
    codigo: str = Field(min_length=4, max_length=32)
    senha: str
    confirmacao_senha: str

    _valida_matricula = field_validator("matricula")(_normalizar_matricula)
    _valida_senha = field_validator("senha")(_valida_senha)

    @model_validator(mode="after")
    def _senhas_conferem(self) -> AtivacaoConcluirEntrada:
        if self.senha != self.confirmacao_senha:
            raise ValueError("A confirmação não confere com a senha informada.")
        return self


def _valida_nome(valor: str) -> str:
    limpo = " ".join(valor.split())
    if len(limpo) < 3:
        raise ValueError("Informe seu nome completo.")
    return limpo


class OpcaoCadastro(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str


class OpcoesCadastro(BaseModel):
    """O que a tela pública de cadastro precisa listar: só id e nome."""

    setores: list[OpcaoCadastro]
    turnos: list[OpcaoCadastro]


class IdentificacaoEntrada(BaseModel):
    """Primeira tela: dados conferidos com a base do RH, nunca gravados."""

    model_config = ConfigDict(extra="forbid")

    matricula: str = Field(max_length=32)
    data_nascimento: date
    cpf_inicio: str = Field(pattern=r"^\d{5}$")

    _valida_matricula = field_validator("matricula")(_normalizar_matricula)

    @field_validator("data_nascimento")
    @classmethod
    def _data_possivel(cls, valor: date) -> date:
        if not date(1900, 1, 1) <= valor <= date.today():
            raise ValueError("Informe uma data de nascimento válida.")
        return valor


class DadosParaConferir(BaseModel):
    """O que a pessoa confere antes de criar a senha (vem da base do RH)."""

    matricula: str
    nome_completo: str
    setor: str | None = None
    turno: OpcaoCadastro | None = None


class IdentificacaoSaida(BaseModel):
    """Qual segunda tela mostrar.

    Dados do cadastro só vêm quando a pessoa precisa criar a senha, e só
    depois de os dados do RH conferirem.
    """

    etapa: Literal["CRIAR_SENHA", "INFORMAR_SENHA"]
    exige_codigo: bool = False
    ficha: str | None = None
    dados: DadosParaConferir | None = None


class CadastroEntrada(BaseModel):
    """Segunda tela: a pessoa confere os dados e confirma.

    Participante: a senha inicial é o início do CPF, como no sistema de
    sorteios. A tela reenvia a data e o CPF da primeira tela, e o servidor
    confere de novo com a base antes de gravar — o navegador não escolhe a
    senha. Cadastro de gestão sem senha continua com código e senha própria.
    """

    model_config = ConfigDict(extra="forbid")

    ficha: str = Field(min_length=10, max_length=2000)
    # Só vale quando a base do RH não traz o turno da pessoa.
    turno_id: int | None = None
    data_nascimento: date | None = None
    cpf_inicio: str | None = Field(default=None, pattern=r"^\d{5}$")
    # Só cadastros de gestão sem senha usam estes três (ver services.cadastro).
    senha: str | None = None
    confirmacao_senha: str | None = None
    codigo: str | None = Field(default=None, max_length=32)

    @field_validator("senha")
    @classmethod
    def _senha_forte(cls, valor: str | None) -> str | None:
        return None if valor is None else _valida_senha(valor)

    @model_validator(mode="after")
    def _senhas_conferem(self) -> CadastroEntrada:
        if self.senha is not None and self.senha != self.confirmacao_senha:
            raise ValueError("A confirmação não confere com a senha informada.")
        return self


class AlterarSenhaEntrada(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=128)
    senha_nova: str
    confirmacao_senha: str

    _valida_senha = field_validator("senha_nova")(_valida_senha)

    @model_validator(mode="after")
    def _senhas_conferem(self) -> AlterarSenhaEntrada:
        if self.senha_nova != self.confirmacao_senha:
            raise ValueError("A confirmação não confere com a nova senha.")
        if self.senha_nova == self.senha_atual:
            raise ValueError("A nova senha deve ser diferente da atual.")
        return self
