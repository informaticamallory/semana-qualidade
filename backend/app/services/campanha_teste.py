"""Campanha de teste: uma cópia da campanha real que só a gestão joga.

Serve para ensaiar tudo antes de liberar para o pessoal — responder, ganhar
pontos e medalhas, avaliar respostas e ideias, ver o ranking e o telão — sem
tocar na campanha real.

Regras:

* a cópia leva a configuração, as estações, as perguntas (com gabaritos e
  jogos) e o catálogo de medalhas; nada de participação;
* nasce publicada, com **todas as estações abertas na hora** (pedido do
  cliente), e inscreve só a gestão ativa;
* nenhum colaborador é inscrito nela nem a vê: a jornada, o passaporte, as
  notificações e o ranking dele resolvem só a campanha real
  (``campanhas.campanha_do_participante`` e ``permissoes.participa_da``);
* "Recomeçar" apaga a participação do teste e abre tudo de novo; "Excluir"
  apaga o teste inteiro. As duas ações recusam qualquer campanha que não seja
  de teste — o histórico de uma campanha real nunca é apagado por aqui;
* uma campanha real tem no máximo uma cópia de teste por vez.

As imagens das perguntas não são duplicadas no disco: a cópia aponta para os
mesmos arquivos, e ao excluir o teste só sai do disco o que nenhuma outra
pergunta usa (``campanhas.arquivos_sem_uso``).
"""

from __future__ import annotations

import copy
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.erros import Conflito
from app.core.tempo import agora_utc, hoje_local
from app.models.campanha import Campanha, DesafioDiario, Estacao, Inscricao, Passaporte
from app.models.enums import StatusCampanha, StatusConteudo
from app.models.gamificacao import (
    Conquista,
    ConquistaUsuario,
    ElegibilidadePremiacao,
    Notificacao,
)
from app.models.partida import Partida
from app.models.pontuacao import HistoricoRanking, LancamentoPonto, RankingHomologado
from app.models.questao import Alternativa, Questao, RegiaoInterativa
from app.models.resposta import ProgressoEstacao, RascunhoResposta, Resposta
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario
from app.services import campanhas

PREFIXO_NOME = "TESTE — "
# O teste fica aberto por este tempo a partir de hoje; dá para estender na
# tela da campanha, como qualquer outra.
DIAS_DE_TESTE = 30

# Colunas da campanha que a cópia herda. Ficam de fora: identificação, status,
# homologação, autoria, datas e a própria marca de teste.
CAMPOS_COPIADOS = (
    "tema",
    "subtitulo",
    "hashtag",
    "descricao",
    "mensagem_inicial",
    "mensagem_final",
    "curiosidade_encerramento",
    "curiosidade_aquecimento",
    "logo_path",
    "cor_primaria",
    "cor_secundaria",
    "cor_destaque",
    "politica_atraso",
    "permite_resposta_atrasada",
    "pontuacao_maxima_sugestao",
    "sugestoes_ate",
    "permite_revisao",
    "ranking_por_setor",
    "ranking_por_turno",
    "exibe_setor_no_ranking",
    "telao_publico",
    "posicoes_podio",
    "premiacao_habilitada",
)


def teste_de(db: Session, origem: Campanha) -> Campanha | None:
    """A cópia de teste desta campanha, se existir."""
    return db.scalar(
        select(Campanha).where(
            Campanha.eh_teste.is_(True), Campanha.campanha_origem_id == origem.id
        )
    )


def garantir_teste(campanha: Campanha) -> None:
    """Recusa qualquer ação destrutiva sobre uma campanha real."""
    if not campanha.eh_teste:
        raise Conflito(
            "Esta ação só vale para campanha de teste. A campanha real nunca tem "
            "a participação apagada."
        )


