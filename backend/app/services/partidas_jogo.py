"""Partidas das estações-jogo: começar, jogar, terminar e encerrar abandonadas.

O motor de cada jogo (``services.jogos``) decide a regra; aqui fica o resto:
a partida única, o horário do servidor em cada jogada, a trilha de jogadas
e a gravação do resultado pelo mesmo caminho das perguntas (resposta, ledger,
progresso, passaporte e carimbos).
"""

from __future__ import annotations

import copy
import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import settings
from app.core.erros import Conflito
from app.core.tempo import agora_utc
from app.models.campanha import Campanha, Estacao
from app.models.enums import StatusConteudo, TipoQuestao
from app.models.partida import Partida
from app.models.questao import Questao
from app.models.usuario import Usuario
from app.services import calendario, cronometro, partidas, respostas
from app.services.correcao import ResultadoCorrecao
from app.services.jogos import motor_de
from app.services.permissoes import participa_da

# Teto de jogadas guardadas por partida: protege o banco de uma tela com
# defeito (ou de um robô) mandando jogadas sem parar.
MAX_EVENTOS = 400


@dataclass(slots=True)
class Jogada:
    retorno: dict[str, Any]
    visivel: dict[str, Any]
    encerrada: bool
    registro: respostas.RespostaRegistrada | None = None


def questao_do_jogo(db: Session, estacao_id: int) -> Questao | None:
    """A pergunta-jogo publicada da estação, se a estação for um jogo."""
    for questao in db.scalars(
        select(Questao)
        .where(Questao.estacao_id == estacao_id, Questao.status == StatusConteudo.PUBLICADA)
        .order_by(Questao.ordem, Questao.id)
    ):
        if questao.tipo.e_jogo:
            return questao
    return None


def _semente(partida: Partida) -> str:
    """Semente estável e não adivinhável (embaralhar as cartas, por exemplo).

    Usada uma vez, ao pôr o jogo na partida. Leva o começo da partida: uma
    estação recomeçada pela gestão sorteia de novo (casos da Melhoria em
    Cadeia, ordem das opções), em vez de repetir a mesma partida.
    """
    texto = (
        f"jogo:{partida.campanha_id}:{partida.usuario_id}:{partida.estacao_id}:"
        f"{partida.iniciada_em.isoformat() if partida.iniciada_em else ''}"
    )
    return hmac.new(settings.secret_key.encode(), texto.encode(), hashlib.sha256).hexdigest()


def preparar(db: Session, partida: Partida, questao: Questao, agora: datetime) -> None:
    """Põe o jogo na partida, se ela ainda não tem (ex.: começou pela Ideia que Vale)."""
    if partida.questao_id == questao.id and partida.estado:
        return
    motor = motor_de(questao.tipo)
    partida.questao_id = questao.id
    estado = motor.iniciar(questao.conteudo_jogo or {}, _semente(partida), agora)
    if questao.tipo is TipoQuestao.CENA_COM_ERROS:
        estado["cenas_bloqueadas"] = _cenas_bloqueadas(db, partida, questao)
    partida.estado = estado
    flag_modified(partida, "estado")


def _cenas_bloqueadas(db: Session, partida: Partida, questao: Questao) -> list[str]:
    """Olhar de Qualidade recomeçado: a cena já jogada não volta.

    Quem jogou o Escritório recebe a Fábrica, e vice-versa. Se a pessoa já
    jogou todas (recomeçou mais de uma vez), fica bloqueada só a última, para
    sempre haver uma cena a escolher.
    """
    from app.services.recomecar_estacao import cenas_ja_jogadas

    jogadas = cenas_ja_jogadas(db, partida.campanha_id, partida.usuario_id, partida.estacao_id)
    if not jogadas:
        return []
    todas = {cena["codigo"] for cena in (questao.conteudo_jogo or {}).get("cenas", [])}
    bloqueadas = set(jogadas) & todas
    if bloqueadas >= todas:
        bloqueadas = {jogadas[-1]}
    return sorted(bloqueadas)


def comecar(
    db: Session, *, campanha: Campanha, usuario: Usuario, estacao: Estacao
) -> tuple[Partida, Questao | None]:
    agora = agora_utc()
    questao = questao_do_jogo(db, estacao.id)
    partida, nova = partidas.comecar(
        db,
        campanha=campanha,
        usuario=usuario,
        estacao=estacao,
        questao_id=questao.id if questao else None,
        agora=agora,
    )
    if questao is not None and partida.encerrada_em is None:
        ja_tinha_jogo = partida.questao_id == questao.id and bool(partida.estado)
        preparar(db, partida, questao, agora)
        # O relógio corre do começo do jogo. Na Melhoria em Cadeia a partida
        # pode ter sido aberta antes pela Ideia que Vale, que fica fora do tempo.
        if not ja_tinha_jogo:
            cronometro.iniciar(partida, estacao, agora)
    elif questao is None and nova:
        cronometro.iniciar(partida, estacao, agora)
    return partida, questao


def visivel(partida: Partida, questao: Questao, agora: datetime | None = None) -> dict[str, Any]:
    motor = motor_de(questao.tipo)
    return motor.visivel(questao.conteudo_jogo or {}, partida.estado, agora or agora_utc())


