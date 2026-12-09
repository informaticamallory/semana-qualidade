"""Ranking, pódio, conquistas, telão e homologação (seções 14, 15 e 16)."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.deps import (
    IpCliente,
    SessaoDB,
    UsuarioAtual,
    UsuarioGestao,
    UsuarioParticipante,
)
from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.tempo import agora_utc, data_local, hoje_local
from app.db.session import SessionLocal
from app.models.campanha import Campanha, Estacao, Inscricao
from app.models.enums import PerfilUsuario, StatusCampanha, TipoNotificacao
from app.models.gamificacao import Notificacao
from app.models.pontuacao import LancamentoPonto
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem
from app.schemas.gamificacao import (
    ConquistaSaida,
    EmpateNoPodioSaida,
    HomologacaoEntrada,
    LinhaDoRanking,
    MinhaColocacao,
    MinhaGamificacao,
    NotificacaoSaida,
    ParticipanteNoRanking,
    ProntidaoHomologacao,
    RankingSaida,
    ResultadoHomologacao,
    ResumoNotificacoes,
    TelaoSaida,
    VisibilidadeRankingEntrada,
    VisibilidadeRankingSaida,
)
from app.services import (
    auditoria,
    avaliacao,
    campanhas,
    conquistas,
    cronometro,
    notificacoes,
    partidas_jogo,
    ranking,
    resultado_oculto,
    visibilidade_ranking,
)
from app.services.ranking import LinhaRanking

INTERVALO_STREAM_SEGUNDOS = 2.0
LIMITE_TELAO = 30

router = APIRouter(prefix="/campanhas/{campanha_id}/ranking", tags=["Ranking"])
pessoal = APIRouter(prefix="/jornada", tags=["Minha Gamificação"])
homologacao = APIRouter(prefix="/campanhas/{campanha_id}", tags=["Homologação"])


# --------------------------------------------------------------------------
# Acesso
# --------------------------------------------------------------------------
def campanha_visivel(campanha_id: int, db: SessaoDB, usuario: UsuarioAtual) -> Campanha:
    """O ranking é visível para quem participa da campanha ou a administra."""
    campanha = db.get(Campanha, campanha_id)
    if campanha is None:
        raise NaoEncontrado("Campanha não encontrada.")

    if campanhas.e_gestor(db, campanha_id, usuario):
        return campanha

    inscrito = db.scalar(
        select(Inscricao).where(
            Inscricao.campanha_id == campanha_id, Inscricao.usuario_id == usuario.id
        )
    )
    if inscrito is None:
        raise SemPermissao("Você não participa desta campanha.")
    return campanha


CampanhaVisivel = Annotated[Campanha, Depends(campanha_visivel)]


def campanha_do_gestor(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> Campanha:
    return campanhas.obter_para_gestao(db, campanha_id, autor)


CampanhaGerida = Annotated[Campanha, Depends(campanha_do_gestor)]


# --------------------------------------------------------------------------
# Montagem
# --------------------------------------------------------------------------
def _linha_saida(
    linha: LinhaRanking,
    campanha: Campanha,
    usuario_id: int | None,
    *,
    gestao: bool = False,
) -> LinhaDoRanking:
    """Converte uma posição respeitando as preferências de privacidade.

    A gestão sempre vê o setor: ela já o vê nos relatórios, e o ranking por
    área é para acompanhar a participação de cada setor.

    O tempo somado (desempate) é só da gestão (pedido de 08/12/2026): para o
    participante ele nem sai do servidor. A ordem continua usando o tempo.
    """
    participante = linha.usuario

    return LinhaDoRanking(
        posicao=linha.posicao,
        participante=ParticipanteNoRanking(
            id=participante.id,
            nome_completo=participante.nome_completo,
            # Quem optou por ocultar a foto aparece com o avatar padrão.
            foto_url=None if participante.ocultar_foto_ranking else participante.foto_url,
            setor=(
                participante.setor.nome
                if (gestao or campanha.exibe_setor_no_ranking) and participante.setor
                else None
            ),
            turno=participante.turno.nome if participante.turno else None,
        ),
        pontos=linha.pontos_total,
        pontos_objetivos=linha.pontos_objetivos,
        pontos_sugestoes=linha.pontos_sugestoes,
        concluiu_jornada=linha.concluido_em is not None,
        estacoes_concluidas=linha.estacoes_concluidas,
        notas_maximas=linha.notas_maximas,
        itens_afetados=linha.itens_afetados,
        tempo_segundos=linha.tempo_segundos if gestao else None,
        desempate_por_sorteio=linha.desempate_por_sorteio,
        posicao_anterior=linha.posicao_anterior,
        variacao=linha.variacao,
        eu=participante.id == usuario_id,
    )


# --------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------
@router.get("", response_model=RankingSaida)
def listar_ranking(
    db: SessaoDB,
    campanha: CampanhaVisivel,
    usuario: UsuarioAtual,
    escopo: Annotated[str, Query(pattern="^(geral|setor|turno|area)$")] = "geral",
    setor_id: int | None = None,
    turno_id: int | None = None,
    area_id: int | None = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=5, le=200)] = 25,
) -> RankingSaida:
    """Ranking da campanha, com pódio e a colocação real de quem consulta.

    O participante enxerga a própria posição mesmo estando fora da página
    exibida (seção 14.2). Ele vê o próprio setor e a própria área (o setor
    e o turno, se a campanha liberar); a gestão escolhe qualquer um, sempre.
    A tela não oferece mais o turno; a rota continua aceitando.
    """
    # No modo colaborador o gestor vê o ranking como o participante vê (o
    # próprio setor e área), mesmo sem aparecer nele.
    gestao = campanhas.e_gestor(db, campanha.id, usuario) and not usuario.modo_colaborador

    # Ranking oculto pela gestão: o participante não recebe nada da
    # classificação, nem a própria posição (09/12/2026).
    visibilidade = visibilidade_ranking.oculto_para(campanha, gestao=gestao)
    if visibilidade.oculto:
        return RankingSaida(
            campanha=campanha.nome,
            escopo=escopo,
            total_participantes=0,
            homologado=campanha.homologada,
            atualizado_em=agora_utc(),
            posicoes_podio=ranking.posicoes_podio(campanha),
            podio=[],
            itens=[],
            pagina=pagina,
            tamanho=tamanho,
            oculto=True,
            volta_em=visibilidade.volta_em,
        )

    if gestao:
        if escopo == "setor" and setor_id is None:
            raise Conflito("Escolha o setor.")
        if escopo == "turno" and turno_id is None:
            raise Conflito("Escolha o turno.")
        if escopo == "area" and area_id is None:
            raise Conflito("Escolha a área.")
    else:
        if escopo == "setor" and not campanha.ranking_por_setor:
            raise Conflito("O ranking por setor não está habilitado nesta campanha.")
        if escopo == "turno" and not campanha.ranking_por_turno:
            raise Conflito("O ranking por turno não está habilitado nesta campanha.")
        if escopo == "setor" and setor_id is None:
            setor_id = usuario.setor_id
        if escopo == "turno" and turno_id is None:
            turno_id = usuario.turno_id
        if escopo == "area":
            # A área do participante é a do setor dele; ele não escolhe outra.
            area_id = usuario.setor.area_id if usuario.setor else None
            if area_id is None:
                raise Conflito(
                    "Seu setor ainda não foi ligado a uma área. Procure a gestão da qualidade."
                )

    linhas = ranking.calcular(
        db,
        campanha,
        setor_id=setor_id if escopo == "setor" else None,
        turno_id=turno_id if escopo == "turno" else None,
        area_id=area_id if escopo == "area" else None,
    )

    inicio = (pagina - 1) * tamanho
    pagina_atual = linhas[inicio : inicio + tamanho]

    minha = ranking.minha_posicao(linhas, usuario.id)
    distancia = ranking.distancia_para_cima(linhas, usuario.id)

    return RankingSaida(
        campanha=campanha.nome,
        escopo=escopo,
        total_participantes=len(linhas),
        homologado=campanha.homologada,
        atualizado_em=agora_utc(),
        posicoes_podio=ranking.posicoes_podio(campanha),
        podio=[
            _linha_saida(item, campanha, usuario.id, gestao=gestao)
            for item in ranking.podio(linhas, campanha)
        ],
        itens=[
            _linha_saida(item, campanha, usuario.id, gestao=gestao) for item in pagina_atual
        ],
        pagina=pagina,
        tamanho=tamanho,
        minha_colocacao=(
            MinhaColocacao(
                posicao=minha.posicao,
                pontos=minha.pontos_total,
                posicao_acima=distancia[0] if distancia else None,
                pontos_para_subir=distancia[1] if distancia else None,
            )
            if minha is not None
            else None
        ),
    )


@router.get("/stream")
async def transmitir_ranking(
    campanha_id: int, request: Request, campanha: CampanhaVisivel, db: SessaoDB
) -> StreamingResponse:
    """Atualização em tempo real do ranking, por Server-Sent Events.

    O servidor acompanha uma assinatura barata do ledger e só avisa quando ela
    muda. É unidirecional por natureza, o que torna SSE suficiente — e, ao
    contrário de WebSocket, atravessa proxies HTTP sem configuração extra.

    A verificação consulta o banco, não memória do processo: assim funciona
    também com mais de um worker.

    A sessão da requisição (a mesma das dependências de acesso) é fechada
    antes de transmitir. Sem isso ela ficaria aberta enquanto a tela estiver
    aberta, "idle in transaction" no PostgreSQL, segurando a tabela de
    campanhas: foi o que travou a migração 0022 em produção (09/12/2026).
    """
    db.close()

    async def eventos():
        anterior: str | None = None
        try:
            while True:
                if await request.is_disconnected():
                    break

                # Sessão curta e própria: a do request não sobreviveria ao laço.
                with SessionLocal() as sessao:
                    atual = ranking.assinatura(sessao, campanha_id)
                    # Ocultar ou mostrar na hora programada também avisa as
                    # telas, para elas buscarem o ranking de novo.
                    alvo = sessao.get(Campanha, campanha_id)
                    if alvo is not None:
                        atual = f"{atual}:{visibilidade_ranking.situacao(alvo).oculto}"

                if atual != anterior:
                    anterior = atual
                    carga = json.dumps(
                        {"assinatura": atual, "em": agora_utc().isoformat()}
                    )
                    yield f"event: ranking\ndata: {carga}\n\n"
                else:
                    # Comentário SSE: mantém a conexão viva sem gerar evento.
                    yield ": keep-alive\n\n"

                await asyncio.sleep(INTERVALO_STREAM_SEGUNDOS)
        except asyncio.CancelledError:  # pragma: no cover - desconexão do cliente
            return

    return StreamingResponse(
        eventos(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/visibilidade", response_model=VisibilidadeRankingSaida)
def ver_visibilidade(campanha: CampanhaGerida) -> VisibilidadeRankingSaida:
    """O controle da aba Ranking: o que a gestão escolheu e o que vale agora."""
    return _visibilidade_saida(campanha)


@router.put("/visibilidade", response_model=VisibilidadeRankingSaida)
def definir_visibilidade(
    dados: VisibilidadeRankingEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> VisibilidadeRankingSaida:
    """Mostra, oculta ou programa o ranking dos participantes e do telão."""
    antes = _visibilidade_saida(campanha).model_dump(mode="json")
    visibilidade_ranking.definir(campanha, dados.modo, dados.ocultar_em, dados.mostrar_em)
    depois = _visibilidade_saida(campanha)
    auditoria.registrar(
        db,
        acao="RANKING_VISIBILIDADE_ALTERADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=_descrever_visibilidade(depois),
        dados_anteriores=antes,
        dados_novos=depois.model_dump(mode="json"),
        ip=ip,
    )
    db.commit()
    return depois


def _visibilidade_saida(campanha: Campanha) -> VisibilidadeRankingSaida:
    agora = visibilidade_ranking.situacao(campanha)
    return VisibilidadeRankingSaida(
        modo=visibilidade_ranking.modo(campanha),
        ocultar_em=campanha.ranking_ocultar_em,
        mostrar_em=campanha.ranking_mostrar_em,
        oculto_agora=agora.oculto,
        volta_em=agora.volta_em,
    )


def _descrever_visibilidade(saida: VisibilidadeRankingSaida) -> str:
    if saida.modo == "VISIVEL":
        return "Ranking visível para os participantes."
    if saida.modo == "OCULTO":
        return "Ranking oculto para os participantes, até a gestão mudar."
    inicio = saida.ocultar_em.isoformat() if saida.ocultar_em else "?"
    fim = saida.mostrar_em.isoformat() if saida.mostrar_em else "a gestão mudar"
    return f"Ranking programado: oculto de {inicio} até {fim}."


@router.post("/fotografar", response_model=Mensagem)
def fotografar(
    db: SessaoDB, campanha: CampanhaGerida, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    """Guarda a classificação atual, que passa a ser a 'posição anterior'."""
    total = ranking.registrar_fotografia(db, campanha, agora_utc())
    auditoria.registrar(
        db,
        acao="RANKING_FOTOGRAFADO",
        entidade="historico_ranking",
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"{total} posição(ões) registradas.",
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem=f"{total} posição(ões) registradas para comparação.")


# --------------------------------------------------------------------------
# Telão
# --------------------------------------------------------------------------
@router.get("/telao", response_model=TelaoSaida)
def telao(campanha_id: int, db: SessaoDB, usuario: UsuarioAtual) -> TelaoSaida:
    """Projeção para evento (seção 16).

    Exige sessão autorizada: participante da campanha, gestor, ou qualquer
    usuário autenticado quando a campanha habilita o modo público.
    """
    campanha = db.get(Campanha, campanha_id)
    if campanha is None:
        raise NaoEncontrado("Campanha não encontrada.")

    if not campanha.telao_publico:
        campanha_visivel(campanha_id, db, usuario)

    # O telão segue o controle do ranking dos participantes, também quando
    # quem abre é a gestão: ele fica na TV, à vista de todos.
    visibilidade = visibilidade_ranking.situacao(campanha)
    if visibilidade.oculto:
        return TelaoSaida(
            campanha=campanha.nome,
            tema=campanha.tema,
            subtitulo=campanha.subtitulo,
            hashtag=campanha.hashtag,
            cor_primaria=campanha.cor_primaria,
            cor_secundaria=campanha.cor_secundaria,
            homologado=campanha.homologada,
            atualizado_em=agora_utc(),
            total_participantes=0,
            posicoes_podio=ranking.posicoes_podio(campanha),
            podio=[],
            demais=[],
            oculto=True,
            volta_em=visibilidade.volta_em,
        )

    linhas = ranking.calcular(db, campanha)
    podio = ranking.podio(linhas, campanha)
    limite = ranking.posicoes_podio(campanha)
    # Quem ficou fora do pódio, inclusive quem tem zero ponto e colocação de
    # pódio: assim ninguém some do telão.
    no_podio = {id(item) for item in podio}
    demais = [item for item in linhas if id(item) not in no_podio]

    return TelaoSaida(
        campanha=campanha.nome,
        tema=campanha.tema,
        subtitulo=campanha.subtitulo,
        hashtag=campanha.hashtag,
        cor_primaria=campanha.cor_primaria,
        cor_secundaria=campanha.cor_secundaria,
        homologado=campanha.homologada,
        atualizado_em=agora_utc(),
        total_participantes=len(linhas),
        posicoes_podio=limite,
        podio=[_linha_saida(item, campanha, None) for item in podio],
        demais=[_linha_saida(item, campanha, None) for item in demais[:LIMITE_TELAO]],
    )


# --------------------------------------------------------------------------
# Minha gamificação
# --------------------------------------------------------------------------
@pessoal.get("/gamificacao", response_model=MinhaGamificacao)
def minha_gamificacao(db: SessaoDB, usuario: UsuarioParticipante) -> MinhaGamificacao:
    """Painel pessoal de gamificação (seção 14.1)."""
    campanha = campanhas.campanha_do_participante(db, usuario)
    if campanha is None:
        raise NaoEncontrado(
            "Você ainda não está inscrito em nenhuma campanha publicada."
        )

    linhas = ranking.calcular(db, campanha)
    minha = ranking.minha_posicao(linhas, usuario.id)
    distancia = ranking.distancia_para_cima(linhas, usuario.id)
    visibilidade = visibilidade_ranking.situacao(campanha)
    oculto = visibilidade.oculto

    pendentes, possiveis = avaliacao.pendencias_do_participante(db, campanha.id, usuario.id)

    hoje = hoje_local()
    pontos_hoje = sum(
        (
            item.pontos
            for item in db.scalars(
                select(LancamentoPonto).where(
                    LancamentoPonto.campanha_id == campanha.id,
                    LancamentoPonto.usuario_id == usuario.id,
                    resultado_oculto.condicao_lancamento(
                        resultado_oculto.estacoes_ocultas(db, campanha.id)
                    ),
                )
            )
            if data_local(item.criado_em) == hoje
        ),
        Decimal("0.00"),
    )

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

    obtidas = {item.conquista_id for item in conquistas.minhas(db, campanha.id, usuario.id)}
    quando = {
        item.conquista_id: item.conquistado_em
        for item in conquistas.minhas(db, campanha.id, usuario.id)
    }
    catalogo = conquistas.catalogo(db, campanha.id)

    saida_conquistas = []
    for conquista in catalogo:
        item = ConquistaSaida.model_validate(conquista)
        item.conquistada = conquista.id in obtidas
        item.conquistado_em = quando.get(conquista.id)
        saida_conquistas.append(item)

    return MinhaGamificacao(
        campanha=campanha.nome,
        pontos_confirmados=minha.pontos_total if minha else Decimal("0.00"),
        pontos_pendentes=possiveis,
        itens_pendentes=pendentes,
        pontos_perdidos_atraso=avaliacao.pontos_perdidos_por_atraso(
            db, campanha.id, usuario.id
        ),
        pontos_hoje=Decimal(pontos_hoje).quantize(Decimal("0.01")),
        # Ranking oculto: os pontos da pessoa continuam; a posição, não.
        posicao=minha.posicao if minha and not oculto else None,
        posicao_anterior=minha.posicao_anterior if minha and not oculto else None,
        variacao=minha.variacao if minha and not oculto else None,
        total_participantes=0 if oculto else len(linhas),
        posicao_acima=distancia[0] if distancia and not oculto else None,
        pontos_para_subir=distancia[1] if distancia and not oculto else None,
        estacoes_concluidas=concluidas,
        total_estacoes=total_estacoes,
        medalhas=len(obtidas),
        total_medalhas=len(catalogo),
        conquistas=saida_conquistas,
        ranking_oculto=oculto,
        ranking_volta_em=visibilidade.volta_em,
    )


# --------------------------------------------------------------------------
# Notificações
# --------------------------------------------------------------------------
@pessoal.get("/notificacoes", response_model=ResumoNotificacoes)
def listar_notificacoes(
    db: SessaoDB,
    usuario: UsuarioAtual,
    apenas_nao_lidas: bool = False,
    limite: Annotated[int, Query(ge=1, le=100)] = 30,
) -> ResumoNotificacoes:
    consulta = select(Notificacao).where(Notificacao.usuario_id == usuario.id)
    if apenas_nao_lidas:
        consulta = consulta.where(Notificacao.lida_em.is_(None))

    itens = db.scalars(consulta.order_by(Notificacao.criado_em.desc()).limit(limite)).all()
    nao_lidas = (
        db.scalar(
            select(func.count(Notificacao.id)).where(
                Notificacao.usuario_id == usuario.id, Notificacao.lida_em.is_(None)
            )
        )
        or 0
    )

    return ResumoNotificacoes(
        nao_lidas=nao_lidas,
        itens=[NotificacaoSaida.model_validate(item) for item in itens],
    )


@pessoal.post("/notificacoes/{notificacao_id}/ler", response_model=Mensagem)
def marcar_lida(notificacao_id: int, db: SessaoDB, usuario: UsuarioAtual) -> Mensagem:
    notificacao = db.get(Notificacao, notificacao_id)
    if notificacao is None or notificacao.usuario_id != usuario.id:
        raise NaoEncontrado("Notificação não encontrada.")

    notificacoes.marcar_como_lida(db, notificacao)
    db.commit()
    return Mensagem(mensagem="Notificação marcada como lida.")


@pessoal.post("/notificacoes/ler-todas", response_model=Mensagem)
def marcar_todas_lidas(db: SessaoDB, usuario: UsuarioAtual) -> Mensagem:
    pendentes = notificacoes.nao_lidas(db, usuario.id)
    for item in pendentes:
        notificacoes.marcar_como_lida(db, item)
    db.commit()
    return Mensagem(mensagem=f"{len(pendentes)} notificação(ões) marcadas como lidas.")


# --------------------------------------------------------------------------
# Homologação
# --------------------------------------------------------------------------
@homologacao.get("/homologacao", response_model=ProntidaoHomologacao)
def prontidao_homologacao(
    db: SessaoDB, campanha: CampanhaGerida
) -> ProntidaoHomologacao:
    """O que falta para homologar o ranking final (seção 15.2).

    Só contam pendências de participantes: o que restou de quem virou gestor
    não pontua e não pode travar a homologação.
    """
    participantes = campanhas.ids_participantes(campanha.id)
    respostas_pendentes = (
        db.scalar(
            select(func.count(Resposta.id)).where(
                Resposta.campanha_id == campanha.id,
                Resposta.avaliacao_pendente.is_(True),
                Resposta.usuario_id.in_(participantes),
            )
        )
        or 0
    )
    sugestoes_pendentes = (
        db.scalar(
            select(func.count(Sugestao.id)).where(
                Sugestao.campanha_id == campanha.id,
                Sugestao.avaliado_em.is_(None),
                Sugestao.usuario_id.in_(participantes),
            )
        )
        or 0
    )
    total = (
        db.scalar(
            select(func.count()).select_from(
                campanhas.consulta_participantes(campanha.id).subquery()
            )
        )
        or 0
    )

    pendencias: list[str] = []
    if campanha.homologada:
        pendencias.append("O ranking desta campanha já foi homologado.")
    if respostas_pendentes:
        pendencias.append(
            f"{respostas_pendentes} resposta(s) descritiva(s) aguardando avaliação."
        )
    # Sugestão sem pontos (Ideia que Vale) não mexe no ranking: avaliá-la
    # depois não muda nada do que está sendo congelado.
    if sugestoes_pendentes and campanha.pontuacao_maxima_sugestao > 0:
        pendencias.append(f"{sugestoes_pendentes} ideia(s) aguardando avaliação.")
    if campanha.data_fim >= date.today() and campanha.status is StatusCampanha.PUBLICADA:
        pendencias.append(
            "A campanha ainda está no período de participação. "
            "Encerre-a antes de homologar."
        )

    empates = ranking.empates_no_podio(ranking.calcular(db, campanha), campanha)

    return ProntidaoHomologacao(
        pronta=not pendencias,
        pendencias=pendencias,
        total_participantes=total,
        respostas_pendentes=respostas_pendentes,
        sugestoes_pendentes=sugestoes_pendentes,
        empates_no_podio=[
            EmpateNoPodioSaida(
                posicao=empate.posicao,
                pontos=empate.linhas[0].pontos_total,
                participantes=[
                    _linha_saida(linha, campanha, None).participante for linha in empate.linhas
                ],
            )
            for empate in empates
        ],
    )


@homologacao.post("/homologar", response_model=ResultadoHomologacao)
def homologar(
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
    dados: HomologacaoEntrada | None = None,
) -> ResultadoHomologacao:
    """Congela a classificação final.

    Depois disso a pontuação não muda mais sem reabertura administrativa
    auditável (seção 15.2). Empate no pódio só é aceito com o resultado do
    sorteio do encerramento, que fica gravado na auditoria.
    """
    if campanha.homologada:
        raise Conflito("O ranking desta campanha já foi homologado.")

    prontidao = prontidao_homologacao(db, campanha)
    if not prontidao.pronta:
        raise Conflito(
            "Ainda não é possível homologar: " + " ".join(prontidao.pendencias)
        )

    sorteios: dict[int, list[int]] = {}
    for sorteio in (dados.sorteios if dados else []):
        if sorteio.posicao in sorteios:
            raise Conflito(f"A {sorteio.posicao}ª posição foi informada duas vezes.")
        sorteios[sorteio.posicao] = sorteio.ordem

    # Quem fechou a página no meio de um jogo fica com o último progresso
    # (dossiê, seção 4); a partida em aberto é encerrada agora, antes de
    # congelar. No Contra o Relógio, partida sem fim vale 0.
    # Antes, as partidas com tempo que acabou: fecham no fim do tempo, não agora.
    abandonadas = cronometro.fechar_esgotadas(db, campanha)
    abandonadas += partidas_jogo.encerrar_abandonadas(db, campanha)

    momento = agora_utc()
    total = ranking.congelar(db, campanha, momento, sorteios)
    campanha.homologada_em = momento
    campanha.homologada_por_id = autor.id

    for participante_id in db.scalars(campanhas.ids_participantes(campanha.id)):
        notificacoes.criar(
            db,
            usuario_id=participante_id,
            campanha_id=campanha.id,
            tipo=TipoNotificacao.RANKING_HOMOLOGADO,
            titulo="Ranking final homologado",
            mensagem=f"A classificação da campanha {campanha.nome} foi homologada.",
            link="/ranking",
        )

    descricao = f"{total} posição(ões) congeladas."
    if abandonadas:
        descricao += f" {abandonadas} partida(s) em aberto encerrada(s) com o último progresso."
    if sorteios:
        descricao += f" Empate no pódio decidido por sorteio em {len(sorteios)} colocação(ões)."
    auditoria.registrar(
        db,
        acao="RANKING_HOMOLOGADO",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=descricao,
        dados_novos=(
            {
                "sorteios": [
                    {"posicao": posicao, "ordem": ordem}
                    for posicao, ordem in sorted(sorteios.items())
                ]
            }
            if sorteios
            else None
        ),
        ip=ip,
    )
    db.commit()

    return ResultadoHomologacao(
        homologado_em=momento,
        posicoes_congeladas=total,
        mensagem=(
            f"Ranking homologado com {total} posição(ões). "
            "A pontuação não pode mais ser alterada."
        ),
    )


@homologacao.get("/ranking-homologado", response_model=list[LinhaDoRanking])
def ranking_final(
    db: SessaoDB, campanha: CampanhaVisivel, usuario: UsuarioAtual
) -> list[LinhaDoRanking]:
    """Classificação congelada, como ficou na homologação."""
    if not campanha.homologada:
        raise Conflito("Esta campanha ainda não teve o ranking homologado.")
    # O tempo somado é só da gestão (ver _linha_saida); no modo colaborador, não.
    gestao = campanhas.e_gestor(db, campanha.id, usuario) and not usuario.modo_colaborador
    # Ranking oculto pela gestão vale também para a classificação congelada.
    if visibilidade_ranking.oculto_para(campanha, gestao=gestao).oculto:
        return []

    saida: list[LinhaDoRanking] = []
    for linha in ranking.homologado(db, campanha.id):
        participante = db.get(Usuario, linha.usuario_id)
        if participante is None:
            continue
        saida.append(
            LinhaDoRanking(
                posicao=linha.posicao,
                participante=ParticipanteNoRanking(
                    id=participante.id,
                    nome_completo=participante.nome_completo,
                    foto_url=(
                        None
                        if participante.ocultar_foto_ranking
                        else participante.foto_url
                    ),
                    setor=(
                        participante.setor.nome
                        if campanha.exibe_setor_no_ranking and participante.setor
                        else None
                    ),
                    turno=participante.turno.nome if participante.turno else None,
                ),
                pontos=linha.pontos_total,
                pontos_objetivos=linha.pontos_objetivos,
                pontos_sugestoes=linha.pontos_sugestoes,
                concluiu_jornada=linha.concluido_em is not None,
                estacoes_concluidas=linha.estacoes_concluidas,
                notas_maximas=linha.notas_maximas,
                itens_afetados=linha.itens_afetados,
                tempo_segundos=linha.tempo_segundos if gestao else None,
                desempate_por_sorteio=linha.desempate_por_sorteio,
                eu=participante.id == usuario.id,
            )
        )
    return saida


@homologacao.post("/reabrir-ranking", response_model=Mensagem)
def reabrir_ranking(
    db: SessaoDB, campanha: CampanhaGerida, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    """Reabertura administrativa da homologação (seção 15.2).

    Exclusiva do administrador e sempre registrada na auditoria: é o
    procedimento previsto para corrigir um ranking já congelado.
    """
    if autor.perfil is not PerfilUsuario.ADMIN:
        raise SemPermissao(
            "Somente o administrador pode reabrir um ranking homologado."
        )
    if not campanha.homologada:
        raise Conflito("Esta campanha não está homologada.")

    campanha.homologada_em = None
    campanha.homologada_por_id = None

    auditoria.registrar(
        db,
        acao="RANKING_REABERTO",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao="Homologação revertida por procedimento administrativo.",
        ip=ip,
    )
    db.commit()
    return Mensagem(
        mensagem="Homologação revertida. A classificação volta a ser provisória."
    )
