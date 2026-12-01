"""Schemas de pontuação: extrato, avaliação manual e ajustes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import OrigemPonto
from app.schemas.comum import SchemaBase
from app.schemas.usuario import UsuarioResumo


class LancamentoSaida(SchemaBase):
    id: int
    origem: OrigemPonto
    pontos: Decimal
    descricao: str
    observacao: str | None = None
    estacao_id: int | None = None
    criado_em: datetime


class RespostaNoExtrato(BaseModel):
    """Uma resposta e o que ela rendeu, com a memória do cálculo."""

    questao_id: int
    questao: str
    estacao: str | None = None
    enviado_em: datetime
    correta: bool | None
    avaliacao_pendente: bool
    pontuacao_maxima: Decimal
    pontuacao_bruta: Decimal
    pontuacao_final: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontos_perdidos: Decimal
    feedback_avaliador: str | None = None


class ExtratoPontuacao(BaseModel):
    """Extrato do participante (seções 14.1 e 14.6).

    ``pontos_possiveis_pendentes`` é informativo e **não** está somado em
    ``pontos_confirmados``: pontuação pendente não entra no ranking.
    """

    campanha: str
    pontos_confirmados: Decimal
    pontos_perdidos_atraso: Decimal
    itens_pendentes: int
    pontos_possiveis_pendentes: Decimal
    lancamentos: list[LancamentoSaida]
    respostas: list[RespostaNoExtrato]


# --------------------------------------------------------------------------
# Avaliação manual
# --------------------------------------------------------------------------
class RespostaPendente(BaseModel):
    """Resposta descritiva aguardando nota do gestor."""

    resposta_id: int
    participante: UsuarioResumo
    estacao: str | None = None
    questao: str
    enunciado: str
    texto: str
    enviado_em: datetime
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_maxima: Decimal
    percentual_disponivel: Decimal


class AvaliacaoEntrada(BaseModel):
    nota: Decimal = Field(ge=0, le=100000)
    feedback: str | None = None
    motivo_revisao: str | None = Field(default=None, max_length=255)


class ResultadoAvaliacao(BaseModel):
    resposta_id: int
    nota: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_final: Decimal
    pontos_antes: Decimal
    delta: Decimal
    mensagem: str


# --------------------------------------------------------------------------
# Gestão de pontuação
# --------------------------------------------------------------------------
class PontuacaoParticipante(BaseModel):
    usuario: UsuarioResumo
    pontos_confirmados: Decimal
    pontos_perdidos_atraso: Decimal
    itens_pendentes: int
    respostas_enviadas: int
    estacoes_concluidas: int


class AjusteEntrada(BaseModel):
    usuario_id: int
    pontos: Decimal = Field(description="Positivo soma, negativo desconta")
    motivo: str = Field(min_length=5, max_length=500)
