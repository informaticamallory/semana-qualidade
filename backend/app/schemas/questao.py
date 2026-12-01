"""Schemas do banco de questões.

Há **dois conjuntos de saída**, e a separação é deliberada:

* ``*Gestor`` carrega o gabarito — alternativa correta, posição correta, pesos,
  coordenadas dos erros, feedbacks.
* ``*Participante`` não carrega nada disso. É o que vai para o navegador do
  colaborador, inclusive na pré-visualização (seção 11: "não enviar gabaritos
  ao navegador antes da resposta").

Esconder campos no frontend não seria proteção: qualquer um abre a aba de rede.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import FormaRegiao, StatusConteudo, TipoQuestao
from app.schemas.comum import SchemaBase

# Grade de zonas oferecida como alternativa acessível ao clique na imagem
# (seção 10.2). Nomear zonas por linha e coluna permite navegar por teclado
# sem revelar onde estão os erros.
GRADE_LINHAS = 6
GRADE_COLUNAS = 6


# --------------------------------------------------------------------------
# Entrada
# --------------------------------------------------------------------------
class AlternativaEntrada(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)
    texto_par: str | None = Field(default=None, max_length=2000)
    correta: bool = False
    posicao_correta: int | None = Field(default=None, ge=1, le=99)
    peso: Decimal | None = Field(default=None, ge=0, le=100000)
    feedback: str | None = None

    @field_validator("texto", "texto_par")
    @classmethod
    def _limpa(cls, valor: str | None) -> str | None:
        return valor.strip() if valor else valor


class RegiaoEntrada(BaseModel):
    """Ponto de atenção na imagem, em coordenadas proporcionais (0 a 1)."""

    forma: FormaRegiao = FormaRegiao.CIRCULO
    x: Decimal = Field(ge=0, le=1)
    y: Decimal = Field(ge=0, le=1)
    raio: Decimal | None = Field(default=None, gt=0, le=1)
    largura: Decimal | None = Field(default=None, gt=0, le=1)
    altura: Decimal | None = Field(default=None, gt=0, le=1)
    rotulo: str = Field(min_length=1, max_length=160)
    descricao: str | None = None
    explicacao: str | None = None
    pontos: Decimal = Field(default=Decimal("0.00"), ge=0, le=100000)

    @model_validator(mode="after")
    def _dimensoes_coerentes(self) -> RegiaoEntrada:
        if self.forma is FormaRegiao.CIRCULO and self.raio is None:
            self.raio = Decimal("0.06")
        if self.forma is FormaRegiao.RETANGULO and (
            self.largura is None or self.altura is None
        ):
            raise ValueError("Uma área retangular precisa de largura e altura.")
        return self


class QuestaoEntrada(BaseModel):
    tipo: TipoQuestao
    titulo: str = Field(min_length=3, max_length=200)
    enunciado: str = Field(min_length=3)
    instrucoes: str | None = None
    estacao_id: int | None = None
    ordem: int | None = Field(default=None, ge=1, le=999)
    obrigatoria: bool = True
    pontuacao_maxima: Decimal = Field(default=Decimal("0.00"), ge=0, le=100000)
    config: dict[str, Any] | None = None
    feedback_correto: str | None = None
    feedback_incorreto: str | None = None
    explicacao: str | None = None
    video_url: str | None = Field(default=None, max_length=500)
    revisar_sgq: bool = False
    nota_revisao: str | None = None
    alternativas: list[AlternativaEntrada] | None = None
    regioes: list[RegiaoEntrada] | None = None


class QuestaoAtualizacao(BaseModel):
    """Campos omitidos permanecem como estão.

    Enviar ``alternativas`` ou ``regioes`` substitui a lista inteira — é o que
    o editor visual faz a cada salvamento.
    """

    titulo: str | None = Field(default=None, min_length=3, max_length=200)
    enunciado: str | None = Field(default=None, min_length=3)
    instrucoes: str | None = None
    estacao_id: int | None = None
    ordem: int | None = Field(default=None, ge=1, le=999)
    obrigatoria: bool | None = None
    pontuacao_maxima: Decimal | None = Field(default=None, ge=0, le=100000)
    config: dict[str, Any] | None = None
    feedback_correto: str | None = None
    feedback_incorreto: str | None = None
    explicacao: str | None = None
    video_url: str | None = Field(default=None, max_length=500)
    revisar_sgq: bool | None = None
    nota_revisao: str | None = None
    alternativas: list[AlternativaEntrada] | None = None
    regioes: list[RegiaoEntrada] | None = None


class ReordenarEntrada(BaseModel):
    """Nova ordem das perguntas de uma estação, na sequência desejada."""

    questoes_ids: list[int] = Field(min_length=1, max_length=200)


# --------------------------------------------------------------------------
# Saída para o gestor (com gabarito)
# --------------------------------------------------------------------------
class AlternativaGestor(SchemaBase):
    id: int
    ordem: int
    texto: str
    texto_par: str | None = None
    correta: bool
    posicao_correta: int | None = None
    peso: Decimal | None = None
    feedback: str | None = None


class RegiaoGestor(SchemaBase):
    id: int
    ordem: int
    forma: FormaRegiao
    x: Decimal
    y: Decimal
    raio: Decimal | None = None
    largura: Decimal | None = None
    altura: Decimal | None = None
    rotulo: str
    descricao: str | None = None
    explicacao: str | None = None
    pontos: Decimal


class ProblemaQuestao(BaseModel):
    campo: str
    mensagem: str


class QuestaoResumo(SchemaBase):
    id: int
    estacao_id: int | None = None
    tipo: TipoQuestao
    titulo: str
    ordem: int
    obrigatoria: bool
    pontuacao_maxima: Decimal
    status: StatusConteudo
    versao: int
    revisar_sgq: bool
    correcao_automatica: bool
    total_respostas: int = 0
    pronta: bool = True
    criado_em: datetime
    atualizado_em: datetime


class QuestaoGestor(QuestaoResumo):
    campanha_id: int
    enunciado: str
    instrucoes: str | None = None
    config: dict[str, Any]
    feedback_correto: str | None = None
    feedback_incorreto: str | None = None
    explicacao: str | None = None
    imagem_url: str | None = None
    video_url: str | None = None
    nota_revisao: str | None = None
    questao_origem_id: int | None = None
    publicado_em: datetime | None = None
    arquivado_em: datetime | None = None
    criado_em: datetime
    alternativas: list[AlternativaGestor] = Field(default_factory=list)
    regioes: list[RegiaoGestor] = Field(default_factory=list)
    problemas: list[ProblemaQuestao] = Field(default_factory=list)


class VersaoQuestao(SchemaBase):
    id: int
    versao: int
    status: StatusConteudo
    criado_em: datetime
    publicado_em: datetime | None = None
    arquivado_em: datetime | None = None
    total_respostas: int = 0


# --------------------------------------------------------------------------
# Saída para o participante (sem gabarito)
# --------------------------------------------------------------------------
class AlternativaParticipante(BaseModel):
    """Alternativa como o colaborador a vê.

    Sem ``correta``, sem ``posicao_correta``, sem ``peso`` e sem ``feedback``.
    """

    id: int
    ordem: int
    texto: str


class ParAssociacao(BaseModel):
    """Coluna B embaralhada: a ordem recebida não é a ordem do gabarito.

    O id é uma posição na permutação, prefixada para não ser confundida com o
    id de uma alternativa da coluna A — os dois são espaços de identificação
    diferentes, e misturá-los produziria pares sem sentido.
    """

    id: str
    texto: str


class QuestaoParticipante(BaseModel):
    id: int
    versao: int
    tipo: TipoQuestao
    titulo: str
    enunciado: str
    instrucoes: str | None = None
    obrigatoria: bool
    pontuacao_maxima: Decimal
    imagem_url: str | None = None
    video_url: str | None = None

    # Múltipla escolha, checkbox, V/F, decisão situacional, ordenação
    alternativas: list[AlternativaParticipante] = Field(default_factory=list)
    # Associação: coluna B, embaralhada
    pares: list[ParAssociacao] = Field(default_factory=list)

    # Descritiva
    min_caracteres: int | None = None
    max_caracteres: int | None = None

    # Encontre os erros: quantos procurar e quantos cliques restam.
    # As coordenadas dos erros ficam no servidor.
    quantidade_erros: int | None = None
    max_cliques: int | None = None
    grade_linhas: int | None = None
    grade_colunas: int | None = None

    # Decisão situacional
    justificativa: str | None = None

    permite_multipla_selecao: bool = False

    # Apresentação especial da SDQ26: "fato_ou_achismo" mostra dois botões
    # grandes no lugar da lista. Não muda a correção.
    estilo: str | None = None
    # Caixas "antes → depois" com a meta, da fase 2 do Fato ou Achismo. São
    # os dados da situação, não a resposta.
    comparacao: dict[str, str] | None = None
