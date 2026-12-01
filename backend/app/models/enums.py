"""Enumeracoes de dominio.

Os valores gravados no banco sao as strings em maiusculas, estaveis entre
versoes. Os rotulos de exibicao ficam no frontend.
"""

from __future__ import annotations

from enum import StrEnum


class PerfilUsuario(StrEnum):
    """Perfil global de acesso.

    Os valores gravados ficam como estao; os nomes exibidos mudaram:

    * ``ADMIN`` - Superadmin: administra usuarios e permissoes e acessa tudo.
    * ``SGQ`` - Gestor da Qualidade: administra campanhas, sem administrar
      usuarios.
    * ``COLABORADOR`` - Participante: o unico perfil que faz a jornada,
      pontua e aparece no ranking.
    """

    ADMIN = "ADMIN"
    SGQ = "SGQ"
    COLABORADOR = "COLABORADOR"


class StatusCampanha(StrEnum):
    RASCUNHO = "RASCUNHO"
    PUBLICADA = "PUBLICADA"
    ENCERRADA = "ENCERRADA"
    ARQUIVADA = "ARQUIVADA"


class AtitudeEstacao(StrEnum):
    PERCEBER = "PERCEBER"
    FAZER = "FAZER"
    DECIDIR = "DECIDIR"
    AGIR = "AGIR"
    AVALIAR = "AVALIAR"
    MELHORAR = "MELHORAR"


class TipoQuestao(StrEnum):
    MULTIPLA_ESCOLHA = "MULTIPLA_ESCOLHA"
    CHECKBOX = "CHECKBOX"
    VERDADEIRO_FALSO = "VERDADEIRO_FALSO"
    DESCRITIVA = "DESCRITIVA"
    ENCONTRE_ERROS = "ENCONTRE_ERROS"
    ORDENAR_ETAPAS = "ORDENAR_ETAPAS"
    ASSOCIACAO = "ASSOCIACAO"
    DECISAO_SITUACIONAL = "DECISAO_SITUACIONAL"
    # Estações-jogo da SDQ26: jogadas uma a uma, pontuadas no servidor.
    CENA_COM_ERROS = "CENA_COM_ERROS"
    CAMINHOS_DECISAO = "CAMINHOS_DECISAO"
    CONTRA_O_RELOGIO = "CONTRA_O_RELOGIO"
    CADEIA_PORQUES = "CADEIA_PORQUES"

    @property
    def correcao_automatica(self) -> bool:
        return self is not TipoQuestao.DESCRITIVA

    @property
    def e_jogo(self) -> bool:
        return self in (
            TipoQuestao.CENA_COM_ERROS,
            TipoQuestao.CAMINHOS_DECISAO,
            TipoQuestao.CONTRA_O_RELOGIO,
            TipoQuestao.CADEIA_PORQUES,
        )


class StatusConteudo(StrEnum):
    RASCUNHO = "RASCUNHO"
    PUBLICADA = "PUBLICADA"
    ARQUIVADA = "ARQUIVADA"


class StatusEstacao(StrEnum):
    """Situacao de uma estacao no passaporte do colaborador."""

    NAO_INICIADA = "NAO_INICIADA"
    BLOQUEADA = "BLOQUEADA"
    DISPONIVEL = "DISPONIVEL"
    EM_ANDAMENTO = "EM_ANDAMENTO"
    CONCLUIDA = "CONCLUIDA"


class StatusSugestao(StrEnum):
    RECEBIDA = "RECEBIDA"
    EM_ANALISE = "EM_ANALISE"
    AVALIADA = "AVALIADA"
    SELECIONADA = "SELECIONADA"
    NAO_SELECIONADA = "NAO_SELECIONADA"
    APROVADA = "APROVADA"
    IMPLEMENTADA = "IMPLEMENTADA"


class OrigemPonto(StrEnum):
    """Origem de um lancamento no ledger de pontos."""

    QUESTAO = "QUESTAO"
    SUGESTAO = "SUGESTAO"
    CONQUISTA = "CONQUISTA"
    AJUSTE = "AJUSTE"


class FormaRegiao(StrEnum):
    CIRCULO = "CIRCULO"
    RETANGULO = "RETANGULO"


class PoliticaAtraso(StrEnum):
    """Politica de reducao de pontos por atraso.

    ``DIVISOR_DIAS_MAIS_UM`` e o padrao de 2026: pontos / (dias de atraso + 1).
    ``SEM_REDUCAO`` preserva a pontuacao integral.
    """

    DIVISOR_DIAS_MAIS_UM = "DIVISOR_DIAS_MAIS_UM"
    SEM_REDUCAO = "SEM_REDUCAO"


class TipoNotificacao(StrEnum):
    DESAFIO_DISPONIVEL = "DESAFIO_DISPONIVEL"
    DESAFIO_PENDENTE = "DESAFIO_PENDENTE"
    DESAFIO_ATRASADO = "DESAFIO_ATRASADO"
    PONTUACAO_RECEBIDA = "PONTUACAO_RECEBIDA"
    SUGESTAO_AVALIADA = "SUGESTAO_AVALIADA"
    MEDALHA_CONQUISTADA = "MEDALHA_CONQUISTADA"
    JORNADA_CONCLUIDA = "JORNADA_CONCLUIDA"
    CAMPANHA_ENCERRADA = "CAMPANHA_ENCERRADA"
    RANKING_HOMOLOGADO = "RANKING_HOMOLOGADO"
    # Senha inicial igual ao início do CPF: o aviso sugere trocar.
    SEGURANCA_CONTA = "SEGURANCA_CONTA"


class CriterioConquista(StrEnum):
    PRIMEIRO_DESAFIO = "PRIMEIRO_DESAFIO"
    ESTACAO_CONCLUIDA = "ESTACAO_CONCLUIDA"
    DESAFIO_NO_PRAZO = "DESAFIO_NO_PRAZO"
    JORNADA_CONCLUIDA = "JORNADA_CONCLUIDA"
    SUGESTAO_DESTAQUE = "SUGESTAO_DESTAQUE"
    MANUAL = "MANUAL"