# --------------------------------------------------------------------------
# Criar
# --------------------------------------------------------------------------
def criar(db: Session, *, autor: Usuario, origem: Campanha) -> Campanha:
    """Copia a campanha real para um teste aberto, só da gestão."""
    if origem.eh_teste:
        raise Conflito("Esta já é uma campanha de teste.")
    if teste_de(db, origem) is not None:
        raise Conflito(
            "Esta campanha já tem um ambiente de teste. Use \"Recomeçar teste\" "
            "para zerar, ou exclua o teste antes de criar outro."
        )
    estacoes = campanhas.listar_estacoes(db, origem.id)
    if not estacoes:
        raise Conflito("A campanha ainda não tem estações para copiar.")

    hoje = hoje_local()
    teste = Campanha(
        nome=(PREFIXO_NOME + origem.nome)[:160],
        data_inicio=hoje,
        data_fim=hoje + timedelta(days=DIAS_DE_TESTE),
        status=StatusCampanha.PUBLICADA,
        criado_por_id=autor.id,
        eh_teste=True,
        campanha_origem_id=origem.id,
        **{campo: getattr(origem, campo) for campo in CAMPOS_COPIADOS},
    )
    db.add(teste)
    db.flush()
    campanhas.vincular_gestor(db, teste, autor, responsavel=True)

    _copiar_medalhas(db, origem, teste)
    for estacao in estacoes:
        _copiar_estacao(db, origem, teste, estacao, autor)

    campanhas.inscrever_ativos(db, teste)
    db.flush()
    return teste


def _copiar_medalhas(db: Session, origem: Campanha, teste: Campanha) -> None:
    for medalha in db.scalars(select(Conquista).where(Conquista.campanha_id == origem.id)):
        db.add(
            Conquista(
                campanha_id=teste.id,
                codigo=medalha.codigo,
                nome=medalha.nome,
                descricao=medalha.descricao,
                icone=medalha.icone,
                cor=medalha.cor,
                criterio=medalha.criterio,
                config=copy.deepcopy(medalha.config),
                pontos_extras=medalha.pontos_extras,
                ordem=medalha.ordem,
                ativa=medalha.ativa,
            )
        )


def _copiar_estacao(
    db: Session, origem: Campanha, teste: Campanha, estacao: Estacao, autor: Usuario
) -> None:
    nova = Estacao(
        campanha_id=teste.id,
        ordem=estacao.ordem,
        nome=estacao.nome,
        atitude=estacao.atitude,
        descricao=estacao.descricao,
        mensagem_educativa=estacao.mensagem_educativa,
        curiosidade=estacao.curiosidade,
        icone=estacao.icone,
        ativa=estacao.ativa,
        tempo_limite_segundos=estacao.tempo_limite_segundos,
    )
    db.add(nova)
    db.flush()

    desafio = estacao.desafio
    if desafio is not None:
        db.add(
            DesafioDiario(
                estacao_id=nova.id,
                campanha_id=teste.id,
                dia=desafio.dia,
                # Todas abertas na hora, sem data de encerramento.
                liberar_em=agora_utc() - timedelta(minutes=1),
                encerrar_em=None,
                aceita_resposta_atrasada=desafio.aceita_resposta_atrasada,
                mensagem_apresentacao=desafio.mensagem_apresentacao,
                feedback_educativo=desafio.feedback_educativo,
                pontuacao_maxima=desafio.pontuacao_maxima,
            )
        )

    questoes = db.scalars(
        select(Questao)
        .where(
            Questao.campanha_id == origem.id,
            Questao.estacao_id == estacao.id,
            Questao.status != StatusConteudo.ARQUIVADA,
        )
        .order_by(Questao.ordem, Questao.id)
    )
    for questao in questoes:
        _copiar_questao(db, teste, nova, questao, autor)


def _copiar_questao(
    db: Session, teste: Campanha, estacao: Estacao, questao: Questao, autor: Usuario
) -> None:
    nova = Questao(
        campanha_id=teste.id,
        estacao_id=estacao.id,
        tipo=questao.tipo,
        titulo=questao.titulo,
        enunciado=questao.enunciado,
        instrucoes=questao.instrucoes,
        ordem=questao.ordem,
        obrigatoria=questao.obrigatoria,
        pontuacao_maxima=questao.pontuacao_maxima,
        config=copy.deepcopy(questao.config),
        conteudo_jogo=copy.deepcopy(questao.conteudo_jogo),
        feedback_correto=questao.feedback_correto,
        feedback_incorreto=questao.feedback_incorreto,
        explicacao=questao.explicacao,
        imagem_path=questao.imagem_path,
        video_url=questao.video_url,
        status=questao.status,
        versao=1,
        revisar_sgq=questao.revisar_sgq,
        nota_revisao=questao.nota_revisao,
        criado_por_id=autor.id,
        publicado_em=questao.publicado_em,
    )
    db.add(nova)
    db.flush()
    for alternativa in questao.alternativas:
        db.add(
            Alternativa(
                questao_id=nova.id,
                ordem=alternativa.ordem,
                texto=alternativa.texto,
                texto_par=alternativa.texto_par,
                imagem_path=alternativa.imagem_path,
                correta=alternativa.correta,
                posicao_correta=alternativa.posicao_correta,
                peso=alternativa.peso,
                feedback=alternativa.feedback,
            )
        )
    for regiao in questao.regioes:
        db.add(
            RegiaoInterativa(
                questao_id=nova.id,
                ordem=regiao.ordem,
                forma=regiao.forma,
                x=regiao.x,
                y=regiao.y,
                raio=regiao.raio,
                largura=regiao.largura,
                altura=regiao.altura,
                rotulo=regiao.rotulo,
                descricao=regiao.descricao,
                explicacao=regiao.explicacao,
                pontos=regiao.pontos,
            )
        )


