"""Mapeamento ORM completo.

Importar este pacote registra todos os modelos no ``Base.metadata``, que e o
que o Alembic usa para gerar e comparar migracoes.
"""

from app.db.base import Base
from app.models.base_rh import BaseColaborador, TentativaIdentificacao
from app.models.campanha import (
    Campanha,
    CampanhaGestor,
    DesafioDiario,
    Estacao,
    Inscricao,
    Passaporte,
)
from app.models.enums import (
    AtitudeEstacao,
    CriterioConquista,
    FormaRegiao,
    OrigemPonto,
    PerfilUsuario,
    PoliticaAtraso,
    StatusCampanha,
    StatusConteudo,
    StatusEstacao,
    StatusSugestao,
    TipoNotificacao,
    TipoQuestao,
)
from app.models.gamificacao import (
    Conquista,
    ConquistaUsuario,
    ElegibilidadePremiacao,
    Notificacao,
)
from app.models.organizacao import Area, NomeTripulacao, Setor, Turno
from app.models.partida import Partida
from app.models.pontuacao import HistoricoRanking, LancamentoPonto, RankingHomologado
from app.models.questao import Alternativa, Questao, RegiaoInterativa
from app.models.resposta import (
    ProgressoEstacao,
    RascunhoResposta,
    Resposta,
    RespostaRevisao,
)
from app.models.sugestao import BENEFICIOS_PADRAO, AvaliacaoSugestao, Sugestao
from app.models.tripulacao_pontuacao import ParametrosTripulacoes, RegistroTripulacao
from app.models.usuario import CodigoAtivacao, LogAuditoria, SessaoRefresh, Usuario

__all__ = [
    "BENEFICIOS_PADRAO",
    "Alternativa",
    "Area",
    "AtitudeEstacao",
    "AvaliacaoSugestao",
    "Base",
    "BaseColaborador",
    "Campanha",
    "CampanhaGestor",
    "CodigoAtivacao",
    "Conquista",
    "ConquistaUsuario",
    "CriterioConquista",
    "DesafioDiario",
    "ElegibilidadePremiacao",
    "Estacao",
    "FormaRegiao",
    "HistoricoRanking",
    "Inscricao",
    "LancamentoPonto",
    "LogAuditoria",
    "NomeTripulacao",
    "Notificacao",
    "OrigemPonto",
    "ParametrosTripulacoes",
    "Partida",
    "Passaporte",
    "PerfilUsuario",
    "PoliticaAtraso",
    "ProgressoEstacao",
    "Questao",
    "RankingHomologado",
    "RascunhoResposta",
    "RegiaoInterativa",
    "RegistroTripulacao",
    "Resposta",
    "RespostaRevisao",
    "SessaoRefresh",
    "Setor",
    "StatusCampanha",
    "StatusConteudo",
    "StatusEstacao",
    "StatusSugestao",
    "Sugestao",
    "TentativaIdentificacao",
    "TipoNotificacao",
    "TipoQuestao",
    "Turno",
    "Usuario",
]
