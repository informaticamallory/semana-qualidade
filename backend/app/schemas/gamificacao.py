"""Schemas de ranking, conquistas, notificações e telão."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CriterioConquista, TipoNotificacao
from app.schemas.campanha import para_utc
from app.schemas.comum import SchemaBase


class ParticipanteNoRanking(BaseModel):
    """Identificação pública no ranking.

    Sem matrícula: o ranking é visto por toda a campanha e por projeção em
    telão, onde dado de cadastro não tem por que aparecer (seções 14.2 e 16).
    """

    id: int
    nome_completo: str
    foto_url: str | None = None
    setor: str | None = None
    turno: str | None = None


class LinhaDoRanking(BaseModel):
    posicao: int
    participante: ParticipanteNoRanking
    pontos: Decimal
    pontos_objetivos: Decimal
    pontos_sugestoes: Decimal
    concluiu_jornada: bool
    # Critérios de desempate do dossiê, para a posição ser explicável.
    estacoes_concluidas: int = 0
    notas_maximas: int = 0
    itens_afetados: Decimal | None = None
    # Tempo somado nas estações com tempo (segundos); vazio se nenhuma tem.
    tempo_segundos: Decimal | None = None
    desempate_por_sorteio: bool = False
    posicao_anterior: int | None = None
    variacao: int | None = None
    eu: bool = False


class MinhaColocacao(BaseModel):
    posicao: int
    pontos: Decimal
    posicao_acima: int | None = None
    pontos_para_subir: Decimal | None = None


class RankingSaida(BaseModel):
    campanha: str
    escopo: str
    total_participantes: int
    homologado: bool
    atualizado_em: datetime
    posicoes_podio: int = 3
    podio: list[LinhaDoRanking]
    itens: list[LinhaDoRanking]
    pagina: int
    tamanho: int
    minha_colocacao: MinhaColocacao | None = None
    # Ranking oculto para os participantes (services.visibilidade_ranking):
    # sem pódio, sem linhas e sem a própria posição.
    oculto: bool = False
    volta_em: datetime | None = None


class VisibilidadeRankingSaida(BaseModel):
    """O que a gestão escolheu e o que vale agora para os participantes."""

    modo: Literal["VISIVEL", "OCULTO", "PROGRAMADO"]
    ocultar_em: datetime | None = None
    mostrar_em: datetime | None = None
    oculto_agora: bool
    volta_em: datetime | None = None


class VisibilidadeRankingEntrada(BaseModel):
    modo: Literal["VISIVEL", "OCULTO", "PROGRAMADO"]
    ocultar_em: datetime | None = None
    mostrar_em: datetime | None = None

    # Sem fuso, é o horário de São Paulo que a gestão digitou.
    _ocultar_utc = field_validator("ocultar_em")(para_utc)
    _mostrar_utc = field_validator("mostrar_em")(para_utc)


# --------------------------------------------------------------------------
# Minha gamificação (seção 14.1)
# --------------------------------------------------------------------------
class ConquistaSaida(SchemaBase):
    id: int
    codigo: str
    nome: str
    descricao: str | None = None
    icone: str
    cor: str
    criterio: CriterioConquista
    pontos_extras: Decimal
    conquistada: bool = False
    conquistado_em: datetime | None = None


class MinhaGamificacao(BaseModel):
    campanha: str
    pontos_confirmados: Decimal
    pontos_pendentes: Decimal
    itens_pendentes: int
    pontos_perdidos_atraso: Decimal
    pontos_hoje: Decimal
    posicao: int | None = None
    posicao_anterior: int | None = None
    variacao: int | None = None
    total_participantes: int
    posicao_acima: int | None = None
    pontos_para_subir: Decimal | None = None
    estacoes_concluidas: int
    total_estacoes: int
    medalhas: int
    total_medalhas: int
    conquistas: list[ConquistaSaida] = Field(default_factory=list)
    # Ranking oculto: a posição (e quanto falta para subir) não vem.
    ranking_oculto: bool = False
    ranking_volta_em: datetime | None = None


# --------------------------------------------------------------------------
# Notificações (seção 22)
# --------------------------------------------------------------------------
class NotificacaoSaida(SchemaBase):
    id: int
    tipo: TipoNotificacao
    titulo: str
    mensagem: str
    link: str | None = None
    lida_em: datetime | None = None
    criado_em: datetime


class ResumoNotificacoes(BaseModel):
    nao_lidas: int
    itens: list[NotificacaoSaida]


# --------------------------------------------------------------------------
# Telão (seção 16)
# --------------------------------------------------------------------------
class TelaoSaida(BaseModel):
    """Dados da projeção.

    Sem matrícula, sem informação administrativa e sem observação interna.
    """

    campanha: str
    tema: str | None = None
    subtitulo: str | None = None
    hashtag: str | None = None
    cor_primaria: str
    cor_secundaria: str
    homologado: bool
    atualizado_em: datetime
    total_participantes: int
    posicoes_podio: int = 3
    podio: list[LinhaDoRanking]
    demais: list[LinhaDoRanking]
    # O telão segue o controle do ranking dos participantes.
    oculto: bool = False
    volta_em: datetime | None = None


# --------------------------------------------------------------------------
# Homologação (seção 15.2)
# --------------------------------------------------------------------------
class EmpateNoPodioSaida(BaseModel):
    """Colocação do pódio dividida, que o sorteio do encerramento decide."""

    posicao: int
    pontos: Decimal
    participantes: list[ParticipanteNoRanking]


class ProntidaoHomologacao(BaseModel):
    pronta: bool
    pendencias: list[str]
    total_participantes: int
    respostas_pendentes: int
    sugestoes_pendentes: int
    # Não impedem a homologação: o resultado do sorteio é informado junto.
    empates_no_podio: list[EmpateNoPodioSaida] = []


class SorteioDesempate(BaseModel):
    """Resultado do sorteio de uma colocação empatada, na ordem sorteada."""

    model_config = ConfigDict(extra="forbid")

    posicao: int = Field(ge=1)
    ordem: list[int] = Field(min_length=2)


class HomologacaoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sorteios: list[SorteioDesempate] = []


class ResultadoHomologacao(BaseModel):
    homologado_em: datetime
    posicoes_congeladas: int
    mensagem: str