# --------------------------------------------------------------------------
# Recomeçar e excluir
# --------------------------------------------------------------------------
def _apagar_participacao(db: Session, teste: Campanha) -> dict[str, int]:
    """Apaga tudo o que a gestão produziu jogando o teste.

    A ordem respeita as chaves: o ledger e o histórico antes das respostas, as
    respostas antes das perguntas (que a resposta trava). Revisões e
    avaliações de ideia saem junto, pelas chaves em cascata.
    """
    garantir_teste(teste)
    apagados: dict[str, int] = {}
    for rotulo, modelo in (
        ("lançamentos de pontos", LancamentoPonto),
        ("fotos do ranking", HistoricoRanking),
        ("ranking homologado", RankingHomologado),
        ("elegibilidade", ElegibilidadePremiacao),
        ("medalhas", ConquistaUsuario),
        ("notificações", Notificacao),
        ("rascunhos", RascunhoResposta),
        ("ideias", Sugestao),
        ("respostas", Resposta),
        ("partidas", Partida),
        ("progresso", ProgressoEstacao),
        ("passaportes", Passaporte),
        ("inscrições", Inscricao),
    ):
        resultado = db.execute(delete(modelo).where(modelo.campanha_id == teste.id))
        apagados[rotulo] = resultado.rowcount or 0
    db.flush()
    return apagados


def recomecar(db: Session, teste: Campanha) -> dict[str, int]:
    """Zera o teste: sem participação, tudo aberto de novo, gestão inscrita."""
    apagados = _apagar_participacao(db, teste)
    teste.status = StatusCampanha.PUBLICADA
    teste.homologada_em = None
    teste.homologada_por_id = None
    hoje = hoje_local()
    if teste.data_fim < hoje:
        teste.data_fim = hoje + timedelta(days=DIAS_DE_TESTE)
    # Grava antes do UPDATE em massa e do expire_all, que descartaria o que
    # ainda não foi para o banco.
    db.flush()
    db.execute(
        update(DesafioDiario)
        .where(DesafioDiario.campanha_id == teste.id)
        .values(
            liberar_em=agora_utc() - timedelta(minutes=1),
            encerrar_em=None,
            liberado_manualmente_em=None,
            bloqueado_manualmente_em=None,
        )
    )
    db.expire_all()
    campanhas.inscrever_ativos(db, teste)
    db.flush()
    return apagados


def excluir(db: Session, teste: Campanha) -> list[str]:
    """Apaga o teste inteiro. Devolve as imagens para o chamador conferir.

    O chamador apaga do disco, depois do commit, só o que
    ``campanhas.arquivos_sem_uso`` disser que ninguém mais usa — as imagens
    são as mesmas da campanha real.
    """
    _apagar_participacao(db, teste)
    caminhos = set(
        db.scalars(
            select(Questao.imagem_path).where(
                Questao.campanha_id == teste.id, Questao.imagem_path.isnot(None)
            )
        )
    )
    caminhos |= set(
        db.scalars(
            select(Alternativa.imagem_path)
            .join(Questao, Questao.id == Alternativa.questao_id)
            .where(Questao.campanha_id == teste.id, Alternativa.imagem_path.isnot(None))
        )
    )
    db.delete(teste)
    db.flush()
    return sorted(caminhos)
