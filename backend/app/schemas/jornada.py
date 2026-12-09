"""Schemas do desafio diário e do passaporte.

O conteúdo das perguntas usa sempre ``QuestaoParticipante``, sem gabarito. O
gabarito só aparece em ``ResultadoResposta``, que é devolvido **depois** do
envio (seção 11).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import AtitudeEstacao, StatusEstacao
from app.schemas.questao import QuestaoParticipante
from app.services.calendario import SituacaoDesafio


class EstadoDoDesafio(BaseModel):
    situacao: SituacaoDesafio
    liberado_em: datetime
    encerra_em: datetime | None = None
    dias_atraso: int
    percentual_disponivel: Decimal
    aceita_resposta: bool
    atrasado: bool


class ResultadoResposta(BaseModel):
    """Devolvido após o envio. Aqui o gabarito pode aparecer."""

    questao_id: int
    correta: bool | None
    avaliacao_pendente: bool
    enviado_em: datetime
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_maxima: Decimal
    pontuacao_bruta: Decimal
    pontuacao_final: Decimal
    feedback: str | None = None
    explicacao: str | None = None
    detalhe: dict[str, Any] = Field(default_factory=dict)
    # Estação com o resultado só depois do fechamento: certo/errado,
    # explicação e pontos ficam para ``resultado_em`` (services.resultado_oculto).
    resultado_oculto: bool = False
    resultado_em: datetime | None = None


class ResultadoTeste(ResultadoResposta):
    """Correção do modo "Testar como colaborador". Nada disto foi gravado."""

    simulacao: bool = True


class ResultadoEnvio(ResultadoResposta):
    """Resultado do envio, com o efeito na jornada."""

    estacao_concluida: bool
    jornada_concluida: bool
    pontos_totais: Decimal
    feedback_educativo: str | None = None
    mensagem_final: str | None = None


class ResultadoRevisao(BaseModel):
    """Revisão de aprendizado: não altera a resposta original nem pontua."""

    questao_id: int
    correta: bool | None
    detalhe: dict[str, Any] = Field(default_factory=dict)
    explicacao: str | None = None
    aviso: str = "Revisão de aprendizado: sua pontuação original não foi alterada."


class ItemDoDesafio(BaseModel):
    questao: QuestaoParticipante
    respondida: bool
    rascunho: dict[str, Any] | None = None
    resultado: ResultadoResposta | None = None


class ProgressoDaEstacao(BaseModel):
    questoes_respondidas: int
    questoes_obrigatorias: int
    concluido_em: datetime | None = None


class PartidaSaida(BaseModel):
    """A partida única da estação, como o participante pode vê-la.

    ``jogo`` é a parte visível do jogo (estações-jogo): o motor de cada jogo
    escolhe o que mostrar. O estado completo, com o gabarito, fica no servidor.
    """

    estacao_id: int
    iniciada_em: datetime
    encerrada_em: datetime | None = None
    motivo_fim: str | None = None
    jogo: dict[str, Any] | None = None
    # Estação com tempo: o limite da partida e quantos segundos faltam, no
    # relógio do servidor. A tela só anima a contagem; quem decide é o servidor.
    tempo_limite_segundos: int | None = None
    tempo_restante: Decimal | None = None
    tempo_esgotado: bool = False


class TesteDeJogoEntrada(BaseModel):
    """Teste da gestão: sem estado, começa; com estado, aplica a jogada."""

    estado: dict[str, Any] | None = None
    acao: dict[str, Any] | None = None


class TesteDeJogoSaida(BaseModel):
    estado: dict[str, Any]
    jogo: dict[str, Any]
    retorno: dict[str, Any] | None = None
    terminou: bool
    pontos: Decimal | None = None


class JogadaEntrada(BaseModel):
    """Uma jogada: o que a pessoa fez, nunca o resultado ou os pontos."""

    acao: dict[str, Any] = Field(max_length=6)


class JogadaSaida(BaseModel):
    retorno: dict[str, Any]
    jogo: dict[str, Any]
    encerrada: bool
    # Quando a jogada termina o jogo: pontos da estação e efeito na jornada.
    pontos: Decimal | None = None
    estacao_concluida: bool = False
    jornada_concluida: bool = False
    pontos_totais: Decimal | None = None
    mensagem_final: str | None = None


class DesafioDoDia(BaseModel):
    estacao_id: int
    ordem: int
    nome: str
    atitude: AtitudeEstacao
    descricao: str | None = None
    mensagem_educativa: str | None = None
    mensagem_apresentacao: str | None = None
    feedback_educativo: str | None = None
    pontuacao_maxima: Decimal
    status: StatusEstacao
    estado: EstadoDoDesafio
    progresso: ProgressoDaEstacao
    itens: list[ItemDoDesafio]
    # Na estação MELHORAR a atividade é a sugestão de melhoria (seção 12).
    exige_sugestao: bool = False
    sugestao_enviada: bool = False
    # Nota máxima que a gestão pode dar à sugestão; zero = não soma pontos.
    pontuacao_maxima_sugestao: Decimal = Decimal("0.00")
    # Revisão desligada: a primeira partida é a única (dossiê SDQ26).
    permite_revisao: bool = True
    # Sem partida, a tela mostra "Começar"; com ela, retoma de onde parou.
    partida: PartidaSaida | None = None
    # Tempo da estação (segundos), para avisar antes do "Começar".
    tempo_limite_segundos: int | None = None
    # Resultado só depois do fechamento (services.resultado_oculto).
    resultado_oculto: bool = False
    resultado_em: datetime | None = None


class EnvioResposta(BaseModel):
    conteudo: dict[str, Any]


# --------------------------------------------------------------------------
# Passaporte
# --------------------------------------------------------------------------
class EstacaoDoPassaporte(BaseModel):
    ordem: int
    nome: str
    atitude: AtitudeEstacao
    status: StatusEstacao
    concluido_em: datetime | None = None
    pontos: Decimal = Decimal("0.00")


class PassaporteSaida(BaseModel):
    nome_completo: str
    matricula: str
    foto_url: str | None = None
    setor: str | None = None
    turno: str | None = None
    campanha: str
    tema: str | None = None
    hashtag: str | None = None
    # Para o aviso "sua jornada começa em…" antes do primeiro dia. A conta de
    # dias é do servidor, no fuso da fábrica, e não do relógio do celular.
    data_inicio: date | None = None
    dias_para_comecar: int = 0
    estacoes: list[EstacaoDoPassaporte]
    total_estacoes: int
    estacoes_concluidas: int
    percentual_progresso: int
    pontos_confirmados: Decimal
    iniciado_em: datetime | None = None
    concluido_em: datetime | None = None
    selo: bool
    mensagem_final: str | None = None
