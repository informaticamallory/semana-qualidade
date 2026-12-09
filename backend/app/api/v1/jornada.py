"""Visão da jornada pelo colaborador."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Response, status
from sqlalchemy import func, select

from app.api.deps import IpCliente, SessaoDB, UsuarioParticipante
from app.core.erros import Conflito, NaoEncontrado
from app.core.tempo import agora_utc, garantir_utc, hoje_local
from app.models.campanha import Campanha, DesafioDiario, Estacao, Passaporte
from app.models.enums import StatusEstacao, TipoQuestao
from app.models.partida import Partida
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Questao
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario
from app.schemas.campanha import (
    CampanhaResumo,
    CuriosidadeDoDia,
    EstacaoDaJornada,
    MinhaCampanha,
)
from app.schemas.comum import Mensagem
from app.schemas.jornada import (
    DesafioDoDia,
    EnvioResposta,
    EstacaoDoPassaporte,
    EstadoDoDesafio,
    ItemDoDesafio,
    JogadaEntrada,
    JogadaSaida,
    PartidaSaida,
    PassaporteSaida,
    ProgressoDaEstacao,
    ResultadoEnvio,
    ResultadoResposta,
    ResultadoRevisao,
)
from app.schemas.pontuacao import ExtratoPontuacao, LancamentoSaida, RespostaNoExtrato
from app.schemas.relatorio import MinhaElegibilidade
from app.services import auditoria, calendario, cronometro, resultado_oculto
from app.services import avaliacao as servico_avaliacao
from app.services import campanhas as servico
from app.services import curiosidades as servico_curiosidades
from app.services import partidas as servico_partidas
from app.services import partidas_jogo as servico_jogos
from app.services import passaporte as servico_passaporte
from app.services import questoes as servico_questoes
from app.services import relatorios as servico_relatorios
from app.services import respostas as servico_respostas

router = APIRouter(prefix="/jornada", tags=["Minha Jornada"])


def _campanha_do_usuario(db: SessaoDB, usuario: Usuario) -> Campanha:
    campanha = servico.campanha_do_participante(db, usuario)
    if campanha is None:
        raise NaoEncontrado(
            "Você ainda não está inscrito em nenhuma campanha publicada. "
            "Procure a gestão da qualidade."
        )
    return campanha


def _estado_saida(estado: calendario.EstadoDesafio) -> EstadoDoDesafio:
    return EstadoDoDesafio(
        situacao=estado.situacao,
        liberado_em=estado.liberado_em,
        encerra_em=estado.encerra_em,
        dias_atraso=estado.dias_atraso,
        percentual_disponivel=estado.percentual_disponivel,
        aceita_resposta=estado.aceita_resposta,
        atrasado=estado.atrasado,
    )


def _resultado_saida(
    resposta: Resposta, questao: Questao, *, libera_em: datetime | None = None, oculto: bool = False
) -> ResultadoResposta:
    """Feedback mostrado depois do envio; aqui o gabarito pode aparecer.

    Numa estação com o resultado só depois do fechamento (services.
    resultado_oculto), nada sobre o acerto sai do servidor antes da hora: nem
    certo/errado, nem explicação, nem pontos, nem a alternativa correta.
    """
    if oculto:
        escolhida = (resposta.detalhe_correcao or {}).get("alternativa_escolhida_id")
        return ResultadoResposta(
            questao_id=questao.id,
            correta=None,
            avaliacao_pendente=False,
            enviado_em=resposta.enviado_em,
            dias_atraso=resposta.dias_atraso,
            fator_reducao=Decimal("1.000000"),
            pontuacao_maxima=resposta.pontuacao_maxima,
            pontuacao_bruta=Decimal("0.00"),
            pontuacao_final=Decimal("0.00"),
            feedback=resultado_oculto.MENSAGEM,
            explicacao=None,
            detalhe={"alternativa_escolhida_id": escolhida} if escolhida is not None else {},
            resultado_oculto=True,
            resultado_em=libera_em,
        )

    if resposta.avaliacao_pendente:
        feedback = "Sua resposta foi registrada e será avaliada pelo gestor da qualidade."
    elif resposta.correta:
        feedback = questao.feedback_correto
    else:
        feedback = questao.feedback_incorreto

    return ResultadoResposta(
        questao_id=questao.id,
        correta=resposta.correta,
        avaliacao_pendente=resposta.avaliacao_pendente,
        enviado_em=resposta.enviado_em,
        dias_atraso=resposta.dias_atraso,
        fator_reducao=resposta.fator_reducao,
        pontuacao_maxima=resposta.pontuacao_maxima,
        pontuacao_bruta=resposta.pontuacao_bruta,
        pontuacao_final=resposta.pontuacao_final,
        feedback=feedback,
        explicacao=questao.explicacao,
        detalhe=resposta.detalhe_correcao or {},
    )


def _questao_da_campanha(db: SessaoDB, campanha: Campanha, questao_id: int) -> Questao:
    questao = db.get(Questao, questao_id)
    if questao is None or questao.campanha_id != campanha.id:
        raise NaoEncontrado("Pergunta não encontrada nesta campanha.")
    return questao


def _status_estacao(
    estacao: Estacao,
    desafio: DesafioDiario | None,
    progresso: ProgressoEstacao | None,
    campanha: Campanha,
) -> tuple[StatusEstacao, calendario.EstadoDesafio | None]:
    """Mapeia calendário e progresso para a situação mostrada no passaporte.

    Uma estação concluída permanece concluída, mesmo depois do encerramento do
    desafio (seção 17).
    """
    if progresso is not None and progresso.concluido_em is not None:
        estado = calendario.estado(desafio, campanha) if desafio is not None else None
        return StatusEstacao.CONCLUIDA, estado

    if desafio is None:
        # Sem calendário definido ainda: não há o que liberar nem bloquear.
        return StatusEstacao.NAO_INICIADA, None

    estado = calendario.estado(desafio, campanha)
    if not estado.liberado:
        return StatusEstacao.BLOQUEADA, estado
    if progresso is not None and progresso.iniciado_em is not None:
        return StatusEstacao.EM_ANDAMENTO, estado
    return StatusEstacao.DISPONIVEL, estado


@router.get("/minha", response_model=MinhaCampanha)
def minha_jornada(db: SessaoDB, usuario: UsuarioParticipante) -> MinhaCampanha:
    """Campanha em andamento do participante, com o estado de cada estação.

    Nada de conteúdo de desafio bloqueado é devolvido: antes da liberação o
    participante só recebe a data em que a estação abre (seção 8.3).
    """
    campanha = servico.campanha_do_participante(db, usuario)
    if campanha is None and usuario.administrativo and not usuario.modo_colaborador:
        # A gestão que chegou depois da criação do teste entra nele aqui.
        campanha = servico.entrar_no_teste(db, usuario)
        db.commit()
    if campanha is None:
        raise NaoEncontrado(
            "Você ainda não está inscrito em nenhuma campanha publicada. "
            "Procure a gestão da qualidade."
        )

    estacoes = servico.listar_estacoes(db, campanha.id)
    progressos = {
        item.estacao_id: item
        for item in db.scalars(
            select(ProgressoEstacao).where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.usuario_id == usuario.id,
            )
        )
    }
    desafios = {
        item.estacao_id: item
        for item in db.scalars(
            select(DesafioDiario).where(DesafioDiario.campanha_id == campanha.id)
        )
    }

    agora = agora_utc()
    saida_estacoes: list[EstacaoDaJornada] = []
    concluidas = 0
    proxima_liberacao: datetime | None = None
    # Para a curiosidade do dia: as abertas, com o momento da abertura.
    liberadas: list[tuple[Estacao, datetime]] = []
    todas_liberadas = True

    for estacao in estacoes:
        if not estacao.ativa:
            continue

        desafio = desafios.get(estacao.id)
        progresso = progressos.get(estacao.id)
        situacao, estado = _status_estacao(estacao, desafio, progresso, campanha)

        if situacao is StatusEstacao.CONCLUIDA:
            concluidas += 1

        if desafio is not None:
            abertura = calendario.liberado_em(desafio)
            if abertura > agora and (proxima_liberacao is None or abertura < proxima_liberacao):
                proxima_liberacao = abertura

        liberado = estado is not None and estado.liberado
        if liberado and estado is not None and estado.liberado_em is not None:
            liberadas.append((estacao, estado.liberado_em))
        else:
            todas_liberadas = False

        saida_estacoes.append(
            EstacaoDaJornada(
                id=estacao.id,
                ordem=estacao.ordem,
                nome=estacao.nome,
                atitude=estacao.atitude,
                icone=estacao.icone,
                # A mensagem educativa faz parte do conteúdo: só depois de abrir.
                mensagem_educativa=estacao.mensagem_educativa if liberado else None,
                status=situacao,
                # Fechada pela gestão não tem data de abertura para anunciar.
                liberado_em=(
                    estado.liberado_em
                    if estado is not None and not estado.bloqueado_pela_gestao
                    else None
                ),
                bloqueada_pela_gestao=estado is not None and estado.bloqueado_pela_gestao,
                encerra_em=estado.encerra_em if estado is not None else None,
                dias_atraso=estado.dias_atraso if estado is not None else 0,
                percentual_disponivel=(
                    estado.percentual_disponivel if estado is not None and liberado else None
                ),
                aceita_resposta=estado.aceita_resposta if estado is not None else False,
                pontuacao_maxima=(
                    desafio.pontuacao_maxima if desafio is not None and liberado else None
                ),
                concluido_em=progresso.concluido_em if progresso is not None else None,
            )
        )

    total = len(saida_estacoes)
    passaporte = db.scalar(
        select(Passaporte).where(
            Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario.id
        )
    )

    hoje = hoje_local()
    if hoje < campanha.data_inicio:
        dia_atual = None
    else:
        decorridos = (min(hoje, campanha.data_fim) - campanha.data_inicio).days + 1
        dia_atual = decorridos

    return MinhaCampanha(
        campanha=CampanhaResumo.model_validate(campanha),
        mensagem_inicial=campanha.mensagem_inicial,
        mensagem_final=campanha.mensagem_final if total and concluidas == total else None,
        dia_atual=dia_atual,
        total_estacoes=total,
        estacoes_concluidas=concluidas,
        percentual_progresso=round(concluidas * 100 / total) if total else 0,
        jornada_concluida=bool(total) and concluidas == total,
        concluido_em=(
            garantir_utc(passaporte.concluido_em)
            if passaporte is not None and passaporte.concluido_em is not None
            else None
        ),
        estacoes=saida_estacoes,
        proxima_liberacao=proxima_liberacao,
        curiosidades_do_dia=[
            CuriosidadeDoDia(
                tipo=item.tipo,
                texto=item.texto,
                estacao_id=item.estacao.id if item.estacao else None,
                estacao_nome=item.estacao.nome if item.estacao else None,
                atitude=item.estacao.atitude if item.estacao else None,
            )
            for item in servico_curiosidades.do_dia(
                campanha, liberadas, todas_liberadas=todas_liberadas, hoje=hoje
            )
        ],
    )


# --------------------------------------------------------------------------
# Desafio diário
# --------------------------------------------------------------------------
@router.get("/estacoes/{estacao_id}", response_model=DesafioDoDia)
def abrir_estacao(estacao_id: int, db: SessaoDB, usuario: UsuarioParticipante) -> DesafioDoDia:
    """Conteúdo do desafio de uma estação já liberada.

    Abrir a estação marca o início da participação (seção 18.1). As perguntas
    vêm no formato do participante, sem gabarito.
    """
    campanha = _campanha_do_usuario(db, usuario)

    estacao = db.get(Estacao, estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id or not estacao.ativa:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")

    estado = servico_respostas.garantir_estacao_liberada(
        db, campanha, estacao, para_responder=False
    )
    desafio = servico_respostas.obter_desafio(db, estacao.id)

    # O tempo acabou com a página fechada (ou na contagem da tela): encerra
    # agora, com o que foi feito, antes de montar a estação.
    cronometro.fechar_se_esgotou(db, campanha=campanha, usuario=usuario, estacao=estacao)
    servico_respostas.marcar_inicio(db, campanha, usuario, estacao)
    # Recalcula aqui também: o gestor pode ter publicado perguntas novas desde
    # a última resposta, e o contador precisa refletir a estação de agora.
    progresso = servico_respostas.atualizar_progresso(db, campanha, usuario, estacao)
    db.commit()

    questoes = servico_questoes.ordenar_para_participante(
        servico_respostas.questoes_publicadas(db, estacao.id), usuario.id
    )
    itens: list[ItemDoDesafio] = []
    oculto = resultado_oculto.esta_oculta(db, campanha.id, estacao.id)
    libera_em = resultado_oculto.libera_em(db, estacao.id) if oculto else None

    for questao in questoes:
        resposta = servico_respostas.resposta_existente(
            db, campanha.id, usuario.id, questao.id
        )
        rascunho = servico_respostas.obter_rascunho(db, campanha.id, usuario.id, questao.id)

        itens.append(
            ItemDoDesafio(
                questao=servico_questoes.para_participante(questao, usuario.id),
                respondida=resposta is not None,
                rascunho=rascunho.conteudo if rascunho is not None else None,
                resultado=(
                    _resultado_saida(resposta, questao, libera_em=libera_em, oculto=oculto)
                    if resposta is not None
                    else None
                ),
            )
        )

    db.refresh(progresso)
    partida = servico_partidas.obter(db, campanha.id, usuario.id, estacao.id)

    if progresso.concluido_em is not None:
        situacao = StatusEstacao.CONCLUIDA
    elif progresso.iniciado_em is not None:
        situacao = StatusEstacao.EM_ANDAMENTO
    else:
        situacao = StatusEstacao.DISPONIVEL

    return DesafioDoDia(
        estacao_id=estacao.id,
        ordem=estacao.ordem,
        nome=estacao.nome,
        atitude=estacao.atitude,
        descricao=estacao.descricao,
        mensagem_educativa=estacao.mensagem_educativa,
        mensagem_apresentacao=desafio.mensagem_apresentacao if desafio else None,
        # Sem a lição do fim antes da hora, quando o resultado espera o
        # fechamento: ela comenta o gabarito.
        feedback_educativo=desafio.feedback_educativo if desafio and not oculto else None,
        pontuacao_maxima=desafio.pontuacao_maxima if desafio else Decimal("0.00"),
        status=situacao,
        estado=_estado_saida(estado),
        progresso=ProgressoDaEstacao(
            questoes_respondidas=progresso.questoes_respondidas,
            questoes_obrigatorias=progresso.questoes_obrigatorias,
            concluido_em=progresso.concluido_em,
        ),
        itens=itens,
        exige_sugestao=servico_respostas.exige_sugestao(estacao),
        sugestao_enviada=bool(
            db.scalar(
                select(func.count(Sugestao.id)).where(
                    Sugestao.campanha_id == campanha.id,
                    Sugestao.usuario_id == usuario.id,
                )
            )
        ),
        pontuacao_maxima_sugestao=campanha.pontuacao_maxima_sugestao,
        permite_revisao=campanha.permite_revisao,
        partida=_partida_saida(db, partida) if partida is not None else None,
        tempo_limite_segundos=estacao.tempo_limite_segundos,
        resultado_oculto=oculto,
        resultado_em=libera_em,
    )


def _partida_saida(db: SessaoDB, partida: Partida) -> PartidaSaida:
    """A partida, com a parte visível do jogo quando a estação é um jogo."""
    jogo = None
    if partida.questao_id is not None and partida.estado:
        questao = db.get(Questao, partida.questao_id)
        if questao is not None and questao.tipo.e_jogo:
            jogo = servico_jogos.visivel(partida, questao)
    return PartidaSaida(
        estacao_id=partida.estacao_id,
        iniciada_em=partida.iniciada_em,
        encerrada_em=partida.encerrada_em,
        motivo_fim=partida.motivo_fim,
        jogo=jogo,
        tempo_limite_segundos=(
            partida.tempo_limite_segundos if partida.cronometro_desde is not None else None
        ),
        tempo_restante=cronometro.restante(partida),
        tempo_esgotado=cronometro.esgotado(partida),
    )


def _estacao_da_campanha(db: SessaoDB, campanha: Campanha, estacao_id: int) -> Estacao:
    estacao = db.get(Estacao, estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id or not estacao.ativa:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")
    return estacao


@router.post("/estacoes/{estacao_id}/comecar", response_model=PartidaSaida)
def comecar_estacao(
    estacao_id: int, db: SessaoDB, usuario: UsuarioParticipante
) -> PartidaSaida:
    """Começa a partida única da estação (ou devolve a que já existe).

    A partir daqui a estação conta como iniciada: vale para os brindes do dia
    e para o desempate, mesmo que a pessoa feche a página antes do fim.
    """
    campanha = _campanha_do_usuario(db, usuario)
    estacao = _estacao_da_campanha(db, campanha, estacao_id)

    servico_respostas.garantir_estacao_liberada(db, campanha, estacao, para_responder=True)
    cronometro.fechar_se_esgotou(db, campanha=campanha, usuario=usuario, estacao=estacao)
    partida, _ = servico_jogos.comecar(db, campanha=campanha, usuario=usuario, estacao=estacao)
    servico_respostas.marcar_inicio(db, campanha, usuario, estacao)
    db.commit()
    db.refresh(partida)
    return _partida_saida(db, partida)


@router.post("/estacoes/{estacao_id}/jogada", response_model=JogadaSaida)
def jogar(
    estacao_id: int,
    dados: JogadaEntrada,
    db: SessaoDB,
    usuario: UsuarioParticipante,
    ip: IpCliente,
) -> JogadaSaida:
    """Uma jogada na estação-jogo. Quem decide o resultado é o servidor.

    A jogada continua valendo mesmo depois do prazo da estação, desde que a
    partida tenha começado dentro dele: ninguém perde o jogo no meio.
    """
    campanha = _campanha_do_usuario(db, usuario)
    estacao = _estacao_da_campanha(db, campanha, estacao_id)

    jogada = servico_jogos.jogar(
        db, campanha=campanha, usuario=usuario, estacao=estacao, acao=dados.acao
    )
    if jogada.registro is not None:
        resposta = jogada.registro.resposta
        auditoria.registrar(
            db,
            acao="JOGO_CONCLUIDO",
            entidade="respostas",
            entidade_id=resposta.id,
            campanha_id=campanha.id,
            usuario_id=usuario.id,
            descricao=f"{estacao.nome}: {resposta.pontuacao_final} ponto(s).",
            ip=ip,
        )
    db.commit()

    registro = jogada.registro
    oculto = resultado_oculto.esta_oculta(db, campanha.id, estacao.id)
    return JogadaSaida(
        retorno=jogada.retorno,
        jogo=jogada.visivel,
        encerrada=jogada.encerrada,
        pontos=registro.resposta.pontuacao_final if registro and not oculto else None,
        estacao_concluida=bool(registro and registro.estacao_concluida),
        jornada_concluida=bool(registro and registro.jornada_concluida),
        pontos_totais=(
            servico_respostas.total_pontos(db, campanha.id, usuario.id) if registro else None
        ),
        mensagem_final=(
            campanha.mensagem_final if registro and registro.jornada_concluida else None
        ),
    )


@router.post(
    "/questoes/{questao_id}/responder",
    response_model=ResultadoEnvio,
    status_code=status.HTTP_201_CREATED,
)
def responder(
    questao_id: int,
    dados: EnvioResposta,
    db: SessaoDB,
    usuario: UsuarioParticipante,
    ip: IpCliente,
) -> ResultadoEnvio:
    """Envia a resposta. A primeira é a que vale (seção 15.2)."""
    campanha = _campanha_do_usuario(db, usuario)
    questao = _questao_da_campanha(db, campanha, questao_id)

    registro = servico_respostas.enviar(
        db, campanha=campanha, usuario=usuario, questao=questao, conteudo=dados.conteudo
    )

    auditoria.registrar(
        db,
        acao="RESPOSTA_ENVIADA",
        entidade="respostas",
        entidade_id=registro.resposta.id,
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        descricao=(
            f"{registro.resposta.pontuacao_final} ponto(s), "
            f"{registro.resposta.dias_atraso} dia(s) de atraso."
        ),
        ip=ip,
    )
    db.commit()
    db.refresh(registro.resposta)

    desafio = servico_respostas.obter_desafio(db, questao.estacao_id or 0)
    oculto = resultado_oculto.esta_oculta(db, campanha.id, questao.estacao_id)
    base = _resultado_saida(
        registro.resposta,
        questao,
        libera_em=resultado_oculto.libera_em(db, questao.estacao_id) if oculto else None,
        oculto=oculto,
    )

    return ResultadoEnvio(
        **base.model_dump(),
        estacao_concluida=registro.estacao_concluida,
        jornada_concluida=registro.jornada_concluida,
        pontos_totais=servico_respostas.total_pontos(db, campanha.id, usuario.id),
        feedback_educativo=(
            desafio.feedback_educativo
            if desafio is not None and registro.estacao_concluida and not oculto
            else None
        ),
        mensagem_final=campanha.mensagem_final if registro.jornada_concluida else None,
    )


@router.put("/questoes/{questao_id}/rascunho", response_model=Mensagem)
def salvar_rascunho(
    questao_id: int, dados: EnvioResposta, db: SessaoDB, usuario: UsuarioParticipante
) -> Mensagem:
    """Guarda a resposta em andamento para retomar depois (seção 8.3)."""
    campanha = _campanha_do_usuario(db, usuario)
    questao = _questao_da_campanha(db, campanha, questao_id)

    if servico_respostas.resposta_existente(db, campanha.id, usuario.id, questao.id):
        return Mensagem(mensagem="Esta pergunta já foi respondida.")

    servico_respostas.salvar_rascunho(
        db, campanha.id, usuario.id, questao.id, dados.conteudo
    )
    db.commit()
    return Mensagem(mensagem="Rascunho salvo.")


@router.post("/questoes/{questao_id}/revisar", response_model=ResultadoRevisao)
def revisar(
    questao_id: int, dados: EnvioResposta, db: SessaoDB, usuario: UsuarioParticipante
) -> ResultadoRevisao:
    """Refaz a pergunta para praticar, sem alterar a pontuação (seção 11)."""
    campanha = _campanha_do_usuario(db, usuario)
    if not campanha.permite_revisao:
        raise Conflito(
            "A revisão está desligada nesta campanha: cada estação vale uma única partida."
        )
    questao = _questao_da_campanha(db, campanha, questao_id)
    if resultado_oculto.esta_oculta(db, campanha.id, questao.estacao_id):
        raise Conflito("A revisão desta estação abre quando ela fechar.")

    _, resultado = servico_respostas.revisar(
        db, campanha=campanha, usuario=usuario, questao=questao, conteudo=dados.conteudo
    )
    db.commit()

    return ResultadoRevisao(
        questao_id=questao.id,
        correta=resultado.correta,
        detalhe=resultado.detalhe,
        explicacao=questao.explicacao,
    )


# --------------------------------------------------------------------------
# Passaporte
# --------------------------------------------------------------------------
def _cenas_escolhidas(db: SessaoDB, campanha_id: int, usuario_id: int) -> dict[int, datetime]:
    """Estações do Olhar de Qualidade em que a pessoa já escolheu a cena.

    Pela especificação da nova pontuação, essa estação carimba o passaporte ao
    escolher a cena, mesmo antes de terminar a partida. Só o passaporte usa
    isto: a tela do jogo e a elegibilidade seguem pela conclusão (o desempate
    já conta a estação desde que a partida começou).
    """
    linhas = db.execute(
        select(Partida.estacao_id, Partida.iniciada_em, Partida.estado)
        .join(Questao, Questao.id == Partida.questao_id)
        .where(
            Partida.campanha_id == campanha_id,
            Partida.usuario_id == usuario_id,
            Questao.tipo == TipoQuestao.CENA_COM_ERROS,
        )
    ).all()
    return {
        estacao_id: iniciada_em
        for estacao_id, iniciada_em, estado in linhas
        if (estado or {}).get("cena") is not None
    }


def _montar_passaporte(db: SessaoDB, usuario: Usuario) -> tuple[PassaporteSaida, str | None]:
    campanha = _campanha_do_usuario(db, usuario)
    cenas_escolhidas = _cenas_escolhidas(db, campanha.id, usuario.id)

    estacoes = [item for item in servico.listar_estacoes(db, campanha.id) if item.ativa]
    progressos = {
        item.estacao_id: item
        for item in db.scalars(
            select(ProgressoEstacao).where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.usuario_id == usuario.id,
            )
        )
    }
    desafios = {
        item.estacao_id: item
        for item in db.scalars(
            select(DesafioDiario).where(DesafioDiario.campanha_id == campanha.id)
        )
    }

    pontos_por_estacao = dict(
        db.execute(
            select(
                LancamentoPonto.estacao_id,
                func.coalesce(func.sum(LancamentoPonto.pontos), 0),
            )
            .where(
                LancamentoPonto.campanha_id == campanha.id,
                LancamentoPonto.usuario_id == usuario.id,
                resultado_oculto.condicao_lancamento(
                    resultado_oculto.estacoes_ocultas(db, campanha.id)
                ),
            )
            .group_by(LancamentoPonto.estacao_id)
        ).all()
    )

    linhas: list[EstacaoDoPassaporte] = []
    concluidas = 0

    for estacao in estacoes:
        progresso = progressos.get(estacao.id)
        desafio = desafios.get(estacao.id)
        situacao, _ = _status_estacao(estacao, desafio, progresso, campanha)
        concluido_em = progresso.concluido_em if progresso else None
        if situacao is not StatusEstacao.CONCLUIDA and estacao.id in cenas_escolhidas:
            situacao = StatusEstacao.CONCLUIDA
            concluido_em = cenas_escolhidas[estacao.id]
        if situacao is StatusEstacao.CONCLUIDA:
            concluidas += 1

        linhas.append(
            EstacaoDoPassaporte(
                ordem=estacao.ordem,
                nome=estacao.nome,
                atitude=estacao.atitude,
                status=situacao,
                concluido_em=concluido_em,
                pontos=Decimal(str(pontos_por_estacao.get(estacao.id, 0))).quantize(
                    Decimal("0.01")
                ),
            )
        )

    passaporte = db.scalar(
        select(Passaporte).where(
            Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario.id
        )
    )
    total = len(linhas)

    saida = PassaporteSaida(
        nome_completo=usuario.nome_completo,
        matricula=usuario.matricula,
        foto_url=usuario.foto_url,
        setor=usuario.setor.nome if usuario.setor else None,
        turno=usuario.turno.nome if usuario.turno else None,
        campanha=campanha.nome,
        tema=campanha.tema,
        hashtag=campanha.hashtag,
        data_inicio=campanha.data_inicio,
        dias_para_comecar=max(0, (campanha.data_inicio - hoje_local()).days),
        estacoes=linhas,
        total_estacoes=total,
        estacoes_concluidas=concluidas,
        percentual_progresso=round(concluidas * 100 / total) if total else 0,
        pontos_confirmados=servico_respostas.total_pontos(db, campanha.id, usuario.id),
        iniciado_em=passaporte.iniciado_em if passaporte else None,
        concluido_em=passaporte.concluido_em if passaporte else None,
        selo=bool(passaporte and passaporte.selo_emitido_em),
        mensagem_final=(
            campanha.mensagem_final
            if passaporte is not None and passaporte.concluido_em is not None
            else None
        ),
    )
    return saida, usuario.foto_path


@router.get("/pontuacao", response_model=ExtratoPontuacao)
def meu_extrato(db: SessaoDB, usuario: UsuarioParticipante) -> ExtratoPontuacao:
    """Histórico de pontuação do participante (seção 14.1).

    Pontos pendentes de avaliação aparecem à parte e **não** estão somados ao
    total confirmado (seção 14.6).
    """
    campanha = _campanha_do_usuario(db, usuario)

    pendentes, possiveis = servico_avaliacao.pendencias_do_participante(
        db, campanha.id, usuario.id
    )

    respostas = db.scalars(
        select(Resposta)
        .where(Resposta.campanha_id == campanha.id, Resposta.usuario_id == usuario.id)
        .order_by(Resposta.enviado_em.desc())
    ).all()

    ocultas = resultado_oculto.estacoes_ocultas(db, campanha.id)
    linhas: list[RespostaNoExtrato] = []
    for resposta in respostas:
        if resposta.estacao_id in ocultas:
            continue
        questao = db.get(Questao, resposta.questao_id)
        estacao = db.get(Estacao, resposta.estacao_id) if resposta.estacao_id else None
        linhas.append(
            RespostaNoExtrato(
                questao_id=resposta.questao_id,
                questao=questao.titulo if questao else "Pergunta removida",
                estacao=estacao.nome if estacao else None,
                enviado_em=resposta.enviado_em,
                correta=resposta.correta,
                avaliacao_pendente=resposta.avaliacao_pendente,
                pontuacao_maxima=resposta.pontuacao_maxima,
                pontuacao_bruta=resposta.pontuacao_bruta,
                pontuacao_final=resposta.pontuacao_final,
                dias_atraso=resposta.dias_atraso,
                fator_reducao=resposta.fator_reducao,
                pontos_perdidos=(
                    resposta.pontuacao_bruta - resposta.pontuacao_final
                ).quantize(Decimal("0.01")),
                feedback_avaliador=resposta.feedback_avaliador,
            )
        )

    return ExtratoPontuacao(
        campanha=campanha.nome,
        pontos_confirmados=servico_avaliacao.total_confirmado(db, campanha.id, usuario.id),
        pontos_perdidos_atraso=servico_avaliacao.pontos_perdidos_por_atraso(
            db, campanha.id, usuario.id
        ),
        itens_pendentes=pendentes,
        pontos_possiveis_pendentes=possiveis,
        lancamentos=[
            LancamentoSaida.model_validate(item)
            for item in servico_avaliacao.extrato(db, campanha.id, usuario.id)
        ],
        respostas=linhas,
    )


@router.get("/elegibilidade", response_model=MinhaElegibilidade)
def minha_elegibilidade(db: SessaoDB, usuario: UsuarioParticipante) -> MinhaElegibilidade:
    """Se o participante está elegível à premiação, e por quê (seção 21)."""
    campanha = servico.campanha_do_participante(db, usuario)
    if campanha is None:
        raise NaoEncontrado("Você não está inscrito em nenhuma campanha publicada.")

    linha = servico_relatorios.minha_elegibilidade(db, campanha, usuario.id)
    if linha is None:
        raise NaoEncontrado("Inscrição não encontrada nesta campanha.")

    total_estacoes = (
        db.scalar(
            select(func.count(Estacao.id)).where(
                Estacao.campanha_id == campanha.id, Estacao.ativa.is_(True)
            )
        )
        or 0
    )
    concluidas = (
        db.scalar(
            select(func.count(ProgressoEstacao.id)).where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.usuario_id == usuario.id,
                ProgressoEstacao.concluido_em.isnot(None),
            )
        )
        or 0
    )

    return MinhaElegibilidade(
        premiacao_habilitada=campanha.premiacao_habilitada,
        elegivel=linha.elegivel,
        motivo=linha.motivo,
        estacoes_concluidas=concluidas,
        total_estacoes=total_estacoes,
        concluido_em=linha.concluido_em,
    )


@router.get("/passaporte", response_model=PassaporteSaida)
def meu_passaporte(db: SessaoDB, usuario: UsuarioParticipante) -> PassaporteSaida:
    saida, _ = _montar_passaporte(db, usuario)
    return saida


@router.get("/passaporte/imagem")
def baixar_passaporte(db: SessaoDB, usuario: UsuarioParticipante) -> Response:
    """Passaporte em PNG, pronto para salvar ou imprimir (seção 17)."""
    saida, foto_path = _montar_passaporte(db, usuario)

    dados = saida.model_dump(mode="json")
    dados["_foto_path"] = foto_path
    imagem = servico_passaporte.gerar(dados)

    nome_arquivo = f"passaporte-{usuario.matricula}.png"
    return Response(
        content=imagem,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )
