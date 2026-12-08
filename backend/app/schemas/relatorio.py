"""Schemas do painel, dos relatórios e da elegibilidade (seções 18.1, 20 e 21).

Nenhum destes schemas tem campo de senha, hash, código de ativação ou token:
a exportação é montada a partir deles, e o que não existe aqui não vaza lá
(seção 20.5).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import StatusSugestao, TipoQuestao

CONFIG = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------
# Painel (seção 18.1)
# --------------------------------------------------------------------------
class GrupoComparadoSaida(BaseModel):
    """Setor ou área na comparação (participação = iniciaram ÷ colaboradores)."""

    model_config = CONFIG

    # Vazio no grupo "Sem área", que fica fora da comparação.
    posicao: int | None
    id: int | None
    nome: str
    colaboradores: int
    cadastrados: int
    iniciaram: int
    concluiram: int
    percentual_participacao: int
    percentual_conclusao: int
    pontos: Decimal
    media_pontos: Decimal


class AreaComparadaSaida(GrupoComparadoSaida):
    setores: list[GrupoComparadoSaida]


class TripulacaoSaida(GrupoComparadoSaida):
    """Tripulação no ranking de equipes, classificada pela média por integrante.

    ``codigo`` vazio no grupo "Sem tripulação", que fica fora da comparação.
    """

    codigo: str | None
    setores: list[GrupoComparadoSaida]


class ContagemGrupo(BaseModel):
    model_config = CONFIG

    nome: str
    inscritos: int
    iniciaram: int
    concluiram: int
    percentual_conclusao: int


class PainelGestor(BaseModel):
    model_config = CONFIG

    total_inscritos: int
    total_iniciaram: int
    total_concluiram: int
    percentual_conclusao: int
    ativos_hoje: int
    desafios_liberados: int
    desafios_futuros: int
    respostas_recebidas: int
    respostas_atrasadas: int
    respostas_pendentes: int
    sugestoes_recebidas: int
    sugestoes_pendentes: int
    pontos_distribuidos: Decimal
    por_setor: list[ContagemGrupo]
    por_turno: list[ContagemGrupo]
    por_area: list[ContagemGrupo] = Field(default_factory=list)
    # Adesão ao sistema (independe da campanha): contas de colaborador ativas
    # e pessoas da base do RH que ainda não criaram a conta.
    contas_criadas: int = 0
    sem_conta: int = 0


class ContaSaida(BaseModel):
    """Uma pessoa na lista de contas criadas ou ainda sem conta."""

    model_config = CONFIG

    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    criado_em: datetime | None = None
    ultimo_acesso_em: datetime | None = None


# --------------------------------------------------------------------------
# Participação (seção 20.1)
# --------------------------------------------------------------------------
class EstacaoAcompanhadaSaida(BaseModel):
    """Uma estação vista pela gestão: calendário e andamento, sem conteúdo."""

    model_config = CONFIG

    id: int
    ordem: int
    nome: str
    atitude: str
    icone: str | None = None
    ativa: bool
    situacao: str
    liberado_em: datetime | None = None
    encerra_em: datetime | None = None
    liberado_manualmente: bool
    bloqueado_pela_gestao: bool = False
    questoes_publicadas: int
    participantes_que_responderam: int
    participantes_que_concluiram: int
    respostas_recebidas: int
    respostas_pendentes: int


class AcompanhamentoSaida(BaseModel):
    campanha_id: int
    campanha: str
    status: str
    data_inicio: date
    data_fim: date
    total_inscritos: int
    total_iniciaram: int
    total_concluiram: int
    estacoes: list[EstacaoAcompanhadaSaida]


class ParticipacaoSaida(BaseModel):
    model_config = CONFIG

    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    iniciado_em: datetime | None
    estacoes_concluidas: int
    total_estacoes: int
    concluido_em: datetime | None
    pontos: Decimal
    situacao: str
    usuario_id: int
    area: str | None = None
    # Tempo somado nas estações com tempo já abertas (desempate do ranking).
    tempo_segundos: Decimal | None = None


# --------------------------------------------------------------------------
# Respostas (seção 20.2)
# --------------------------------------------------------------------------
class AlternativaEscolhidaSaida(BaseModel):
    model_config = CONFIG

    texto: str
    correta: bool
    escolhas: int
    percentual: int


class RespostasQuestaoSaida(BaseModel):
    model_config = CONFIG

    questao_id: int
    questao: str
    estacao: str | None
    tipo: TipoQuestao
    correcao_automatica: bool
    total_respostas: int
    respostas_consideradas: int
    acertos: int
    # Nulo quando não há base de cálculo, ou quando a questão é aberta: texto
    # livre nunca recebe classificação automática (seções 10.2 e 20.2).
    percentual_acerto: int | None
    media_pontos: Decimal
    dificuldade: str
    alternativas: list[AlternativaEscolhidaSaida]
    textos: list[str]


# --------------------------------------------------------------------------
# Pontuação (seção 20.3)
# --------------------------------------------------------------------------
class PontuacaoRelatorioSaida(BaseModel):
    model_config = CONFIG

    nome_completo: str
    matricula: str
    setor: str | None
    origem: str
    descricao: str
    pontuacao_original: Decimal
    dias_atraso: int
    fator_reducao: Decimal
    pontuacao_final: Decimal
    total_acumulado: Decimal
    posicao: int | None


# --------------------------------------------------------------------------
# Sugestões (seção 20.4)
# --------------------------------------------------------------------------
class SugestaoRelatorioSaida(BaseModel):
    model_config = CONFIG

    nome_completo: str
    matricula: str
    setor: str | None
    descricao: str
    beneficios: list[str]
    enviado_em: datetime
    status: StatusSugestao
    destaque: bool
    pontuavel: bool
    avaliador: str | None
    nota_original: Decimal | None
    dias_atraso: int
    fator_reducao: Decimal | None
    pontuacao_final: Decimal | None
    avaliado_em: datetime | None
    justificativa: str | None


# --------------------------------------------------------------------------
# Respostas recebidas (§27, tela 31)
# --------------------------------------------------------------------------
class RespostaRecebida(BaseModel):
    """Uma resposta individual, para a gestão acompanhar quem respondeu o quê."""

    resposta_id: int
    usuario_id: int
    nome_completo: str
    matricula: str
    setor: str | None
    estacao: str | None
    questao_id: int
    questao: str
    tipo: TipoQuestao
    enviado_em: datetime
    dias_atraso: int
    pontuacao_maxima: Decimal
    pontuacao_bruta: Decimal
    pontuacao_final: Decimal
    correta: bool | None
    avaliacao_pendente: bool
    # O que foi respondido, em texto legível: a alternativa marcada, o texto
    # escrito ou a quantidade de marcações na imagem.
    resumo: str


# --------------------------------------------------------------------------
# Elegibilidade (seção 21)
# --------------------------------------------------------------------------
class ElegivelDoDiaSaida(BaseModel):
    """Quem concorre ao brinde do dia (iniciou todas as estações do dia)."""

    model_config = ConfigDict(from_attributes=True)

    nome_completo: str
    matricula: str
    setor: str | None = None
    turno: str | None = None
    completou_em: datetime


class BrindeDoDiaSaida(BaseModel):
    dia: date
    estacoes: list[str]
    total: int
    participantes: list[ElegivelDoDiaSaida]


class ElegivelSaida(BaseModel):
    model_config = CONFIG

    usuario_id: int
    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    elegivel: bool
    motivo: str
    concluido_em: datetime | None
    pontos: Decimal


class ResumoElegibilidade(BaseModel):
    total: int = Field(description="Inscritos considerados")
    elegiveis: int
    nao_elegiveis: int


class PainelElegibilidade(BaseModel):
    premiacao_habilitada: bool
    resumo: ResumoElegibilidade
    itens: list[ElegivelSaida]


class MinhaElegibilidade(BaseModel):
    """O que o próprio participante vê sobre sua elegibilidade (seção 21)."""

    premiacao_habilitada: bool
    elegivel: bool
    motivo: str
    estacoes_concluidas: int
    total_estacoes: int
    concluido_em: datetime | None
