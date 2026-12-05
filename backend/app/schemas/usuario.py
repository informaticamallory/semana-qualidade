"""Schemas de usuarios, setores e turnos."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.core.matricula import canonica
from app.models.enums import PerfilUsuario
from app.schemas.comum import SchemaBase


def _normalizar_matricula(valor: str) -> str:
    """Matricula e texto: zeros a esquerda contam (secao 4).

    So o prefixo "00" do cracha antigo sai ("000174" vira "0174"); ver
    ``app.core.matricula``.
    """
    limpo = valor.strip()
    if not limpo:
        raise ValueError("Informe a matrícula.")
    if not limpo.isalnum():
        raise ValueError("A matrícula deve conter apenas letras e números.")
    return canonica(limpo)


# --------------------------------------------------------------------------
# Setores e turnos
# --------------------------------------------------------------------------
class SetorResumo(SchemaBase):
    id: int
    nome: str
    # Área do ranking (Administrativo, Fábrica…); vazio até o Superadmin ligar.
    area_id: int | None = None


class AreaEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=120)


class AreaDetalhe(SchemaBase):
    id: int
    nome: str
    setores: list[SetorResumo] = []


class AreaDoSetor(BaseModel):
    """Liga o setor a uma área; ``None`` deixa o setor sem área."""

    area_id: int | None = None


class TurnoResumo(SchemaBase):
    id: int
    nome: str


class SetorEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    descricao: str | None = Field(default=None, max_length=255)
    ativo: bool = True


class TurnoEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    descricao: str | None = Field(default=None, max_length=255)
    ativo: bool = True


class SetorDetalhe(SetorResumo):
    descricao: str | None = None
    ativo: bool


class TurnoDetalhe(TurnoResumo):
    descricao: str | None = None
    ativo: bool


# --------------------------------------------------------------------------
# Usuarios
# --------------------------------------------------------------------------
class UsuarioResumo(SchemaBase):
    """Dados minimos, seguros para exibir em listas internas."""

    id: int
    matricula: str
    nome_completo: str
    perfil: PerfilUsuario
    ativo: bool
    foto_url: str | None = None
    setor: SetorResumo | None = None
    turno: TurnoResumo | None = None


class UsuarioDetalhe(UsuarioResumo):
    conta_ativada: bool
    ocultar_foto_ranking: bool
    ultimo_acesso_em: datetime | None = None
    criado_em: datetime
    # Só vale para o participante (``Usuario.avaliador_de_ideias``).
    avalia_ideias: bool = False

    @computed_field  # type: ignore[prop-decorator]
    @property
    def permissoes(self) -> list[str]:
        """Derivadas do perfil (ver app.services.permissoes)."""
        from app.services.permissoes import PERMISSAO_AVALIAR_IDEIAS, permissoes

        lista = permissoes(self.perfil)
        if self.avalia_ideias and self.perfil is PerfilUsuario.COLABORADOR:
            lista.append(PERMISSAO_AVALIAR_IDEIAS)
        return lista

    @computed_field  # type: ignore[prop-decorator]
    @property
    def participa(self) -> bool:
        return self.perfil is PerfilUsuario.COLABORADOR


class UsuarioAtualizacao(BaseModel):
    """Dados cadastrais. Perfil e bloqueio têm rotas próprias e auditadas."""

    model_config = ConfigDict(extra="forbid")

    nome_completo: str | None = Field(default=None, min_length=3, max_length=160)
    setor_id: int | None = None
    turno_id: int | None = None

    @field_validator("nome_completo")
    @classmethod
    def _limpa_nome(cls, valor: str | None) -> str | None:
        return " ".join(valor.split()) if valor is not None else None


class ExclusaoConta(BaseModel):
    """A matrícula da conta, digitada de novo, confirma a exclusão."""

    matricula: str = Field(max_length=32)


class PerfilAlteracao(BaseModel):
    """Novo perfil. ``avalia_ideias`` só vale com ``COLABORADOR``: é o
    "Avaliador de ideias" da tela, que no banco é participante com a marcação.
    """

    perfil: PerfilUsuario
    avalia_ideias: bool = False


class AvaliadorIdeiasAlteracao(BaseModel):
    """Liga ou desliga o avaliador de ideias de um participante."""

    ativo: bool


class PerfilComPermissoes(BaseModel):
    perfil: PerfilUsuario
    permissoes: list[str]


class CodigoAtivacaoGerado(BaseModel):
    """O codigo em claro aparece **apenas** nesta resposta.

    No banco fica somente o hash; nem o administrador consegue recupera-lo
    depois. Para um novo acesso e preciso gerar outro codigo.
    """

    matricula: str
    nome_completo: str
    codigo: str
    expira_em: datetime
    # Colaboradores entram pelo cadastro próprio, sem código; só perfis de
    # gestão precisam dele (ver services.cadastro).
    exige_codigo: bool = True
    aviso: str = (
        "Anote ou entregue este código agora. Ele não poderá ser consultado novamente."
    )
