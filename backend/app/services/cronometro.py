"""Tempo por estação (pedido do cliente, 07/12/2026).

A gestão (Superadmin e Gestor) define em cada estação o tempo que quiser
(no começo era até 2 minutos; o teto saiu a pedido do cliente). Regras:

* o relógio começa no "Começar" da partida (nas estações-jogo, quando o jogo
  começa; na Melhoria em Cadeia, a Ideia que Vale fica fora do tempo);
* o limite que vale fica gravado na partida: mudar a estação depois não muda
  uma partida já começada. Por isso o tempo só pode ser definido ou mudado
  enquanto a estação não tem nenhuma partida, para valer igual para todos;
* quem decide é o horário do servidor, com uma tolerância curta para a rede;
* acabou o tempo, a estação encerra e vale o que foi feito: nas perguntas,
  as respondidas; nos jogos, o último progresso (como uma partida abandonada);
* o encerramento é feito na próxima vez que a pessoa abre a estação, joga ou
  responde, e na homologação, para quem fechou a página;
* no ranking, o tempo somado nas estações com tempo é critério de desempate
  depois das estações com nota máxima (menos tempo, melhor). Estação com
  tempo que a pessoa não jogou conta o tempo inteiro, mas só depois que ela
  abre: estação que ainda vai abrir fica fora da soma (08/12/2026).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, ErroDominio
from app.core.tempo import agora_utc
from app.models.campanha import Campanha, DesafioDiario, Estacao
from app.models.partida import Partida
from app.models.usuario import Usuario
from app.services import partidas
from app.services.calendario import liberado_em

LIMITE_MINIMO = 10
# Sem teto de negócio: quem decide o tempo é o gestor (pedido de 07/12/2026,
# que derrubou o limite de 2 minutos). As 24 horas só barram erro de digitação.
LIMITE_MAXIMO = 24 * 60 * 60
# Uma jogada que saiu do navegador no último segundo ainda vale.
TOLERANCIA = timedelta(seconds=3)
CENTESIMO = Decimal("0.01")

MENSAGEM_ESGOTADO = "O tempo desta estação acabou. Vale o que você fez até aqui."


# --------------------------------------------------------------------------
# Configuração (gestão)
# --------------------------------------------------------------------------
def tem_partida(db: Session, estacao_id: int) -> bool:
    return bool(
        db.scalar(select(func.count(Partida.id)).where(Partida.estacao_id == estacao_id))
    )


def definir_limite(db: Session, estacao: Estacao, segundos: int | None) -> None:
    if segundos is not None and not LIMITE_MINIMO <= segundos <= LIMITE_MAXIMO:
        raise ErroDominio(
            f"O tempo da estação vai de {LIMITE_MINIMO} segundos a 24 horas."
        )
    if segundos == estacao.tempo_limite_segundos:
        return
    if tem_partida(db, estacao.id):
        raise Conflito(
            "Esta estação já tem partida começada: o tempo não pode mudar, para valer "
            "igual para todos os participantes."
        )
    estacao.tempo_limite_segundos = segundos


# --------------------------------------------------------------------------
# Relógio da partida
# --------------------------------------------------------------------------
def iniciar(partida: Partida, estacao: Estacao, agora: datetime) -> None:
    """Liga o relógio da partida, se a estação tem tempo e ele ainda não correu."""
    if not estacao.tempo_limite_segundos or partida.cronometro_desde is not None:
        return
    if partida.encerrada_em is not None:
        return
    partida.tempo_limite_segundos = estacao.tempo_limite_segundos
    partida.cronometro_desde = agora


def prazo(partida: Partida) -> datetime | None:
    if not partida.tempo_limite_segundos or partida.cronometro_desde is None:
        return None
    return partida.cronometro_desde + timedelta(seconds=partida.tempo_limite_segundos)


def esgotado(partida: Partida, agora: datetime | None = None) -> bool:
    """O tempo acabou (com a tolerância) numa partida ainda aberta, ou já fechou por tempo."""
    if partida.motivo_fim == partidas.MOTIVO_TEMPO_ESGOTADO:
        return True
    fim = prazo(partida)
    if fim is None or partida.encerrada_em is not None:
        return False
    return (agora or agora_utc()) > fim + TOLERANCIA


def restante(partida: Partida, agora: datetime | None = None) -> Decimal | None:
    """Segundos que faltam (para a tela); vazio se a partida não tem tempo."""
    fim = prazo(partida)
    if fim is None:
        return None
    if partida.encerrada_em is not None:
        return Decimal("0.00")
    segundos = (fim - (agora or agora_utc())).total_seconds()
    return max(Decimal("0"), Decimal(str(segundos))).quantize(CENTESIMO)


def tempo_gasto(partida: Partida, agora: datetime | None = None) -> Decimal | None:
    """Quanto do tempo a partida usou, nunca acima do limite."""
    fim = prazo(partida)
    if fim is None or partida.cronometro_desde is None:
        return None
    ate = min(partida.encerrada_em or agora or agora_utc(), fim)
    segundos = max(0.0, (ate - partida.cronometro_desde).total_seconds())
    return Decimal(str(segundos)).quantize(CENTESIMO)


# --------------------------------------------------------------------------
# Encerrar quando o tempo acaba
# --------------------------------------------------------------------------
def fechar_se_esgotou(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    estacao: Estacao,
    partida: Partida | None = None,
    agora: datetime | None = None,
) -> bool:
    """Encerra a partida cujo tempo acabou. Devolve se encerrou agora.

    Jogo: grava o resultado com o último progresso. Perguntas: a estação
    conclui com as respondidas (as outras ficam sem pontos).
    """
    # Importados aqui: respostas e partidas_jogo dependem deste módulo.
    from app.models.questao import Questao
    from app.services import conquistas, partidas_jogo, respostas

    partida = partida or partidas.obter(db, campanha.id, usuario.id, estacao.id)
    if partida is None or partida.encerrada_em is not None:
        return False
    instante = agora or agora_utc()
    fim = prazo(partida)
    if fim is None or instante <= fim + TOLERANCIA:
        return False

    questao = db.get(Questao, partida.questao_id) if partida.questao_id else None
    if questao is not None and questao.tipo.e_jogo and partida.estado:
        if respostas.resposta_existente(db, campanha.id, usuario.id, questao.id) is None:
            partidas_jogo.finalizar(
                db,
                campanha=campanha,
                usuario=usuario,
                estacao=estacao,
                partida=partida,
                questao=questao,
                agora=fim,
                motivo=partidas.MOTIVO_TEMPO_ESGOTADO,
            )
        partidas.encerrar(partida, partidas.MOTIVO_TEMPO_ESGOTADO, fim)
        return True

    partidas.encerrar(partida, partidas.MOTIVO_TEMPO_ESGOTADO, fim)
    progresso = respostas.atualizar_progresso(db, campanha, usuario, estacao)
    if progresso.concluido_em is None:
        progresso.concluido_em = fim
    respostas.atualizar_passaporte(db, campanha, usuario)
    conquistas.avaliar(db, campanha, usuario)
    db.flush()
    return True


def fechar_esgotadas(db: Session, campanha: Campanha, agora: datetime | None = None) -> int:
    """Na homologação: encerra as partidas com tempo que ficaram abertas."""
    instante = agora or agora_utc()
    total = 0
    abertas = db.scalars(
        select(Partida).where(
            Partida.campanha_id == campanha.id,
            Partida.encerrada_em.is_(None),
            Partida.cronometro_desde.isnot(None),
        )
    ).all()
    for partida in abertas:
        usuario = db.get(Usuario, partida.usuario_id)
        estacao = db.get(Estacao, partida.estacao_id)
        if usuario is None or estacao is None:
            continue
        if fechar_se_esgotou(
            db, campanha=campanha, usuario=usuario, estacao=estacao, partida=partida,
            agora=instante,
        ):
            total += 1
    db.flush()
    return total


# --------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------
def _limites_que_contam(
    db: Session, campanha_id: int, instante: datetime
) -> dict[int, int]:
    """Estações ativas com tempo cujo dia já chegou (id → limite em segundos).

    Estação que ainda vai abrir fica fora da soma (pedido de 08/12/2026): antes
    ela entrava com o tempo inteiro para todos, o que não mudava a ordem, mas
    deixava o tempo mostrado maior que o jogado. Vale a data de liberação
    (antecipada pela gestão, se for o caso); o bloqueio manual não tira da
    soma uma estação que já abriu, para o tempo de quem jogou não sumir.
    """
    linhas = db.execute(
        select(Estacao.id, Estacao.tempo_limite_segundos, DesafioDiario)
        .join(DesafioDiario, DesafioDiario.estacao_id == Estacao.id)
        .where(
            Estacao.campanha_id == campanha_id,
            Estacao.ativa.is_(True),
            Estacao.tempo_limite_segundos.isnot(None),
        )
    ).all()
    return {
        estacao_id: limite
        for estacao_id, limite, desafio in linhas
        if instante >= liberado_em(desafio)
    }


def tempos(db: Session, campanha_id: int, agora: datetime | None = None) -> dict[int, Decimal]:
    """Tempo somado de cada participante nas estações com tempo (o critério).

    Só entram as estações com tempo que já abriram (``_limites_que_contam``).
    Vazio se nenhuma delas existe. Quem não jogou uma estação com tempo já
    aberta (ou jogou sem relógio) conta o tempo inteiro dela. Fica de fora do
    dicionário quem não tem partida nenhuma nessas estações: o ranking conta o
    total das estações para essa pessoa.
    """
    instante = agora or agora_utc()
    limites = _limites_que_contam(db, campanha_id, instante)
    if not limites:
        return {}
    gastos: dict[int, dict[int, Decimal]] = {}
    for partida in db.scalars(
        select(Partida).where(
            Partida.campanha_id == campanha_id, Partida.estacao_id.in_(limites)
        )
    ):
        gasto = tempo_gasto(partida, instante)
        if gasto is not None:
            gastos.setdefault(partida.usuario_id, {})[partida.estacao_id] = gasto
    return {
        usuario_id: sum(
            (por_estacao.get(estacao_id, Decimal(limite)) for estacao_id, limite in limites.items()),
            Decimal("0"),
        ).quantize(CENTESIMO)
        for usuario_id, por_estacao in gastos.items()
    }


def tempo_total_maximo(
    db: Session, campanha_id: int, agora: datetime | None = None
) -> Decimal | None:
    """O tempo de quem não jogou nenhuma estação com tempo já aberta (todas inteiras)."""
    total = sum(_limites_que_contam(db, campanha_id, agora or agora_utc()).values())
    return Decimal(total).quantize(CENTESIMO) if total else None
