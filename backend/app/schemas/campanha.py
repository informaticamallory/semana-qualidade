"""Schemas de campanhas, estações e calendário de desafios."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.tempo import FUSO_LOCAL
from app.models.enums import (
    AtitudeEstacao,
    PoliticaAtraso,
    StatusCampanha,
    StatusEstacao,
)
from app.schemas.comum import SchemaBase
from app.schemas.usuario import UsuarioResumo
from app.services.calendario import SituacaoDesafio

COR_HEX = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"


def para_utc(valor: datetime | None) -> datetime | None:
    """Converte a data/hora informada pelo gestor para UTC.

    Um valor sem fuso é interpretado como horário de São Paulo: é o que o
    campo ``datetime-local`` do navegador envia, e é o que o gestor quis dizer
    ao digitar "08:00".
    """
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=FUSO_LOCAL).astimezone(UTC)
    return valor.astimezone(UTC)


# --------------------------------------------------------------------------
# Campanha
# --------------------------------------------------------------------------
class CampanhaBase(BaseModel):
    nome: str = Field(min_length=3, max_length=160)
    tema: str | None = Field(default=None, max_length=255)
    subtitulo: str | None = Field(default=None, max_length=255)
    hashtag: str | None = Field(default=None, max_length=60)
    descricao: str | None = None
    mensagem_inicial: str | None = None
    mensagem_final: str | None = None
    curiosidade_encerramento: str | None = Field(default=None, max_length=600)
    curiosidade_aquecimento: str | None = Field(default=None, max_length=600)
    cor_primaria: str = Field(default="#192744", pattern=COR_HEX)
    cor_secundaria: str = Field(default="#FE8F33", pattern=COR_HEX)
    cor_destaque: str = Field(default="#FCCB30", pattern=COR_HEX)
    politica_atraso: PoliticaAtraso = PoliticaAtraso.DIVISOR_DIAS_MAIS_UM
    permite_resposta_atrasada: bool = True
    pontuacao_maxima_sugestao: Decimal = Field(default=Decimal("100.00"), ge=0, le=100000)
    sugestoes_ate: date | None = None
    permite_revisao: bool = True
    ranking_por_setor: bool = True
    ranking_por_turno: bool = True
    exibe_setor_no_ranking: bool = True
    telao_publico: bool = False
    premiacao_habilitada: bool = False
    posicoes_podio: int = Field(default=3, ge=1, le=50)


class CampanhaCriacao(CampanhaBase):
    data_inicio: date
    data_fim: date

    @model_validator(mode="after")
    def _periodo_coerente(self) -> CampanhaCriacao:
        if self.data_fim < self.data_inicio:
            raise ValueError("A data de encerramento não pode ser anterior à de início.")
        return self


class CampanhaAtualizacao(BaseModel):
    """Todos os campos são opcionais: só o que vier é alterado."""

    nome: str | None = Field(default=None, min_length=3, max_length=160)
    tema: str | None = Field(default=None, max_length=255)
    subtitulo: str | None = Field(default=None, max_length=255)
    hashtag: str | None = Field(default=None, max_length=60)
    descricao: str | None = None
    mensagem_inicial: str | None = None
    mensagem_final: str | None = None
    curiosidade_encerramento: str | None = Field(default=None, max_length=600)
    curiosidade_aquecimento: str | None = Field(default=None, max_length=600)
    data_inicio: date | None = None
    data_fim: date | None = None
    cor_primaria: str | None = Field(default=None, pattern=COR_HEX)
    cor_secundaria: str | None = Field(default=None, pattern=COR_HEX)
    cor_destaque: str | None = Field(default=None, pattern=COR_HEX)
    politica_atraso: PoliticaAtraso | None = None
    permite_resposta_atrasada: bool | None = None
    pontuacao_maxima_sugestao: Decimal | None = Field(default=None, ge=0, le=100000)
    sugestoes_ate: date | None = None
    permite_revisao: bool | None = None
    ranking_por_setor: bool | None = None
    ranking_por_turno: bool | None = None
    exibe_setor_no_ranking: bool | None = None
    telao_publico: bool | None = None
    premiacao_habilitada: bool | None = None
    posicoes_podio: int | None = Field(default=None, ge=1, le=50)


class CampanhaResumo(SchemaBase):
    id: int
    nome: str
    tema: str | None = None
    hashtag: str | None = None
    status: StatusCampanha
    data_inicio: date
    data_fim: date
    homologada: bool
    cor_primaria: str
    cor_secundaria: str
    # Campanha de teste: só a gestão joga (services.campanha_teste).
    eh_teste: bool = False
    campanha_origem_id: int | None = None


class CampanhaDetalhe(CampanhaResumo):
    subtitulo: str | None = None
    descricao: str | None = None
    mensagem_inicial: str | None = None
    mensagem_final: str | None = None
    curiosidade_encerramento: str | None = None
    # O que aparece quando o campo acima está em branco.
    curiosidade_encerramento_sugerida: str = ""
    curiosidade_aquecimento: str | None = None
    cor_destaque: str
    politica_atraso: PoliticaAtraso
    permite_resposta_atrasada: bool
    pontuacao_maxima_sugestao: Decimal
    sugestoes_ate: date | None = None
    permite_revisao: bool = True
    ranking_por_setor: bool
    ranking_por_turno: bool
    exibe_setor_no_ranking: bool
    telao_publico: bool
    premiacao_habilitada: bool
    posicoes_podio: int
    logo_path: str | None = None
    homologada_em: datetime | None = None
    criado_em: datetime
    total_estacoes: int = 0
    total_inscritos: int = 0


class ExclusaoCampanha(BaseModel):
    pode_excluir: bool
    motivo: str | None = None
    participacao: dict[str, int] = Field(default_factory=dict)


class GestorVinculado(SchemaBase):
    usuario: UsuarioResumo
    responsavel: bool


class VincularGestorEntrada(BaseModel):
    usuario_id: int
    responsavel: bool = False


# --------------------------------------------------------------------------
# Validação para publicação
# --------------------------------------------------------------------------
class PendenciaSaida(BaseModel):
    campo: str
    mensagem: str


class ProntidaoCampanha(BaseModel):
    pronta: bool
    pendencias: list[PendenciaSaida]


# --------------------------------------------------------------------------
# Estações
# --------------------------------------------------------------------------
class EstacaoEntrada(BaseModel):
    nome: str = Field(min_length=3, max_length=160)
    atitude: AtitudeEstacao
    descricao: str | None = None
    mensagem_educativa: str | None = None
    curiosidade: str | None = Field(default=None, max_length=600)
    icone: str | None = Field(default=None, max_length=60)
    ativa: bool = True
    ordem: int | None = Field(default=None, ge=1, le=99)


class EstacoesPadraoEntrada(BaseModel):
    """Horário de liberação diária das seis estações padrão (São Paulo)."""

    horario: time = time(8, 0)


class EstacaoAtualizacao(BaseModel):
    nome: str | None = Field(default=None, min_length=3, max_length=160)
    atitude: AtitudeEstacao | None = None
    descricao: str | None = None
    mensagem_educativa: str | None = None
    curiosidade: str | None = Field(default=None, max_length=600)
    icone: str | None = Field(default=None, max_length=60)
    ativa: bool | None = None
    ordem: int | None = Field(default=None, ge=1, le=99)


# --------------------------------------------------------------------------
# Desafio diário
# --------------------------------------------------------------------------
class DesafioEntrada(BaseModel):
    """Programação de liberação.

    Datas sem fuso são lidas como horário de São Paulo.
    """

    dia: int = Field(ge=1, le=99)
    liberar_em: datetime
    encerrar_em: datetime | None = None
    aceita_resposta_atrasada: bool = True
    mensagem_apresentacao: str | None = None
    feedback_educativo: str | None = None
    pontuacao_maxima: Decimal = Field(default=Decimal("0.00"), ge=0, le=100000)

    _normaliza_liberar = field_validator("liberar_em")(para_utc)
    _normaliza_encerrar = field_validator("encerrar_em")(para_utc)

    @model_validator(mode="after")
    def _janela_coerente(self) -> DesafioEntrada:
        if self.encerrar_em is not None and self.encerrar_em <= self.liberar_em:
            raise ValueError("O encerramento precisa ser posterior à liberação.")
        return self


class DesafioSaida(SchemaBase):
    id: int
    dia: int
    liberar_em: datetime
    encerrar_em: datetime | None = None
    liberado_manualmente_em: datetime | None = None
    bloqueado_manualmente_em: datetime | None = None
    aceita_resposta_atrasada: bool
    mensagem_apresentacao: str | None = None
    feedback_educativo: str | None = None
    pontuacao_maxima: Decimal


class EstadoDesafioSaida(BaseModel):
    """Situação calculada no servidor, nunca no navegador."""

    situacao: SituacaoDesafio
    liberado_em: datetime
    encerra_em: datetime | None = None
    dias_atraso: int
    percentual_disponivel: Decimal
    aceita_resposta: bool
    atrasado: bool
    bloqueado_pela_gestao: bool = False


class EstacaoSaida(SchemaBase):
    id: int
    ordem: int
    nome: str
    atitude: AtitudeEstacao
    descricao: str | None = None
    mensagem_educativa: str | None = None
    curiosidade: str | None = None
    # O que aparece quando a curiosidade está em branco.
    curiosidade_sugerida: str = ""
    icone: str | None = None
    ativa: bool
    desafio: DesafioSaida | None = None
    estado: EstadoDesafioSaida | None = None
    total_questoes: int = 0
    questoes_publicadas: int = 0
    # Tempo da partida (segundos); vazio = sem tempo. Com partida começada,
    # ``tempo_travado``: o tempo não muda mais, para valer igual.
    tempo_limite_segundos: int | None = None
    tempo_travado: bool = False


class TempoDaEstacaoEntrada(BaseModel):
    """Tempo da estação: quem decide é o gestor (de 10 segundos a 24 horas,
    o teto só barra erro de digitação); vazio tira o tempo."""

    segundos: int | None = Field(default=None, ge=10, le=24 * 60 * 60)


# --------------------------------------------------------------------------
# Visão do colaborador
# --------------------------------------------------------------------------
class EstacaoDaJornada(BaseModel):
    """Uma estação no passaporte do participante (seção 17).

    Enquanto o desafio não é liberado, nem o conteúdo nem a pontuação são
    revelados: só a data em que ele abre.
    """

    id: int
    ordem: int
    nome: str
    atitude: AtitudeEstacao
    icone: str | None = None
    mensagem_educativa: str | None = None
    status: StatusEstacao
    liberado_em: datetime | None = None
    # Fechada pela gestão: não há data de abertura para anunciar.
    bloqueada_pela_gestao: bool = False
    encerra_em: datetime | None = None
    dias_atraso: int = 0
    percentual_disponivel: Decimal | None = None
    aceita_resposta: bool = False
    pontuacao_maxima: Decimal | None = None
    concluido_em: datetime | None = None


class CuriosidadeDoDia(BaseModel):
    """O "Você sabia?" da tela inicial.

    ``tipo``: ESTACAO (a da estação que abriu), AQUECIMENTO (antes da primeira
    abrir) ou ENCERRAMENTO (com todas abertas, do dia seguinte em diante).
    """

    tipo: Literal["ESTACAO", "AQUECIMENTO", "ENCERRAMENTO"] = "ESTACAO"
    texto: str
    estacao_id: int | None = None
    estacao_nome: str | None = None
    atitude: AtitudeEstacao | None = None


class MinhaCampanha(BaseModel):
    campanha: CampanhaResumo
    mensagem_inicial: str | None = None
    mensagem_final: str | None = None
    dia_atual: int | None = None
    total_estacoes: int
    estacoes_concluidas: int
    percentual_progresso: int
    jornada_concluida: bool
    concluido_em: datetime | None = None
    estacoes: list[EstacaoDaJornada]
    proxima_liberacao: datetime | None = None
    curiosidades_do_dia: list[CuriosidadeDoDia] = Field(default_factory=list)
