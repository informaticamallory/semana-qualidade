"""Indicadores e relatórios da gestão (seções 18.1 e 20).

Duas regras guiam tudo aqui:

* **Nenhum dado simulado.** Todo número vem do banco; quando não há base para
  calcular, o relatório informa isso em vez de inventar um valor (seção 18.1).
* **Percentuais sobre respostas válidas.** Cada percentual vem acompanhado da
  quantidade considerada, para que ninguém leia "100% de acerto" sem saber que
  havia uma única resposta (seção 20.2).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, data_local, hoje_local
from app.models.base_rh import BaseColaborador
from app.models.campanha import Campanha, DesafioDiario, Estacao, Passaporte
from app.models.enums import (
    OrigemPonto,
    PerfilUsuario,
    PoliticaAtraso,
    StatusConteudo,
    StatusSugestao,
    TipoQuestao,
)
from app.models.organizacao import Setor
from app.models.partida import Partida
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Alternativa, Questao
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.sugestao import AvaliacaoSugestao, Sugestao
from app.models.usuario import Usuario
from app.services import calendario, cronometro, partidas, ranking
from app.services.campanhas import consulta_participantes, ids_participantes

CENTAVO = Decimal("0.01")

# Filtro do relatório de participação que reúne "em andamento" e "concluída".
SITUACAO_INICIOU = "INICIOU"


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@dataclass(slots=True)
class ContagemPorGrupo:
    nome: str
    inscritos: int
    iniciaram: int
    concluiram: int

    @property
    def percentual_conclusao(self) -> int:
        return round(self.concluiram * 100 / self.inscritos) if self.inscritos else 0


@dataclass(slots=True)
class IndicadoresDashboard:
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
    por_setor: list[ContagemPorGrupo] = field(default_factory=list)
    por_turno: list[ContagemPorGrupo] = field(default_factory=list)
    por_area: list[ContagemPorGrupo] = field(default_factory=list)
    # Adesão ao sistema, não à campanha: vale também com a campanha em
    # rascunho, quando ainda não há inscritos (ver ``contas``).
    contas_criadas: int = 0
    sem_conta: int = 0


def _contar(db: Session, consulta: Select) -> int:
    return db.scalar(consulta) or 0


def _agrupar(
    linhas: list[LinhaParticipacao], chave: str, rotulo_sem: str
) -> list[ContagemPorGrupo]:
    """Inscritos, iniciantes e concluintes por setor ou turno.

    Agrupa as linhas do relatório de participação em vez de refazer a conta em
    SQL: o universo é o das pessoas inscritas (centenas, não milhões) e assim o
    painel nunca diverge do relatório que o gestor abre em seguida.
    """
    grupos: dict[str, ContagemPorGrupo] = {}
    for linha in linhas:
        nome = getattr(linha, chave) or rotulo_sem
        grupo = grupos.setdefault(nome, ContagemPorGrupo(nome, 0, 0, 0))
        grupo.inscritos += 1
        if linha.situacao != "NAO_INICIADA":
            grupo.iniciaram += 1
        if linha.situacao == "CONCLUIDA":
            grupo.concluiram += 1
    return sorted(grupos.values(), key=lambda grupo: grupo.nome)


def dashboard(db: Session, campanha: Campanha) -> IndicadoresDashboard:
    """Painel do gestor (seção 18.1)."""
    agora = agora_utc()
    hoje = hoje_local()

    linhas = participacao(db, campanha)
    inscritos = len(linhas)
    iniciaram = sum(1 for linha in linhas if linha.situacao != "NAO_INICIADA")
    concluiram = sum(1 for linha in linhas if linha.situacao == "CONCLUIDA")

    # Todos os números são de participantes. Respostas e pontos antigos de
    # quem virou gestor ficam gravados, mas fora dos indicadores.
    participantes = ids_participantes(campanha.id)
    da_resposta = (Resposta.campanha_id == campanha.id, Resposta.usuario_id.in_(participantes))
    da_sugestao = (Sugestao.campanha_id == campanha.id, Sugestao.usuario_id.in_(participantes))

    # Ativos hoje: quem enviou alguma resposta no dia, em horário local.
    # O recorte do dia é feito em Python, e não em SQL, porque "hoje" aqui é
    # America/Sao_Paulo e os instantes estão gravados em UTC.
    ativos_hoje = len(
        {
            usuario_id
            for usuario_id, enviado_em in db.execute(
                select(Resposta.usuario_id, Resposta.enviado_em).where(*da_resposta)
            )
            if data_local(enviado_em) == hoje
        }
    )

    desafios = list(
        db.scalars(select(DesafioDiario).where(DesafioDiario.campanha_id == campanha.id))
    )
    liberados = sum(1 for item in desafios if calendario.esta_liberado(item, agora))

    respostas = _contar(db, select(func.count(Resposta.id)).where(*da_resposta))
    atrasadas = _contar(
        db, select(func.count(Resposta.id)).where(*da_resposta, Resposta.dias_atraso > 0)
    )
    pendentes = _contar(
        db,
        select(func.count(Resposta.id)).where(
            *da_resposta, Resposta.avaliacao_pendente.is_(True)
        ),
    )

    sugestoes = _contar(db, select(func.count(Sugestao.id)).where(*da_sugestao))
    sugestoes_pendentes = _contar(
        db,
        select(func.count(Sugestao.id)).where(*da_sugestao, Sugestao.avaliado_em.is_(None)),
    )

    pontos = db.scalar(
        select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
            LancamentoPonto.campanha_id == campanha.id,
            LancamentoPonto.usuario_id.in_(participantes),
        )
    )

    return IndicadoresDashboard(
        total_inscritos=inscritos,
        total_iniciaram=iniciaram,
        total_concluiram=concluiram,
        percentual_conclusao=round(concluiram * 100 / inscritos) if inscritos else 0,
        ativos_hoje=ativos_hoje,
        desafios_liberados=liberados,
        desafios_futuros=len(desafios) - liberados,
        respostas_recebidas=respostas,
        respostas_atrasadas=atrasadas,
        respostas_pendentes=pendentes,
        sugestoes_recebidas=sugestoes,
        sugestoes_pendentes=sugestoes_pendentes,
        pontos_distribuidos=Decimal(str(pontos or 0)).quantize(CENTAVO),
        por_setor=_agrupar(linhas, "setor", "Sem setor"),
        por_turno=_agrupar(linhas, "turno", "Sem turno"),
        por_area=_agrupar(linhas, "area", "Sem área"),
        contas_criadas=_contar(db, select(func.count(Usuario.id)).where(*_DA_CONTA)),
        sem_conta=_contar(db, select(func.count(BaseColaborador.id)).where(*_SEM_CONTA)),
    )


# --------------------------------------------------------------------------
# Contas criadas: quem já fez o primeiro acesso e quem ainda falta
# --------------------------------------------------------------------------
COM_CONTA = "COM_CONTA"
SEM_CONTA = "SEM_CONTA"

# Conta de colaborador ativa. Gestão e contas desativadas ficam de fora, como
# no resto do painel.
_DA_CONTA = (Usuario.perfil == PerfilUsuario.COLABORADOR, Usuario.ativo.is_(True))
# Na base do RH (ativa) e sem nenhuma conta com a matrícula — de qualquer
# perfil: quem virou gestor ou foi desativado já passou pelo primeiro acesso.
_SEM_CONTA = (
    BaseColaborador.ativo.is_(True),
    BaseColaborador.matricula.not_in(select(Usuario.matricula)),
)


@dataclass(slots=True)
class LinhaConta:
    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    # Só para quem tem conta.
    criado_em: datetime | None = None
    ultimo_acesso_em: datetime | None = None


def contas(db: Session, situacao: str) -> list[LinhaConta]:
    """Colaboradores com conta (``COM_CONTA``) ou da base do RH sem conta (``SEM_CONTA``).

    É a adesão ao sistema, a mesma para todas as campanhas: a inscrição numa
    campanha só acontece quando ela é publicada. Nada aqui é dado sensível —
    nome, RE, setor e turno são o que o relatório de participação já mostra.
    """
    if situacao == COM_CONTA:
        usuarios = db.scalars(
            select(Usuario).where(*_DA_CONTA).order_by(Usuario.nome_completo)
        ).all()
        return [
            LinhaConta(
                nome_completo=usuario.nome_completo,
                matricula=usuario.matricula,
                setor=usuario.setor.nome if usuario.setor else None,
                turno=usuario.turno.nome if usuario.turno else None,
                criado_em=usuario.criado_em,
                ultimo_acesso_em=usuario.ultimo_acesso_em,
            )
            for usuario in usuarios
        ]
    pessoas = db.scalars(
        select(BaseColaborador).where(*_SEM_CONTA).order_by(BaseColaborador.nome_completo)
    ).all()
    return [
        LinhaConta(
            nome_completo=pessoa.nome_completo,
            matricula=pessoa.matricula,
            setor=pessoa.setor.nome if pessoa.setor else None,
            turno=pessoa.turno.nome if pessoa.turno else None,
        )
        for pessoa in pessoas
    ]


# --------------------------------------------------------------------------
# Comparação de áreas e setores: quem mais participa
# --------------------------------------------------------------------------
SEM_SETOR = "Sem setor"
SEM_AREA = "Sem área"


@dataclass(slots=True)
class GrupoComparado:
    """Um setor ou uma área na comparação (participação = iniciaram ÷ colaboradores)."""

    nome: str
    # Base do RH (ativos) somada a quem tem cadastro: quem nem criou a conta
    # também conta, senão o grupo que não aderiu pareceria engajado.
    colaboradores: int = 0
    cadastrados: int = 0
    iniciaram: int = 0
    concluiram: int = 0
    pontos: Decimal = Decimal("0.00")
    # ``None``: fora da comparação (setores ainda sem área).
    posicao: int | None = None
    id: int | None = None
    setores: list[GrupoComparado] = field(default_factory=list)

    @property
    def percentual_participacao(self) -> int:
        return round(self.iniciaram * 100 / self.colaboradores) if self.colaboradores else 0

    @property
    def percentual_conclusao(self) -> int:
        return round(self.concluiram * 100 / self.colaboradores) if self.colaboradores else 0

    @property
    def media_pontos(self) -> Decimal:
        if not self.colaboradores:
            return Decimal("0.00")
        return (self.pontos / self.colaboradores).quantize(CENTAVO)

    def somar(self, outro: GrupoComparado) -> None:
        self.colaboradores += outro.colaboradores
        self.cadastrados += outro.cadastrados
        self.iniciaram += outro.iniciaram
        self.concluiram += outro.concluiram
        self.pontos += outro.pontos


def _chave_comparacao(grupo: GrupoComparado) -> tuple[Fraction, Fraction]:
    total = grupo.colaboradores or 1
    return Fraction(grupo.iniciaram, total), Fraction(grupo.concluiram, total)


def _posicionar(grupos: list[GrupoComparado]) -> list[GrupoComparado]:
    """Ordena pela participação e, no empate, pela conclusão; empate total
    divide a posição. Frações exatas, para 1/3 e 2/6 empatarem de fato."""
    grupos.sort(key=lambda grupo: (tuple(-valor for valor in _chave_comparacao(grupo)), grupo.nome))
    for indice, grupo in enumerate(grupos):
        anterior = grupos[indice - 1] if indice else None
        grupo.posicao = (
            anterior.posicao
            if anterior and _chave_comparacao(anterior) == _chave_comparacao(grupo)
            else indice + 1
        )
    return grupos


def comparar_areas(db: Session, campanha: Campanha) -> list[GrupoComparado]:
    """Áreas pela participação, cada uma com os seus setores comparados.

    "Iniciou" é a regra do painel (partida, resposta ou sugestão). Setores
    ainda sem área vão para um grupo "Sem área" no fim, fora da comparação —
    compará-lo com as áreas de verdade não diria nada. Sem a base do RH
    (apagada no fim da campanha), os colaboradores são os cadastrados.
    """
    pessoas: dict[str, set[str]] = defaultdict(set)
    for matricula, setor in db.execute(
        select(BaseColaborador.matricula, Setor.nome)
        .outerjoin(Setor, Setor.id == BaseColaborador.setor_id)
        .where(BaseColaborador.ativo.is_(True))
    ).all():
        pessoas[setor or SEM_SETOR].add(matricula)

    por_setor: dict[str, GrupoComparado] = {}
    for linha in participacao(db, campanha):
        nome = linha.setor or SEM_SETOR
        pessoas[nome].add(linha.matricula)
        grupo = por_setor.setdefault(nome, GrupoComparado(nome=nome))
        grupo.cadastrados += 1
        if linha.situacao != "NAO_INICIADA":
            grupo.iniciaram += 1
        if linha.situacao == "CONCLUIDA":
            grupo.concluiram += 1
        grupo.pontos += Decimal(str(linha.pontos or 0))

    cadastro = {setor.nome: setor for setor in db.scalars(select(Setor))}
    areas: dict[str, GrupoComparado] = {}
    for nome, matriculas in pessoas.items():
        grupo = por_setor.setdefault(nome, GrupoComparado(nome=nome))
        grupo.colaboradores = len(matriculas)
        grupo.pontos = grupo.pontos.quantize(CENTAVO)
        setor = cadastro.get(nome)
        grupo.id = setor.id if setor else None
        area = setor.area if setor else None
        chave = area.nome if area else SEM_AREA
        destino = areas.setdefault(
            chave, GrupoComparado(nome=chave, id=area.id if area else None)
        )
        destino.somar(grupo)
        destino.setores.append(grupo)

    for area in areas.values():
        area.pontos = area.pontos.quantize(CENTAVO)
        _posicionar(area.setores)

    sem_area = areas.pop(SEM_AREA, None)
    resultado = _posicionar(list(areas.values()))
    if sem_area is not None:
        sem_area.posicao = None
        resultado.append(sem_area)
    return resultado


# --------------------------------------------------------------------------
# Acompanhamento da jornada pelo gestor
# --------------------------------------------------------------------------
@dataclass(slots=True)
class EstacaoAcompanhada:
    id: int
    ordem: int
    nome: str
    atitude: str
    icone: str | None
    ativa: bool
    situacao: str
    liberado_em: datetime | None
    encerra_em: datetime | None
    liberado_manualmente: bool
    bloqueado_pela_gestao: bool
    questoes_publicadas: int
    participantes_que_responderam: int
    participantes_que_concluiram: int
    respostas_recebidas: int
    respostas_pendentes: int


@dataclass(slots=True)
class ElegivelDoDia:
    usuario_id: int
    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    # Quando começou a última estação do dia: o momento em que ficou elegível.
    completou_em: datetime


@dataclass(slots=True)
class BrindeDoDia:
    dia: date
    estacoes: list[str]
    participantes: list[ElegivelDoDia]


def elegiveis_do_dia(db: Session, campanha: Campanha, dia: date) -> BrindeDoDia:
    """Quem concorre aos brindes do dia (dossiê SDQ26, seção 4).

    Concorre quem iniciou **todas** as estações programadas para aquele dia —
    no dossiê, "estação concluída = partida iniciada", mesmo que a pessoa
    tenha fechado a página antes do fim. Conta o que existir até o momento em
    que a lista é gerada, então a gestão gera na hora do sorteio e o turno da
    noite também entra. A data é a programada da estação, não a de uma
    liberação antecipada. Na Melhoria em Cadeia conta o jogo começado; a Ideia
    que Vale é opcional.
    """
    do_dia = [
        estacao
        for desafio, estacao in db.execute(
            select(DesafioDiario, Estacao)
            .join(Estacao, Estacao.id == DesafioDiario.estacao_id)
            .where(DesafioDiario.campanha_id == campanha.id, Estacao.ativa.is_(True))
            .order_by(Estacao.ordem)
        ).all()
        if data_local(desafio.liberar_em) == dia
    ]
    if not do_dia:
        return BrindeDoDia(dia=dia, estacoes=[], participantes=[])

    ids = {estacao.id for estacao in do_dia}
    # Na Melhoria em Cadeia, só conta com o jogo e a ideia (partidas.inicios).
    inicios: dict[int, dict[int, datetime]] = defaultdict(dict)
    for (usuario_id, estacao_id), iniciada_em in partidas.inicios(db, campanha.id, ids).items():
        inicios[usuario_id][estacao_id] = iniciada_em

    participantes = [
        ElegivelDoDia(
            usuario_id=usuario.id,
            nome_completo=usuario.nome_completo,
            matricula=usuario.matricula,
            setor=usuario.setor.nome if usuario.setor else None,
            turno=usuario.turno.nome if usuario.turno else None,
            completou_em=max(inicios[usuario.id].values()),
        )
        for usuario in db.scalars(
            consulta_participantes(campanha.id).order_by(Usuario.nome_completo)
        )
        if ids <= set(inicios.get(usuario.id, {}))
    ]
    return BrindeDoDia(
        dia=dia, estacoes=[estacao.nome for estacao in do_dia], participantes=participantes
    )


def acompanhamento(db: Session, campanha: Campanha) -> list[EstacaoAcompanhada]:
    """Estado de cada estação, visto pela gestão (só leitura).

    Mostra o calendário (bloqueada, liberada, encerrada) e o andamento dos
    participantes em cada estação. Não traz conteúdo de perguntas nem
    gabaritos: para ver a pergunta o gestor usa o editor e a pré-visualização.
    """
    agora = agora_utc()
    participantes = ids_participantes(campanha.id)

    def por_estacao(consulta: Select) -> dict[int, int]:
        return {chave: total for chave, total in db.execute(consulta).all() if chave is not None}

    responderam = por_estacao(
        select(Resposta.estacao_id, func.count(func.distinct(Resposta.usuario_id)))
        .where(Resposta.campanha_id == campanha.id, Resposta.usuario_id.in_(participantes))
        .group_by(Resposta.estacao_id)
    )
    respostas = por_estacao(
        select(Resposta.estacao_id, func.count(Resposta.id))
        .where(Resposta.campanha_id == campanha.id, Resposta.usuario_id.in_(participantes))
        .group_by(Resposta.estacao_id)
    )
    pendentes = por_estacao(
        select(Resposta.estacao_id, func.count(Resposta.id))
        .where(
            Resposta.campanha_id == campanha.id,
            Resposta.usuario_id.in_(participantes),
            Resposta.avaliacao_pendente.is_(True),
        )
        .group_by(Resposta.estacao_id)
    )
    concluiram = por_estacao(
        select(ProgressoEstacao.estacao_id, func.count(ProgressoEstacao.id))
        .where(
            ProgressoEstacao.campanha_id == campanha.id,
            ProgressoEstacao.usuario_id.in_(participantes),
            ProgressoEstacao.concluido_em.isnot(None),
        )
        .group_by(ProgressoEstacao.estacao_id)
    )
    # A estação de sugestões conta quem enviou sugestão como quem "respondeu".
    sugeriram = por_estacao(
        select(Sugestao.estacao_id, func.count(func.distinct(Sugestao.usuario_id)))
        .where(Sugestao.campanha_id == campanha.id, Sugestao.usuario_id.in_(participantes))
        .group_by(Sugestao.estacao_id)
    )
    publicadas = por_estacao(
        select(Questao.estacao_id, func.count(Questao.id))
        .where(Questao.campanha_id == campanha.id, Questao.status == StatusConteudo.PUBLICADA)
        .group_by(Questao.estacao_id)
    )
    desafios = {
        item.estacao_id: item
        for item in db.scalars(
            select(DesafioDiario).where(DesafioDiario.campanha_id == campanha.id)
        )
    }

    saida: list[EstacaoAcompanhada] = []
    for estacao in db.scalars(
        select(Estacao).where(Estacao.campanha_id == campanha.id).order_by(Estacao.ordem)
    ):
        desafio = desafios.get(estacao.id)
        estado = calendario.estado(desafio, campanha, agora) if desafio else None
        saida.append(
            EstacaoAcompanhada(
                id=estacao.id,
                ordem=estacao.ordem,
                nome=estacao.nome,
                atitude=estacao.atitude.value,
                icone=estacao.icone,
                ativa=estacao.ativa,
                situacao=estado.situacao.value if estado else "SEM_CALENDARIO",
                liberado_em=estado.liberado_em if estado else None,
                encerra_em=estado.encerra_em if estado else None,
                liberado_manualmente=bool(desafio and desafio.liberado_manualmente_em),
                bloqueado_pela_gestao=bool(estado and estado.bloqueado_pela_gestao),
                questoes_publicadas=publicadas.get(estacao.id, 0),
                participantes_que_responderam=max(
                    responderam.get(estacao.id, 0), sugeriram.get(estacao.id, 0)
                ),
                participantes_que_concluiram=concluiram.get(estacao.id, 0),
                respostas_recebidas=respostas.get(estacao.id, 0),
                respostas_pendentes=pendentes.get(estacao.id, 0),
            )
        )
    return saida


# --------------------------------------------------------------------------
# Relatório de participação (seção 20.1)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class LinhaParticipacao:
    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    iniciado_em: datetime | None
    estacoes_concluidas: int
    total_estacoes: int
    concluido_em: datetime | None
    pontos: Decimal
    # Para a gestão abrir a jornada da pessoa; as planilhas não mostram.
    usuario_id: int = 0
    area: str | None = None
    # Tempo somado nas estações com tempo já abertas, o mesmo do desempate do
    # ranking (services.cronometro). Só a gestão vê (pedido de 08/12/2026).
    tempo_segundos: Decimal | None = None

    @property
    def situacao(self) -> str:
        if self.concluido_em is not None:
            return "CONCLUIDA"
        if self.iniciado_em is not None:
            return "EM_ANDAMENTO"
        return "NAO_INICIADA"


def participacao(
    db: Session,
    campanha: Campanha,
    *,
    setor_id: int | None = None,
    turno_id: int | None = None,
    situacao: str | None = None,
) -> list[LinhaParticipacao]:
    total_estacoes = _contar(
        db,
        select(func.count(Estacao.id)).where(
            Estacao.campanha_id == campanha.id, Estacao.ativa.is_(True)
        ),
    )

    # Só participantes: Superadmin e gestores não entram nos indicadores.
    consulta = consulta_participantes(campanha.id)
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)
    if turno_id is not None:
        consulta = consulta.where(Usuario.turno_id == turno_id)

    participantes = db.scalars(consulta.order_by(Usuario.nome_completo)).all()

    conclusoes = dict(
        db.execute(
            select(Passaporte.usuario_id, Passaporte.concluido_em).where(
                Passaporte.campanha_id == campanha.id
            )
        ).all()
    )
    # "Iniciou" é ter começado uma partida (botão "Começar", dossiê SDQ26) ou
    # realizado uma atividade válida: enviar uma resposta ou uma sugestão. Só
    # abrir a estação não conta. A data é a do primeiro desses registros.
    inicios: dict[int, datetime] = {}
    for coluna_usuario, coluna_data, coluna_campanha in (
        (Resposta.usuario_id, Resposta.enviado_em, Resposta.campanha_id),
        (Sugestao.usuario_id, Sugestao.enviado_em, Sugestao.campanha_id),
        (Partida.usuario_id, Partida.iniciada_em, Partida.campanha_id),
    ):
        for usuario_id, primeiro in db.execute(
            select(coluna_usuario, func.min(coluna_data))
            .where(coluna_campanha == campanha.id)
            .group_by(coluna_usuario)
        ).all():
            atual = inicios.get(usuario_id)
            if primeiro is not None and (atual is None or primeiro < atual):
                inicios[usuario_id] = primeiro
    concluidas = dict(
        db.execute(
            select(ProgressoEstacao.usuario_id, func.count(ProgressoEstacao.id))
            .where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.concluido_em.isnot(None),
            )
            .group_by(ProgressoEstacao.usuario_id)
        ).all()
    )
    pontos = dict(
        db.execute(
            select(
                LancamentoPonto.usuario_id,
                func.coalesce(func.sum(LancamentoPonto.pontos), 0),
            )
            .where(LancamentoPonto.campanha_id == campanha.id)
            .group_by(LancamentoPonto.usuario_id)
        ).all()
    )

    tempos = cronometro.tempos(db, campanha.id)
    tempo_maximo = cronometro.tempo_total_maximo(db, campanha.id)

    linhas = [
        LinhaParticipacao(
            nome_completo=participante.nome_completo,
            matricula=participante.matricula,
            setor=participante.setor.nome if participante.setor else None,
            turno=participante.turno.nome if participante.turno else None,
            iniciado_em=inicios.get(participante.id),
            estacoes_concluidas=concluidas.get(participante.id, 0),
            total_estacoes=total_estacoes,
            concluido_em=conclusoes.get(participante.id),
            pontos=Decimal(str(pontos.get(participante.id, 0) or 0)).quantize(CENTAVO),
            usuario_id=participante.id,
            area=(
                participante.setor.area.nome
                if participante.setor and participante.setor.area
                else None
            ),
            tempo_segundos=tempos.get(participante.id, tempo_maximo),
        )
        for participante in participantes
    ]

    if situacao == SITUACAO_INICIOU:
        # Cartão "Iniciaram": em andamento e concluídos.
        linhas = [linha for linha in linhas if linha.situacao != "NAO_INICIADA"]
    elif situacao:
        linhas = [linha for linha in linhas if linha.situacao == situacao]
    return linhas


# --------------------------------------------------------------------------
# Relatório de respostas (seção 20.2)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class AlternativaEscolhida:
    texto: str
    correta: bool
    escolhas: int
    percentual: int


@dataclass(slots=True)
class LinhaRespostas:
    questao_id: int
    questao: str
    estacao: str | None
    tipo: TipoQuestao
    correcao_automatica: bool
    total_respostas: int
    respostas_consideradas: int
    acertos: int
    percentual_acerto: int | None
    media_pontos: Decimal
    alternativas: list[AlternativaEscolhida] = field(default_factory=list)
    textos: list[str] = field(default_factory=list)

    @property
    def dificuldade(self) -> str:
        """Classificação só para questões objetivas com base suficiente."""
        if self.percentual_acerto is None:
            return "SEM_BASE"
        if self.percentual_acerto >= 80:
            return "FACIL"
        if self.percentual_acerto >= 50:
            return "MEDIA"
        return "DIFICIL"


def respostas_por_questao(
    db: Session,
    campanha: Campanha,
    *,
    estacao_id: int | None = None,
    limite_textos: int = 50,
) -> list[LinhaRespostas]:
    """Desempenho por pergunta.

    Respostas abertas nunca são classificadas como certas ou erradas: elas
    aparecem como texto, para leitura do gestor (seção 20.2).
    """
    consulta = select(Questao).where(
        Questao.campanha_id == campanha.id,
        Questao.status != StatusConteudo.RASCUNHO,
    )
    if estacao_id is not None:
        consulta = consulta.where(Questao.estacao_id == estacao_id)

    questoes = db.scalars(consulta.order_by(Questao.estacao_id, Questao.ordem)).all()
    linhas: list[LinhaRespostas] = []

    for questao in questoes:
        respostas = list(
            db.scalars(
                select(Resposta).where(
                    Resposta.campanha_id == campanha.id,
                    Resposta.questao_id == questao.id,
                    # Só participantes: o gestor no modo colaborador conhece o
                    # gabarito e distorceria o percentual de acerto.
                    Resposta.usuario_id.in_(ids_participantes(campanha.id)),
                )
            )
        )
        estacao = db.get(Estacao, questao.estacao_id) if questao.estacao_id else None

        if questao.tipo is TipoQuestao.DESCRITIVA:
            avaliadas = [item for item in respostas if not item.avaliacao_pendente]
            media = (
                sum((item.pontuacao_final for item in avaliadas), Decimal("0.00"))
                / len(avaliadas)
                if avaliadas
                else Decimal("0.00")
            )
            linhas.append(
                LinhaRespostas(
                    questao_id=questao.id,
                    questao=questao.titulo,
                    estacao=estacao.nome if estacao else None,
                    tipo=questao.tipo,
                    correcao_automatica=False,
                    total_respostas=len(respostas),
                    respostas_consideradas=len(avaliadas),
                    acertos=0,
                    # Texto aberto não tem percentual de acerto.
                    percentual_acerto=None,
                    media_pontos=Decimal(media).quantize(CENTAVO),
                    textos=[
                        str((item.conteudo or {}).get("texto") or "")
                        for item in respostas[:limite_textos]
                    ],
                )
            )
            continue

        # Só respostas com correção concluída entram no percentual.
        validas = [item for item in respostas if item.correta is not None]
        acertos = sum(1 for item in validas if item.correta)
        media = (
            sum((item.pontuacao_final for item in validas), Decimal("0.00")) / len(validas)
            if validas
            else Decimal("0.00")
        )

        escolhas: list[AlternativaEscolhida] = []
        alternativas = db.scalars(
            select(Alternativa)
            .where(Alternativa.questao_id == questao.id)
            .order_by(Alternativa.ordem)
        ).all()

        if alternativas:
            contagem: dict[int, int] = {item.id: 0 for item in alternativas}
            for resposta in respostas:
                conteudo = resposta.conteudo or {}
                marcadas: list[int] = []
                if "alternativa_id" in conteudo:
                    marcadas = [int(conteudo["alternativa_id"])]
                elif "alternativas_ids" in conteudo:
                    marcadas = [int(item) for item in conteudo["alternativas_ids"]]
                for alternativa_id in marcadas:
                    if alternativa_id in contagem:
                        contagem[alternativa_id] += 1

            total_marcacoes = sum(contagem.values())
            escolhas = [
                AlternativaEscolhida(
                    texto=item.texto,
                    correta=item.correta,
                    escolhas=contagem[item.id],
                    percentual=(
                        round(contagem[item.id] * 100 / total_marcacoes)
                        if total_marcacoes
                        else 0
                    ),
                )
                for item in alternativas
            ]

        linhas.append(
            LinhaRespostas(
                questao_id=questao.id,
                questao=questao.titulo,
                estacao=estacao.nome if estacao else None,
                tipo=questao.tipo,
                correcao_automatica=True,
                total_respostas=len(respostas),
                respostas_consideradas=len(validas),
                acertos=acertos,
                percentual_acerto=(
                    round(acertos * 100 / len(validas)) if validas else None
                ),
                media_pontos=Decimal(media).quantize(CENTAVO),
                alternativas=escolhas,
            )
        )

    return linhas


# --------------------------------------------------------------------------
# Relatório de pontuação (seção 20.3)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class LinhaPontuacao:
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


ROTULO_ORIGEM = {
    OrigemPonto.QUESTAO: "Desafio",
    OrigemPonto.SUGESTAO: "Ideia de melhoria",
    OrigemPonto.CONQUISTA: "Conquista",
    OrigemPonto.AJUSTE: "Ajuste manual",
}


def pontuacao_detalhada(
    db: Session,
    campanha: Campanha,
    *,
    setor_id: int | None = None,
    turno_id: int | None = None,
) -> list[LinhaPontuacao]:
    """Memória de cálculo de cada pontuação, por participante.

    O relatório parte do **razão**, não das respostas: é o razão que decide o
    ranking, e percorrê-lo garante que a soma das linhas feche exatamente com
    o total do participante. Montar a lista a partir das respostas deixaria de
    fora ajustes e conquistas, e o gestor veria linhas que não somam o total.

    Cada linha é enriquecida com a memória de cálculo da resposta ou da
    sugestão que a originou, quando existe.
    """
    classificacao = {
        linha.usuario.id: (linha.posicao, linha.pontos_total)
        for linha in ranking.calcular(db, campanha)
    }

    consulta = (
        select(LancamentoPonto)
        .join(Usuario, Usuario.id == LancamentoPonto.usuario_id)
        .where(
            LancamentoPonto.campanha_id == campanha.id,
            LancamentoPonto.usuario_id.in_(ids_participantes(campanha.id)),
        )
    )
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)
    if turno_id is not None:
        consulta = consulta.where(Usuario.turno_id == turno_id)

    linhas: list[LinhaPontuacao] = []

    for lancamento in db.scalars(
        consulta.order_by(Usuario.nome_completo, LancamentoPonto.criado_em)
    ):
        participante = db.get(Usuario, lancamento.usuario_id)
        if participante is None:
            continue

        # Sem origem identificável, o lançamento vale por si: original igual ao
        # valor lançado, sem atraso e sem redução.
        descricao = lancamento.descricao or ROTULO_ORIGEM.get(lancamento.origem, "Pontos")
        original = Decimal(lancamento.pontos)
        dias_atraso = 0
        fator = Decimal("1.000000")

        resposta = (
            db.get(Resposta, lancamento.resposta_id) if lancamento.resposta_id else None
        )
        if resposta is not None:
            questao = db.get(Questao, resposta.questao_id)
            if lancamento.origem is OrigemPonto.QUESTAO:
                descricao = questao.titulo if questao else "Pergunta removida"
                original = resposta.pontuacao_bruta
                dias_atraso = resposta.dias_atraso
                fator = resposta.fator_reducao
            elif questao is not None:
                descricao = f"{descricao} — {questao.titulo}"

        sugestao = (
            db.get(Sugestao, lancamento.sugestao_id) if lancamento.sugestao_id else None
        )
        if sugestao is not None and lancamento.origem is OrigemPonto.SUGESTAO:
            # Pode ter sido o avaliador de ideias, não só a gestão (3.44).
            descricao = "Ideia avaliada"
            original = sugestao.nota_original or Decimal("0.00")
            dias_atraso = sugestao.dias_atraso
            fator = sugestao.fator_reducao or Decimal("1.000000")

        posicao, total = classificacao.get(participante.id, (None, Decimal("0.00")))
        linhas.append(
            LinhaPontuacao(
                nome_completo=participante.nome_completo,
                matricula=participante.matricula,
                setor=participante.setor.nome if participante.setor else None,
                origem=ROTULO_ORIGEM.get(lancamento.origem, "Pontos"),
                descricao=descricao,
                pontuacao_original=original,
                dias_atraso=dias_atraso,
                fator_reducao=fator,
                pontuacao_final=Decimal(lancamento.pontos),
                total_acumulado=total,
                posicao=posicao,
            )
        )

    return linhas


# --------------------------------------------------------------------------
# Relatório de sugestões (seção 20.4)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class LinhaSugestao:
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


def sugestoes_detalhadas(
    db: Session,
    campanha: Campanha,
    *,
    status: StatusSugestao | None = None,
    setor_id: int | None = None,
) -> list[LinhaSugestao]:
    consulta = (
        select(Sugestao)
        .join(Usuario, Usuario.id == Sugestao.usuario_id)
        .where(
            Sugestao.campanha_id == campanha.id,
            Sugestao.usuario_id.in_(ids_participantes(campanha.id)),
        )
    )
    if status is not None:
        consulta = consulta.where(Sugestao.status == status)
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)

    linhas: list[LinhaSugestao] = []

    for sugestao in db.scalars(consulta.order_by(Sugestao.enviado_em)):
        participante = db.get(Usuario, sugestao.usuario_id)
        if participante is None:
            continue

        vigente = db.scalar(
            select(AvaliacaoSugestao).where(
                AvaliacaoSugestao.sugestao_id == sugestao.id,
                AvaliacaoSugestao.vigente.is_(True),
            )
        )
        avaliador = (
            vigente.avaliador.nome_completo
            if vigente is not None and vigente.avaliador is not None
            else None
        )

        linhas.append(
            LinhaSugestao(
                nome_completo=participante.nome_completo,
                matricula=participante.matricula,
                setor=participante.setor.nome if participante.setor else None,
                descricao=sugestao.descricao,
                beneficios=list(sugestao.beneficios or []),
                enviado_em=sugestao.enviado_em,
                status=sugestao.status,
                destaque=sugestao.destaque,
                pontuavel=sugestao.pontuavel,
                avaliador=avaliador,
                nota_original=sugestao.nota_original,
                dias_atraso=sugestao.dias_atraso,
                fator_reducao=sugestao.fator_reducao,
                pontuacao_final=sugestao.pontuacao_final,
                avaliado_em=sugestao.avaliado_em,
                justificativa=vigente.justificativa if vigente else None,
            )
        )

    return linhas


# --------------------------------------------------------------------------
# Respostas recebidas (§27, tela 31)
# --------------------------------------------------------------------------
SITUACOES_RESPOSTA = ("PENDENTE", "CORRETA", "INCORRETA", "AVALIADA")


# Tipos da melhoria no conteúdo do jogo Melhoria em Cadeia (melhorar.json).
TIPOS_DE_MELHORIA = {
    "ok": "melhoria que resolve a causa",
    "part": "melhoria parcial",
    "no": "sem melhoria de verdade",
}


def _resumo_jogo(detalhe: dict[str, Any], questao: Questao | None) -> str:
    """O resultado de uma estação-jogo, em uma linha que o gestor lê."""
    jogo = detalhe.get("jogo")
    if jogo == "CENA_COM_ERROS":
        return (
            f"Achou {detalhe.get('erros_encontrados', 0)} de {detalhe.get('total_erros', 0)} "
            f"erros · {detalhe.get('cliques_usados', 0)} clique(s)"
        )
    if jogo == "CAMINHOS_DECISAO":
        finais = (questao.conteudo_jogo or {}).get("finais", {}) if questao else {}
        final = finais.get(detalhe.get("final") or "", {}).get("titulo")
        texto = f"Final: {final}" if final else "Não chegou ao final"
        return f"{texto} · {detalhe.get('decisoes', 0)} decisão(ões)"
    if jogo == "CONTRA_O_RELOGIO":
        partes = [f"{detalhe.get('itens_afetados', 0)} item(ns) afetado(s)"]
        if detalhe.get("tempo_s") is not None:
            partes.append(f"{detalhe['tempo_s']} s")
        if detalhe.get("fora_de_ordem"):
            partes.append(f"{detalhe['fora_de_ordem']} fora de ordem")
        if detalhe.get("armadilhas"):
            partes.append(f"{detalhe['armadilhas']} armadilha(s)")
        return " · ".join(partes)
    if jogo == "CADEIA_PORQUES" and detalhe.get("versao") == "banco":
        casos = " e ".join(detalhe.get("casos") or []) or "—"
        return (
            f"{detalhe.get('acertos_de_primeira', 0)} de {detalhe.get('decisoes_total', 8)} "
            f"decisões de primeira · casos {casos}"
        )
    if jogo == "CADEIA_PORQUES":
        melhoria = TIPOS_DE_MELHORIA.get(detalhe.get("melhoria") or "", "sem melhoria escolhida")
        return f"{detalhe.get('acertos_de_primeira', 0)} porquê(s) de primeira · {melhoria}"
    return "Jogo concluído"


def _resumo_conteudo(db: Session, resposta: Resposta, questao: Questao | None) -> str:
    """O que a pessoa respondeu, em texto que o gestor lê sem abrir o JSON."""
    conteudo = resposta.conteudo or {}
    # Estação-jogo: o que conta é o resultado gravado pelo servidor.
    if "partida_id" in conteudo:
        return _resumo_jogo(resposta.detalhe_correcao or {}, questao)

    def textos(ids: list[Any]) -> list[str]:
        alternativas = {
            item.id: item.texto
            for item in db.scalars(
                select(Alternativa).where(Alternativa.questao_id == resposta.questao_id)
            )
        }
        return [alternativas.get(int(item), "alternativa removida") for item in ids]

    if "texto" in conteudo:
        return str(conteudo["texto"])
    if "alternativa_id" in conteudo:
        resumo = textos([conteudo["alternativa_id"]])[0]
        justificativa = (conteudo.get("justificativa") or "").strip()
        return f"{resumo} — {justificativa}" if justificativa else resumo
    if "alternativas_ids" in conteudo:
        return "; ".join(textos(list(conteudo["alternativas_ids"])))
    if "ordem" in conteudo:
        return " → ".join(textos(list(conteudo["ordem"])))
    if "cliques" in conteudo:
        total = len(conteudo["cliques"] or [])
        return f"{total} marcação(ões) na imagem"
    if "pares" in conteudo:
        return f"{len(conteudo['pares'] or [])} par(es) associado(s)"
    return "—"


def respostas_recebidas(
    db: Session,
    campanha: Campanha,
    *,
    estacao_id: int | None = None,
    questao_id: int | None = None,
    usuario_id: int | None = None,
    situacao: str | None = None,
    busca: str | None = None,
    pagina: int = 1,
    tamanho: int = 25,
) -> tuple[list[dict[str, Any]], int]:
    """Respostas individuais, das mais recentes para as mais antigas.

    Numa campanha sem desconto por atraso, o atraso sai como zero: mostrá-lo
    só confundiria, porque não muda nenhum ponto.
    """
    consulta = (
        select(Resposta)
        .join(Usuario, Usuario.id == Resposta.usuario_id)
        .where(
            Resposta.campanha_id == campanha.id,
            Resposta.usuario_id.in_(ids_participantes(campanha.id)),
        )
    )
    if estacao_id is not None:
        consulta = consulta.where(Resposta.estacao_id == estacao_id)
    if questao_id is not None:
        consulta = consulta.where(Resposta.questao_id == questao_id)
    if usuario_id is not None:
        consulta = consulta.where(Resposta.usuario_id == usuario_id)
    if situacao == "PENDENTE":
        consulta = consulta.where(Resposta.avaliacao_pendente.is_(True))
    elif situacao == "CORRETA":
        consulta = consulta.where(Resposta.correta.is_(True))
    elif situacao == "INCORRETA":
        consulta = consulta.where(Resposta.correta.is_(False))
    elif situacao == "AVALIADA":
        consulta = consulta.where(
            Resposta.avaliacao_pendente.is_(False), Resposta.correta.is_(None)
        )
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            or_(Usuario.nome_completo.ilike(termo), Usuario.matricula.ilike(termo))
        )

    total = db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    pagina_atual = db.scalars(
        consulta.order_by(Resposta.enviado_em.desc(), Resposta.id.desc())
        .offset((pagina - 1) * tamanho)
        .limit(tamanho)
    ).all()

    sem_atraso = campanha.politica_atraso is PoliticaAtraso.SEM_REDUCAO
    itens: list[dict[str, Any]] = []
    for resposta in pagina_atual:
        participante = db.get(Usuario, resposta.usuario_id)
        questao = db.get(Questao, resposta.questao_id)
        estacao = db.get(Estacao, resposta.estacao_id) if resposta.estacao_id else None
        itens.append(
            {
                "resposta_id": resposta.id,
                "usuario_id": resposta.usuario_id,
                "nome_completo": participante.nome_completo if participante else "—",
                "matricula": participante.matricula if participante else "—",
                "setor": participante.setor.nome if participante and participante.setor else None,
                "estacao": estacao.nome if estacao else None,
                "questao_id": resposta.questao_id,
                "questao": questao.titulo if questao else "Pergunta removida",
                "tipo": questao.tipo if questao else TipoQuestao.MULTIPLA_ESCOLHA,
                "enviado_em": resposta.enviado_em,
                "dias_atraso": 0 if sem_atraso else resposta.dias_atraso,
                "pontuacao_maxima": resposta.pontuacao_maxima,
                "pontuacao_bruta": resposta.pontuacao_bruta,
                "pontuacao_final": resposta.pontuacao_final,
                "correta": resposta.correta,
                "avaliacao_pendente": resposta.avaliacao_pendente,
                "resumo": _resumo_conteudo(db, resposta, questao),
            }
        )
    return itens, total


# --------------------------------------------------------------------------
# Elegibilidade para premiação (seção 21)
# --------------------------------------------------------------------------
@dataclass(slots=True)
class LinhaElegivel:
    usuario_id: int
    nome_completo: str
    matricula: str
    setor: str | None
    turno: str | None
    elegivel: bool
    motivo: str
    concluido_em: datetime | None
    pontos: Decimal


def _dentro_do_periodo(campanha: Campanha, quando: datetime | None) -> bool:
    if quando is None:
        return False
    dia: date = data_local(quando)
    return campanha.data_inicio <= dia <= campanha.data_fim


def elegiveis(db: Session, campanha: Campanha) -> list[LinhaElegivel]:
    """Quem concluiu as seis estações dentro do período da campanha.

    Não há exigência de pontuação mínima, e a elegibilidade não depende da
    posição no ranking (seção 21). A restrição única de passaporte por
    campanha já garante uma participação elegível por matrícula.
    """
    participantes = db.scalars(
        consulta_participantes(campanha.id).order_by(Usuario.nome_completo)
    ).all()

    passaportes = {
        item.usuario_id: item
        for item in db.scalars(
            select(Passaporte).where(Passaporte.campanha_id == campanha.id)
        )
    }
    pontos = dict(
        db.execute(
            select(
                LancamentoPonto.usuario_id,
                func.coalesce(func.sum(LancamentoPonto.pontos), 0),
            )
            .where(LancamentoPonto.campanha_id == campanha.id)
            .group_by(LancamentoPonto.usuario_id)
        ).all()
    )

    linhas: list[LinhaElegivel] = []
    for participante in participantes:
        passaporte = passaportes.get(participante.id)
        concluido = passaporte.concluido_em if passaporte else None

        if concluido is None:
            elegivel, motivo = False, "Jornada não concluída."
        elif not _dentro_do_periodo(campanha, concluido):
            elegivel, motivo = False, "Jornada concluída fora do período da campanha."
        else:
            elegivel, motivo = True, "Concluiu as seis estações dentro do período."

        linhas.append(
            LinhaElegivel(
                usuario_id=participante.id,
                nome_completo=participante.nome_completo,
                matricula=participante.matricula,
                setor=participante.setor.nome if participante.setor else None,
                turno=participante.turno.nome if participante.turno else None,
                elegivel=elegivel,
                motivo=motivo,
                concluido_em=concluido,
                pontos=Decimal(str(pontos.get(participante.id, 0) or 0)).quantize(CENTAVO),
            )
        )

    return linhas


def minha_elegibilidade(
    db: Session, campanha: Campanha, usuario_id: int
) -> LinhaElegivel | None:
    return next(
        (linha for linha in elegiveis(db, campanha) if linha.usuario_id == usuario_id),
        None,
    )


def resumo_elegibilidade(linhas: list[LinhaElegivel]) -> dict[str, Any]:
    return {
        "total": len(linhas),
        "elegiveis": sum(1 for linha in linhas if linha.elegivel),
        "nao_elegiveis": sum(1 for linha in linhas if not linha.elegivel),
    }
