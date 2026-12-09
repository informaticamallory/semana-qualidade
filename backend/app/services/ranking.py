"""Ranking da campanha (seções 14 e 15).

O ranking é **sempre derivado** do ledger ``lancamentos_pontos``. Nenhum total
é guardado como campo mutável, então não existe o risco de o ranking divergir
dos lançamentos que o originaram.

Só entram pontos confirmados: sugestões e respostas descritivas aguardando
avaliação não aparecem somadas (seção 14.6).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito
from app.models.campanha import Campanha, Estacao, Passaporte
from app.models.enums import OrigemPonto, TipoQuestao
from app.models.organizacao import Setor
from app.models.pontuacao import HistoricoRanking, LancamentoPonto, RankingHomologado
from app.models.questao import Questao
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.usuario import Usuario
from app.services import cronometro, partidas, resultado_oculto
from app.services.campanhas import consulta_participantes

# Padrão quando a campanha não define outro valor.
LIMITE_PODIO = 3
CENTAVO = Decimal("0.01")


@dataclass(slots=True)
class LinhaRanking:
    """Uma posição no ranking, com tudo que o desempate usou."""

    posicao: int
    usuario: Usuario
    pontos_total: Decimal
    pontos_objetivos: Decimal
    pontos_sugestoes: Decimal
    concluido_em: datetime | None
    estacoes_concluidas: int = 0
    notas_maximas: int = 0
    # Itens afetados no Contra o Relógio; None para quem não jogou.
    itens_afetados: Decimal | None = None
    # Tempo somado nas estações com tempo (segundos); None se nenhuma tem.
    tempo_segundos: Decimal | None = None
    posicao_anterior: int | None = None
    desempate_por_sorteio: bool = False

    @property
    def variacao(self) -> int | None:
        """Quantas posições subiu (positivo) ou desceu (negativo)."""
        if self.posicao_anterior is None:
            return None
        return self.posicao_anterior - self.posicao


# --------------------------------------------------------------------------
# Consulta base
# --------------------------------------------------------------------------
def _consulta_totais(campanha_id: int, ocultas: set[int] | None = None) -> Select:
    """Totais por participante, separados por natureza do ponto.

    ``ocultas``: estações com o resultado só depois do fechamento
    (services.resultado_oculto); os pontos delas esperam o fechamento.

    Um lançamento de AJUSTE herda a natureza do que ele corrige: ajuste ligado
    a uma resposta conta como objetivo, ligado a uma sugestão conta como
    sugestão. Sem isso, uma revisão mudaria o critério de desempate.
    """
    objetivos = case(
        (
            (LancamentoPonto.origem == OrigemPonto.QUESTAO)
            | (
                (LancamentoPonto.origem == OrigemPonto.AJUSTE)
                & LancamentoPonto.resposta_id.isnot(None)
            ),
            LancamentoPonto.pontos,
        ),
        else_=0,
    )
    sugestoes = case(
        (
            (LancamentoPonto.origem == OrigemPonto.SUGESTAO)
            | (
                (LancamentoPonto.origem == OrigemPonto.AJUSTE)
                & LancamentoPonto.sugestao_id.isnot(None)
            ),
            LancamentoPonto.pontos,
        ),
        else_=0,
    )

    return (
        select(
            LancamentoPonto.usuario_id.label("usuario_id"),
            func.coalesce(func.sum(LancamentoPonto.pontos), 0).label("total"),
            func.coalesce(func.sum(objetivos), 0).label("objetivos"),
            func.coalesce(func.sum(sugestoes), 0).label("sugestoes"),
        )
        .where(
            LancamentoPonto.campanha_id == campanha_id,
            resultado_oculto.condicao_lancamento(ocultas or set()),
        )
        .group_by(LancamentoPonto.usuario_id)
    )


def _chave_desempate(linha: LinhaRanking) -> tuple:
    """Ordem do dossiê SDQ26 (seção 6), aprovada pela Qualidade.

    1. Maior pontuação total
    2. Mais estações concluídas
    3. Mais estações com a nota máxima (o "100" do dossiê)
    4. Menos tempo somado nas estações com tempo (pedido do cliente,
       07/12/2026; services.cronometro). Vem depois das estações concluídas:
       antes, quem fez menos estações somaria menos tempo
    5. Menos itens afetados no Contra o Relógio (quem não jogou fica atrás)
    6. Persistindo o empate, mesma colocação: no pódio, quem decide é o
       sorteio registrado na homologação (``aplicar_sorteios``)
    7. Identificador interno, só para a ordenação ficar estável

    O tempo é o de duração da partida, não a hora do dia: não há critério de
    "quem concluiu primeiro", que penalizaria os turnos da fábrica.
    """
    sem_relogio = linha.itens_afetados is None
    itens = linha.itens_afetados if linha.itens_afetados is not None else Decimal("0")

    return (
        -linha.pontos_total,
        -linha.estacoes_concluidas,
        -linha.notas_maximas,
        linha.tempo_segundos if linha.tempo_segundos is not None else Decimal("0"),
        sem_relogio,
        itens,
        linha.usuario.id,
    )


def _chave_empate(linha: LinhaRanking) -> tuple:
    """Mesma chave sem o identificador: define quem divide a colocação."""
    return _chave_desempate(linha)[:-1]


# --------------------------------------------------------------------------
# Critérios de desempate
# --------------------------------------------------------------------------
def estacoes_concluidas(db: Session, campanha_id: int) -> dict[int, int]:
    """Quantas estações ativas cada participante concluiu.

    No dossiê, "estação concluída = partida iniciada": quem começou a partida
    e fechou a página conta a estação, com o último progresso. Também conta
    quem concluiu sem partida registrada (respostas anteriores às partidas).
    A Melhoria em Cadeia só conta com o jogo começado e a ideia enviada.
    """
    ativas = set(
        db.scalars(
            select(Estacao.id).where(Estacao.campanha_id == campanha_id, Estacao.ativa.is_(True))
        )
    )
    pares = partidas.estacoes_iniciadas(db, campanha_id)
    pares |= set(
        db.execute(
            select(ProgressoEstacao.usuario_id, ProgressoEstacao.estacao_id).where(
                ProgressoEstacao.campanha_id == campanha_id,
                ProgressoEstacao.concluido_em.isnot(None),
            )
        ).all()
    )

    resultado: dict[int, int] = defaultdict(int)
    for usuario_id, estacao_id in pares:
        if estacao_id in ativas:
            resultado[usuario_id] += 1
    return dict(resultado)


def notas_maximas(
    db: Session, campanha_id: int, ocultas: set[int] | None = None
) -> dict[int, int]:
    """Em quantas estações cada participante fez a pontuação máxima.

    Conta a estação concluída, sem resposta aguardando avaliação, em que a soma
    das notas finais alcança a soma das notas máximas das perguntas
    respondidas. Na SDQ26 cada estação vale 100: é a "pontuação 100" do dossiê.
    A nota da Ideia que Vale não entra: o critério mede as respostas, e a ideia
    é avaliada pela organização, sem gabarito.
    """
    concluidas = set(
        db.execute(
            select(ProgressoEstacao.usuario_id, ProgressoEstacao.estacao_id).where(
                ProgressoEstacao.campanha_id == campanha_id,
                ProgressoEstacao.concluido_em.isnot(None),
            )
        ).all()
    )
    pendente = case((Resposta.avaliacao_pendente.is_(True), 1), else_=0)
    linhas = db.execute(
        select(
            Resposta.usuario_id,
            Resposta.estacao_id,
            func.sum(Resposta.pontuacao_final),
            func.sum(Resposta.pontuacao_maxima),
            func.max(pendente),
        )
        .join(Estacao, Estacao.id == Resposta.estacao_id)
        .where(Resposta.campanha_id == campanha_id, Estacao.ativa.is_(True))
        .group_by(Resposta.usuario_id, Resposta.estacao_id)
    ).all()

    resultado: dict[int, int] = defaultdict(int)
    for usuario_id, estacao_id, final, maxima, tem_pendente in linhas:
        if (usuario_id, estacao_id) not in concluidas or tem_pendente:
            continue
        # A nota máxima também revelaria o acerto antes do fechamento.
        if ocultas and estacao_id in ocultas:
            continue
        maxima = Decimal(str(maxima or 0))
        if maxima > 0 and Decimal(str(final or 0)) >= maxima:
            resultado[usuario_id] += 1
    return dict(resultado)


def itens_afetados(db: Session, campanha_id: int) -> dict[int, Decimal]:
    """Itens afetados no Contra o Relógio de quem terminou o jogo.

    Critério de desempate do dossiê: menos itens afetados (com decimais).
    Quem não jogou, ou fechou a página antes do fim, não tem valor e fica
    atrás de quem terminou.
    """
    linhas = db.execute(
        select(Resposta.usuario_id, Resposta.detalhe_correcao)
        .join(Questao, Questao.id == Resposta.questao_id)
        .where(
            Resposta.campanha_id == campanha_id,
            Questao.tipo == TipoQuestao.CONTRA_O_RELOGIO,
        )
    ).all()
    resultado: dict[int, Decimal] = {}
    for usuario_id, detalhe in linhas:
        valor = (detalhe or {}).get("itens_afetados")
        if valor is not None:
            resultado[usuario_id] = Decimal(str(valor)).quantize(CENTAVO)
    return resultado


def calcular(
    db: Session,
    campanha: Campanha,
    *,
    setor_id: int | None = None,
    turno_id: int | None = None,
    area_id: int | None = None,
) -> list[LinhaRanking]:
    """Monta o ranking completo, já posicionado.

    ``area_id`` reúne os setores ligados àquela área (Administrativo, Fábrica…).

    Participantes sem nenhum ponto entram no fim da lista: quem está inscrito
    precisa conseguir ver a própria posição real (seção 14.2).
    """
    ocultas = resultado_oculto.estacoes_ocultas(db, campanha.id)
    totais = {
        linha.usuario_id: linha
        for linha in db.execute(_consulta_totais(campanha.id, ocultas)).all()
    }

    # Só participantes: Superadmin e gestores nunca entram, nem com pontos
    # antigos no ledger (ver campanhas.consulta_participantes).
    consulta = consulta_participantes(campanha.id)
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)
    if turno_id is not None:
        consulta = consulta.where(Usuario.turno_id == turno_id)
    if area_id is not None:
        consulta = consulta.where(
            Usuario.setor_id.in_(select(Setor.id).where(Setor.area_id == area_id))
        )

    participantes = db.scalars(consulta).all()

    conclusoes = {
        linha.usuario_id: linha.concluido_em
        for linha in db.execute(
            select(Passaporte.usuario_id, Passaporte.concluido_em).where(
                Passaporte.campanha_id == campanha.id
            )
        ).all()
    }
    estacoes = estacoes_concluidas(db, campanha.id)
    notas = notas_maximas(db, campanha.id, ocultas)
    relogio = itens_afetados(db, campanha.id)
    tempos = cronometro.tempos(db, campanha.id)
    tempo_maximo = cronometro.tempo_total_maximo(db, campanha.id)

    def pontos(participante_id: int, campo: str) -> Decimal:
        """Sempre com duas casas, inclusive para quem ainda não pontuou.

        Sem a normalização, quem não tem lançamento sairia como "0" e os
        demais como "0.00" — a mesma grandeza em dois formatos na tela.
        """
        bruto = getattr(totais.get(participante_id), campo, 0) or 0
        return Decimal(str(bruto)).quantize(CENTAVO)

    linhas = [
        LinhaRanking(
            posicao=0,
            usuario=participante,
            pontos_total=pontos(participante.id, "total"),
            pontos_objetivos=pontos(participante.id, "objetivos"),
            pontos_sugestoes=pontos(participante.id, "sugestoes"),
            concluido_em=conclusoes.get(participante.id),
            estacoes_concluidas=estacoes.get(participante.id, 0),
            notas_maximas=notas.get(participante.id, 0),
            itens_afetados=relogio.get(participante.id),
            tempo_segundos=tempos.get(participante.id, tempo_maximo),
        )
        for participante in participantes
    ]

    linhas.sort(key=_chave_desempate)

    # Colocação de competição: empate em todos os critérios divide a posição,
    # e a seguinte pula o número correspondente (1, 2, 2, 4).
    anterior: tuple | None = None
    posicao_atual = 0
    for indice, linha in enumerate(linhas, start=1):
        chave = _chave_empate(linha)
        if chave != anterior:
            posicao_atual = indice
            anterior = chave
        linha.posicao = posicao_atual

    _anexar_posicao_anterior(db, campanha.id, linhas)
    return linhas


def _anexar_posicao_anterior(
    db: Session, campanha_id: int, linhas: list[LinhaRanking]
) -> None:
    """Preenche a posição da última fotografia do ranking, se houver."""
    ultima = db.scalar(
        select(func.max(HistoricoRanking.capturado_em)).where(
            HistoricoRanking.campanha_id == campanha_id
        )
    )
    if ultima is None:
        return

    anteriores = {
        linha.usuario_id: linha.posicao
        for linha in db.execute(
            select(HistoricoRanking.usuario_id, HistoricoRanking.posicao).where(
                HistoricoRanking.campanha_id == campanha_id,
                HistoricoRanking.capturado_em == ultima,
            )
        ).all()
    }
    for linha in linhas:
        linha.posicao_anterior = anteriores.get(linha.usuario.id)


# --------------------------------------------------------------------------
# Consultas derivadas
# --------------------------------------------------------------------------
def posicoes_podio(campanha: Campanha) -> int:
    """Quantas colocações formam o pódio, configurado pelo gestor."""
    return campanha.posicoes_podio or LIMITE_PODIO


def podio(linhas: list[LinhaRanking], campanha: Campanha) -> list[LinhaRanking]:
    """As colocações do pódio configurado na campanha.

    Conta a colocação, não a quantidade de pessoas: com empates, o pódio pode
    ter mais gente do que posições (1, 2, 2, 4...).

    Só entra quem tem pontos (decisão do cliente, 04/12/2026): no começo da
    campanha todos estão com zero e empatados em 1º, e o pódio listaria todo
    mundo. Quem tem zero continua na classificação geral.
    """
    limite = posicoes_podio(campanha)
    return [linha for linha in linhas if linha.posicao <= limite and linha.pontos_total > 0]


def minha_posicao(linhas: list[LinhaRanking], usuario_id: int) -> LinhaRanking | None:
    return next((linha for linha in linhas if linha.usuario.id == usuario_id), None)


def distancia_para_cima(
    linhas: list[LinhaRanking], usuario_id: int
) -> tuple[int, Decimal] | None:
    """Posição imediatamente superior e quantos pontos faltam (seção 14.1).

    Devolve ``None`` para quem já está em primeiro.
    """
    minha = minha_posicao(linhas, usuario_id)
    if minha is None or minha.posicao <= 1:
        return None

    acima = [linha for linha in linhas if linha.posicao < minha.posicao]
    if not acima:
        return None

    # A posição logo acima é a maior entre as que estão à frente.
    alvo = max(acima, key=lambda linha: linha.posicao)
    faltam = (alvo.pontos_total - minha.pontos_total).quantize(Decimal("0.01"))
    return alvo.posicao, max(Decimal("0.00"), faltam)


def assinatura(db: Session, campanha_id: int) -> str:
    """Marca que muda sempre que o ranking pode ter mudado.

    Usada pelo fluxo de tempo real para detectar alterações sem recalcular o
    ranking inteiro a cada verificação.
    """
    linha = db.execute(
        select(
            func.count(LancamentoPonto.id),
            func.coalesce(func.max(LancamentoPonto.id), 0),
        ).where(LancamentoPonto.campanha_id == campanha_id)
    ).one()
    return f"{linha[0]}:{linha[1]}"


# --------------------------------------------------------------------------
# Fotografia e homologação
# --------------------------------------------------------------------------
def registrar_fotografia(db: Session, campanha: Campanha, momento: datetime) -> int:
    """Guarda o ranking atual, para mostrar a evolução de posições."""
    linhas = calcular(db, campanha)
    for linha in linhas:
        db.add(
            HistoricoRanking(
                campanha_id=campanha.id,
                usuario_id=linha.usuario.id,
                posicao=linha.posicao,
                pontos=linha.pontos_total,
                capturado_em=momento,
            )
        )
    db.flush()
    return len(linhas)


@dataclass(slots=True)
class EmpateNoPodio:
    """Participantes que dividem uma colocação do pódio."""

    posicao: int
    linhas: list[LinhaRanking]


def empates_no_podio(linhas: list[LinhaRanking], campanha: Campanha) -> list[EmpateNoPodio]:
    """Empates que só o sorteio do encerramento resolve (dossiê, critério 4).

    Só conta quem tem pontos: dividir a colocação com zero ponto não decide
    prêmio nenhum.
    """
    limite = posicoes_podio(campanha)
    grupos: dict[int, list[LinhaRanking]] = defaultdict(list)
    for linha in linhas:
        if linha.posicao <= limite and linha.pontos_total > 0:
            grupos[linha.posicao].append(linha)
    return [
        EmpateNoPodio(posicao=posicao, linhas=grupo)
        for posicao, grupo in sorted(grupos.items())
        if len(grupo) > 1
    ]


def _nomes(empate: EmpateNoPodio) -> str:
    return ", ".join(linha.usuario.nome_completo for linha in empate.linhas)


def aplicar_sorteios(
    linhas: list[LinhaRanking], campanha: Campanha, sorteios: dict[int, list[int]]
) -> None:
    """Desfaz os empates do pódio na ordem sorteada.

    ``sorteios`` vai da colocação empatada à lista de participantes na ordem
    do sorteio. Precisa cobrir exatamente os empates atuais: um sorteio feito
    sobre um ranking que mudou depois não pode ser aplicado.
    """
    empates = empates_no_podio(linhas, campanha)
    if not empates and not sorteios:
        return

    esperados = {empate.posicao: empate for empate in empates}
    faltando = [empate for posicao, empate in esperados.items() if posicao not in sorteios]
    if faltando:
        descricao = "; ".join(f"{empate.posicao}ª posição ({_nomes(empate)})" for empate in faltando)
        raise Conflito(
            "Há empate no pódio. Registre o resultado do sorteio antes de homologar: "
            f"{descricao}."
        )

    for posicao, ordem in sorteios.items():
        empate = esperados.get(posicao)
        participantes = {linha.usuario.id for linha in empate.linhas} if empate else set()
        if not empate or len(ordem) != len(set(ordem)) or set(ordem) != participantes:
            raise Conflito(
                "O sorteio informado não corresponde aos empates atuais do pódio. "
                "Atualize a página e confira."
            )

    por_id = {linha.usuario.id: linha for linha in linhas}
    for posicao, ordem in sorteios.items():
        for deslocamento, usuario_id in enumerate(ordem):
            linha = por_id[usuario_id]
            linha.posicao = posicao + deslocamento
            linha.desempate_por_sorteio = True
    linhas.sort(key=lambda linha: (linha.posicao, _chave_desempate(linha)))


def congelar(
    db: Session,
    campanha: Campanha,
    momento: datetime,
    sorteios: dict[int, list[int]] | None = None,
) -> int:
    """Grava a classificação final homologada (seção 15.2)."""
    linhas = calcular(db, campanha)
    aplicar_sorteios(linhas, campanha, sorteios or {})

    db.query(RankingHomologado).filter_by(campanha_id=campanha.id).delete()
    for linha in linhas:
        db.add(
            RankingHomologado(
                campanha_id=campanha.id,
                usuario_id=linha.usuario.id,
                posicao=linha.posicao,
                pontos_total=linha.pontos_total,
                pontos_objetivos=linha.pontos_objetivos,
                pontos_sugestoes=linha.pontos_sugestoes,
                concluido_em=linha.concluido_em,
                estacoes_concluidas=linha.estacoes_concluidas,
                notas_maximas=linha.notas_maximas,
                itens_afetados=linha.itens_afetados,
                tempo_segundos=linha.tempo_segundos,
                desempate_por_sorteio=linha.desempate_por_sorteio,
                homologado_em=momento,
            )
        )
    db.flush()
    return len(linhas)


def homologado(db: Session, campanha_id: int) -> list[RankingHomologado]:
    return list(
        db.scalars(
            select(RankingHomologado)
            .where(RankingHomologado.campanha_id == campanha_id)
            .order_by(RankingHomologado.posicao)
        )
    )
