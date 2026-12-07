"""Schemas das sugestões de melhoria."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import StatusSugestao
from app.schemas.comum import SchemaBase
from app.schemas.usuario import UsuarioResumo


class BeneficioDisponivel(BaseModel):
    codigo: str
    rotulo: str


class PrazoDasIdeias(BaseModel):
    """Até quando a Ideia que Vale aceita envio (``Campanha.sugestoes_ate``)."""

    sugestoes_ate: date | None = None
    encerrado: bool = False


class AvaliacaoDoAvaliador(BaseModel):
    """Para o avaliador de ideias: qual campanha ele avalia.

    Sem data de abertura desde 07/12/2026: o cliente liberou a avaliação
    assim que as ideias chegam (ver ARQUITETURA 3.55).
    """

    campanha_id: int
    campanha: str


class SugestaoEntrada(BaseModel):
    """Ideia que Vale: onde, qual o problema, qual a sugestão e os ganhos.

    ``descricao`` é a sugestão. Os ganhos são opcionais, como no jogo
    original; onde e problema são opcionais só por compatibilidade.
    """

    descricao: str = Field(min_length=10, max_length=4000)
    beneficios: list[str] = Field(default_factory=list, max_length=10)
    onde: str | None = Field(default=None, max_length=200)
    problema: str | None = Field(default=None, max_length=4000)


class AnexoDaIdeia(BaseModel):
    """Imagem ou PDF anexado à ideia. ``url`` é assinada e expira em 1 hora."""

    nome: str
    tipo: str  # IMAGEM ou PDF
    tamanho: int
    url: str


class MinhaSugestao(SchemaBase):
    """O que o próprio autor vê.

    Observações internas do gestor não aparecem aqui.
    """

    id: int
    onde: str | None = None
    problema: str | None = None
    descricao: str
    beneficios: list[str]
    enviado_em: datetime
    dias_atraso: int
    status: StatusSugestao
    destaque: bool
    pontuavel: bool
    nota_original: Decimal | None = None
    fator_reducao: Decimal | None = None
    pontuacao_final: Decimal | None = None
    avaliado_em: datetime | None = None
    justificativa: str | None = None
    anexo: AnexoDaIdeia | None = None


class AvaliacaoNoHistorico(SchemaBase):
    id: int
    avaliador: UsuarioResumo | None = None
    nota_original: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_final: Decimal
    justificativa: str | None = None
    status_atribuido: StatusSugestao
    destaque: bool
    observacao_interna: str | None = None
    vigente: bool
    motivo_revisao: str | None = None
    criado_em: datetime


class SugestaoGestor(SchemaBase):
    """Visão do gestor SGQ, com os dados de identificação (seção 13.1)."""

    id: int
    participante: UsuarioResumo
    # Área do setor de quem enviou (Administrativo, Fábrica…), se houver.
    area: str | None = None
    estacao: str | None = None
    onde: str | None = None
    problema: str | None = None
    descricao: str
    beneficios: list[str]
    enviado_em: datetime
    dias_atraso: int
    percentual_disponivel: Decimal
    pontuavel: bool
    status: StatusSugestao
    destaque: bool
    nota_original: Decimal | None = None
    pontuacao_final: Decimal | None = None
    avaliado_em: datetime | None = None
    avaliacao_vigente: AvaliacaoNoHistorico | None = None
    total_avaliacoes: int = 0
    anexo: AnexoDaIdeia | None = None


class SugestaoDetalhe(SugestaoGestor):
    historico: list[AvaliacaoNoHistorico] = Field(default_factory=list)


class AvaliacaoSugestaoEntrada(BaseModel):
    nota: Decimal = Field(ge=0, le=100000)
    justificativa: str | None = None
    status: StatusSugestao = StatusSugestao.AVALIADA
    destaque: bool = False
    observacao_interna: str | None = None
    motivo_revisao: str | None = Field(default=None, max_length=255)


class StatusEntrada(BaseModel):
    status: StatusSugestao


class ExclusaoDeIdeiaEntrada(BaseModel):
    """Motivo de apagar a ideia de vez; fica no Histórico Administrativo."""

    motivo: str = Field(min_length=5, max_length=500)


class ResultadoAvaliacaoSugestao(BaseModel):
    sugestao_id: int
    nota_original: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_final: Decimal
    pontos_creditados: Decimal
    delta: Decimal
    mensagem: str


class ResumoSugestoes(BaseModel):
    total: int
    por_status: dict[str, int]
    pendentes: int
    destaques: int
    pontuacao_maxima: Decimal