def jogar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    estacao: Estacao,
    acao: dict[str, Any],
) -> Jogada:
    partida = partidas.obter(db, campanha.id, usuario.id, estacao.id)
    if partida is None:
        raise Conflito("Clique em Começar para abrir a partida desta estação.")
    if partida.encerrada_em is not None:
        raise Conflito("Esta partida já terminou. Vale só a primeira partida.")
    questao = db.get(Questao, partida.questao_id) if partida.questao_id else None
    if questao is None or not questao.tipo.e_jogo:
        raise Conflito("Esta estação não é um jogo.")
    if len(partida.eventos or []) >= MAX_EVENTOS:
        raise Conflito("Jogadas demais nesta partida. Procure a gestão da qualidade.")

    agora = agora_utc()
    # Acabou o tempo: a jogada não vale. Quem encerra a partida (com o último
    # progresso) é a próxima abertura da estação (cronometro.fechar_se_esgotou).
    if cronometro.esgotado(partida, agora):
        raise Conflito(cronometro.MENSAGEM_ESGOTADO)
    motor = motor_de(questao.tipo)
    conteudo = questao.conteudo_jogo or {}
    estado = copy.deepcopy(partida.estado)
    retorno = motor.jogar(conteudo, estado, acao, agora)

    partida.estado = estado
    partida.eventos = [*(partida.eventos or []), {"em": agora.isoformat(), "acao": acao}]
    partida.atualizada_em = agora
    flag_modified(partida, "estado")
    flag_modified(partida, "eventos")

    registro = None
    if motor.terminou(estado):
        registro = finalizar(
            db,
            campanha=campanha,
            usuario=usuario,
            estacao=estacao,
            partida=partida,
            questao=questao,
            agora=agora,
            motivo=partidas.MOTIVO_CONCLUIDA,
        )
    return Jogada(
        retorno=retorno,
        visivel=motor.visivel(conteudo, partida.estado, agora),
        encerrada=partida.encerrada_em is not None,
        registro=registro,
    )


def finalizar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    estacao: Estacao,
    partida: Partida,
    questao: Questao,
    agora: datetime,
    motivo: str,
) -> respostas.RespostaRegistrada:
    """Grava o resultado do jogo como a resposta da pergunta-jogo."""
    motor = motor_de(questao.tipo)
    conteudo = questao.conteudo_jogo or {}
    # Tempo esgotado conta como abandonada: vale o último progresso.
    pontos = motor.pontos(
        conteudo,
        partida.estado,
        agora,
        abandonada=motivo in (partidas.MOTIVO_ABANDONADA, partidas.MOTIVO_TEMPO_ESGOTADO),
    )
    pontos = min(pontos, questao.pontuacao_maxima)
    desafio = respostas.obter_desafio(db, estacao.id)
    if desafio is None:  # pragma: no cover - estação jogável sempre tem calendário
        raise Conflito("Esta estação não tem data de liberação definida.")

    # O atraso conta do começo da partida: é a "primeira resposta" do jogo.
    estado = calendario.estado(desafio, campanha, partida.iniciada_em)
    detalhe = motor.detalhe(conteudo, partida.estado)
    # O motor que sabe por que o jogo acabou (o Olhar de Qualidade grava
    # todos_encontrados, cliques_esgotados ou finalizado_pelo_colaborador)
    # fica com o motivo dele; senão, vale o da partida (concluida, abandonada).
    detalhe["motivo_fim"] = detalhe.get("motivo_fim") or motivo
    partidas.encerrar(partida, motivo, agora)
    return respostas.gravar_resposta(
        db,
        campanha=campanha,
        usuario=usuario,
        questao=questao,
        estacao=estacao,
        conteudo={"partida_id": partida.id, "jogadas": len(partida.eventos or [])},
        resultado=ResultadoCorrecao(
            pontuacao_bruta=pontos,
            correta=pontos >= questao.pontuacao_maxima,
            detalhe=detalhe,
        ),
        estado=estado,
        instante=partida.iniciada_em,
        partida=partida,
    )


def encerrar_abandonadas(db: Session, campanha: Campanha) -> int:
    """Fecha as partidas de jogo em aberto com o último progresso.

    Usado na homologação: quem fechou a página no meio fica com o que fez
    (dossiê, seção 4). No Contra o Relógio, partida sem fim vale 0.
    """
    agora = agora_utc()
    total = 0
    abertas = db.scalars(
        select(Partida).where(
            Partida.campanha_id == campanha.id,
            Partida.encerrada_em.is_(None),
            Partida.questao_id.isnot(None),
        )
    ).all()
    for partida in abertas:
        questao = db.get(Questao, partida.questao_id)
        usuario = db.get(Usuario, partida.usuario_id)
        estacao = db.get(Estacao, partida.estacao_id)
        if questao is None or usuario is None or estacao is None or not partida.estado:
            partidas.encerrar(partida, partidas.MOTIVO_ABANDONADA, agora)
            continue
        if not participa_da(usuario, campanha):
            partidas.encerrar(partida, partidas.MOTIVO_ABANDONADA, agora)
            continue
        if respostas.resposta_existente(db, campanha.id, usuario.id, questao.id) is not None:
            partidas.encerrar(partida, partidas.MOTIVO_ABANDONADA, agora)
            continue
        finalizar(
            db,
            campanha=campanha,
            usuario=usuario,
            estacao=estacao,
            partida=partida,
            questao=questao,
            agora=agora,
            motivo=partidas.MOTIVO_ABANDONADA,
        )
        total += 1
    db.flush()
    return total
