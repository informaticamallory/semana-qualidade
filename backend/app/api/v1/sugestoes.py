"""Sugestões de melhoria: envio pelo colaborador e avaliação pelo gestor."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi import status as http
from sqlalchemy import func, select

from app.api.deps import (
    IpCliente,
    SessaoDB,
    UsuarioAtual,
    UsuarioGestao,
    UsuarioParticipante,
)
from app.core.erros import NaoEncontrado
from app.models.campanha import Campanha, Estacao
from app.models.enums import StatusSugestao
from app.models.organizacao import Setor
from app.models.sugestao import BENEFICIOS_PADRAO, AvaliacaoSugestao, Sugestao
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem
from app.schemas.sugestao import (
    AvaliacaoNoHistorico,
    AvaliacaoSugestaoEntrada,
    BeneficioDisponivel,
    MinhaSugestao,
    PrazoDasIdeias,
    ResultadoAvaliacaoSugestao,
    ResumoSugestoes,
    StatusEntrada,
    SugestaoDetalhe,
    SugestaoEntrada,
    SugestaoGestor,
)
from app.schemas.usuario import UsuarioResumo
from app.services import auditoria, campanhas
from app.services import conquistas as servico_conquistas
from app.services import partidas as servico_partidas
from app.services import respostas as servico_respostas
from app.services import sugestoes as servico
from app.services.pontuacao import percentual_recebido
from app.services.sugestoes import ROTULO_BENEFICIO

participante = APIRouter(prefix="/jornada/sugestoes", tags=["Sugestões de melhoria"])
gestao = APIRouter(
    prefix="/campanhas/{campanha_id}/sugestoes", tags=["Avaliação de sugestões"]
)


def campanha_do_gestor(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> Campanha:
    return campanhas.obter_para_gestao(db, campanha_id, autor)


CampanhaGerida = Annotated[Campanha, Depends(campanha_do_gestor)]


def _campanha_do_participante(db: SessaoDB, usuario: Usuario) -> Campanha:
    campanha = campanhas.campanha_do_participante(db, usuario)
    if campanha is None:
        raise NaoEncontrado(
            "Você ainda não está inscrito em nenhuma campanha publicada. "
            "Procure a gestão da qualidade."
        )
    return campanha


def _historico_saida(avaliacao: AvaliacaoSugestao) -> AvaliacaoNoHistorico:
    saida = AvaliacaoNoHistorico.model_validate(avaliacao)
    saida.avaliador = (
        UsuarioResumo.model_validate(avaliacao.avaliador)
        if avaliacao.avaliador is not None
        else None
    )
    return saida


def _minha_saida(db: SessaoDB, sugestao: Sugestao) -> MinhaSugestao:
    saida = MinhaSugestao.model_validate(sugestao)
    vigente = servico.avaliacao_vigente(db, sugestao.id)
    # A justificativa do gestor é devolutiva ao autor; a observação interna não.
    saida.justificativa = vigente.justificativa if vigente else None
    return saida


def _gestor_saida(db: SessaoDB, campanha: Campanha, sugestao: Sugestao) -> SugestaoGestor:
    estacao = db.get(Estacao, sugestao.estacao_id) if sugestao.estacao_id else None
    vigente = servico.avaliacao_vigente(db, sugestao.id)
    total = (
        db.scalar(
            select(func.count(AvaliacaoSugestao.id)).where(
                AvaliacaoSugestao.sugestao_id == sugestao.id
            )
        )
        or 0
    )

    setor = sugestao.usuario.setor if sugestao.usuario else None
    return SugestaoGestor(
        id=sugestao.id,
        participante=UsuarioResumo.model_validate(sugestao.usuario),
        area=setor.area.nome if setor and setor.area else None,
        estacao=estacao.nome if estacao else None,
        onde=sugestao.onde,
        problema=sugestao.problema,
        descricao=sugestao.descricao,
        beneficios=list(sugestao.beneficios or []),
        enviado_em=sugestao.enviado_em,
        dias_atraso=sugestao.dias_atraso,
        percentual_disponivel=percentual_recebido(
            sugestao.dias_atraso, campanha.politica_atraso
        ),
        pontuavel=sugestao.pontuavel,
        status=sugestao.status,
        destaque=sugestao.destaque,
        nota_original=sugestao.nota_original,
        pontuacao_final=sugestao.pontuacao_final,
        avaliado_em=sugestao.avaliado_em,
        avaliacao_vigente=_historico_saida(vigente) if vigente else None,
        total_avaliacoes=total,
    )


# --------------------------------------------------------------------------
# Colaborador
# --------------------------------------------------------------------------
@participante.get("/beneficios", response_model=list[BeneficioDisponivel])
def beneficios_disponiveis(usuario: UsuarioAtual) -> list[BeneficioDisponivel]:
    """Catálogo fixo; a gestão também o usa nas telas de avaliação e relatório."""
    return [
        BeneficioDisponivel(codigo=codigo, rotulo=ROTULO_BENEFICIO[codigo])
        for codigo in BENEFICIOS_PADRAO
    ]


@participante.get("/prazo", response_model=PrazoDasIdeias)
def prazo_das_ideias(db: SessaoDB, usuario: UsuarioParticipante) -> PrazoDasIdeias:
    """O último dia de envio, para a tela avisar antes e fechar depois."""
    campanha = _campanha_do_participante(db, usuario)
    return PrazoDasIdeias(
        sugestoes_ate=campanha.sugestoes_ate,
        encerrado=servico.prazo_encerrado(campanha),
    )


@participante.get("", response_model=list[MinhaSugestao])
def minhas_sugestoes(db: SessaoDB, usuario: UsuarioParticipante) -> list[MinhaSugestao]:
    campanha = _campanha_do_participante(db, usuario)
    return [
        _minha_saida(db, item) for item in servico.minhas(db, campanha.id, usuario.id)
    ]


@participante.post("", response_model=MinhaSugestao, status_code=http.HTTP_201_CREATED)
def enviar_sugestao(
    dados: SugestaoEntrada, db: SessaoDB, usuario: UsuarioParticipante, ip: IpCliente
) -> MinhaSugestao:
    """Envia uma sugestão de melhoria (seção 12, estação 6).

    A sugestão conclui a estação MELHORAR. Só a primeira da campanha é
    pontuável; as demais ficam registradas para o gestor consultar.
    """
    campanha = _campanha_do_participante(db, usuario)

    sugestao = servico.enviar(
        db,
        campanha=campanha,
        usuario=usuario,
        descricao=dados.descricao,
        beneficios=dados.beneficios,
        onde=dados.onde,
        problema=dados.problema,
    )

    estacao = servico.estacao_de_melhoria(db, campanha.id)
    if estacao is not None:
        # Mandar a Ideia que Vale também abre a partida da estação. A ideia é
        # opcional: a estação conclui com o jogo.
        servico_partidas.comecar(db, campanha=campanha, usuario=usuario, estacao=estacao)
        servico_respostas.marcar_inicio(db, campanha, usuario, estacao)
        servico_respostas.atualizar_progresso(db, campanha, usuario, estacao)
        servico_respostas.atualizar_passaporte(db, campanha, usuario)
        servico_conquistas.avaliar(db, campanha, usuario)

    auditoria.registrar(
        db,
        acao="SUGESTAO_ENVIADA",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        descricao=f"{len(sugestao.beneficios)} benefício(s) indicado(s).",
        ip=ip,
    )
    db.commit()
    db.refresh(sugestao)
    return _minha_saida(db, sugestao)


# --------------------------------------------------------------------------
# Gestor
# --------------------------------------------------------------------------
@gestao.get("/resumo", response_model=ResumoSugestoes)
def resumo(db: SessaoDB, campanha: CampanhaGerida) -> ResumoSugestoes:
    por_status = servico.contar_por_status(db, campanha.id)
    total = sum(por_status.values())
    pendentes = por_status.get(StatusSugestao.RECEBIDA.value, 0) + por_status.get(
        StatusSugestao.EM_ANALISE.value, 0
    )
    destaques = (
        db.scalar(
            select(func.count(Sugestao.id)).where(
                Sugestao.campanha_id == campanha.id,
                Sugestao.destaque.is_(True),
                Sugestao.usuario_id.in_(campanhas.ids_participantes(campanha.id)),
            )
        )
        or 0
    )

    return ResumoSugestoes(
        total=total,
        por_status=por_status,
        pendentes=pendentes,
        destaques=destaques,
        pontuacao_maxima=campanha.pontuacao_maxima_sugestao,
    )


@gestao.get("", response_model=list[SugestaoGestor])
def listar(
    db: SessaoDB,
    campanha: CampanhaGerida,
    status_sugestao: Annotated[StatusSugestao | None, Query(alias="status")] = None,
    destaque: bool | None = None,
    setor_id: int | None = None,
    turno_id: int | None = None,
    area_id: int | None = None,
    usuario_id: int | None = None,
    busca: Annotated[str | None, Query(description="Nome, matrícula ou texto")] = None,
) -> list[SugestaoGestor]:
    """Sugestões da campanha, com os filtros da seção 20."""
    consulta = (
        select(Sugestao)
        .join(Usuario, Usuario.id == Sugestao.usuario_id)
        .where(
            Sugestao.campanha_id == campanha.id,
            # A ideia do gestor no modo colaborador não concorre às melhores.
            Sugestao.usuario_id.in_(campanhas.ids_participantes(campanha.id)),
        )
    )

    if status_sugestao is not None:
        consulta = consulta.where(Sugestao.status == status_sugestao)
    if destaque is not None:
        consulta = consulta.where(Sugestao.destaque.is_(destaque))
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)
    if turno_id is not None:
        consulta = consulta.where(Usuario.turno_id == turno_id)
    if usuario_id is not None:
        consulta = consulta.where(Sugestao.usuario_id == usuario_id)
    if area_id is not None:
        consulta = consulta.where(
            Usuario.setor_id.in_(select(Setor.id).where(Setor.area_id == area_id))
        )
    if busca:
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            Usuario.nome_completo.ilike(termo)
            | Usuario.matricula.ilike(termo)
            | Sugestao.descricao.ilike(termo)
            | Sugestao.onde.ilike(termo)
            | Sugestao.problema.ilike(termo)
        )

    itens = db.scalars(consulta.order_by(Sugestao.enviado_em)).all()
    return [_gestor_saida(db, campanha, item) for item in itens]


@gestao.get("/{sugestao_id}", response_model=SugestaoDetalhe)
def obter(sugestao_id: int, db: SessaoDB, campanha: CampanhaGerida) -> SugestaoDetalhe:
    sugestao = servico.obter(db, campanha, sugestao_id)
    base = _gestor_saida(db, campanha, sugestao)
    return SugestaoDetalhe(
        **base.model_dump(),
        historico=[
            _historico_saida(item) for item in servico.historico(db, sugestao.id)
        ],
    )


@gestao.post("/{sugestao_id}/avaliar", response_model=ResultadoAvaliacaoSugestao)
def avaliar(
    sugestao_id: int,
    dados: AvaliacaoSugestaoEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> ResultadoAvaliacaoSugestao:
    """Atribui nota à sugestão.

    A decisão sobre o valor da sugestão é do gestor da qualidade: o sistema
    não pontua sozinho nem classifica por inteligência artificial (seção 13.3).
    """
    campanhas.garantir_editavel(campanha, "avaliar sugestões")
    sugestao = servico.obter(db, campanha, sugestao_id)

    reavaliacao = servico.avaliacao_vigente(db, sugestao.id) is not None
    nota_anterior = sugestao.nota_original

    efeito = servico.avaliar(
        db,
        campanha=campanha,
        sugestao=sugestao,
        autor=autor,
        nota=Decimal(dados.nota),
        justificativa=dados.justificativa,
        status=dados.status,
        destaque=dados.destaque,
        observacao_interna=dados.observacao_interna,
        motivo_revisao=dados.motivo_revisao,
    )

    auditoria.registrar(
        db,
        acao="SUGESTAO_REAVALIADA" if reavaliacao else "SUGESTAO_AVALIADA",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=dados.motivo_revisao or dados.justificativa,
        dados_anteriores={"nota": str(nota_anterior) if nota_anterior else None},
        dados_novos={
            "nota": str(sugestao.nota_original),
            "pontos": str(efeito.pontos_depois),
            "status": sugestao.status.value,
            "destaque": sugestao.destaque,
        },
        ip=ip,
    )
    db.commit()
    db.refresh(sugestao)

    if not sugestao.pontuavel:
        mensagem = (
            "Sugestão avaliada. Como não é a primeira do participante nesta campanha, "
            "ela não gera pontos."
        )
    elif reavaliacao:
        mensagem = (
            f"Avaliação revisada. Ajuste de {efeito.delta} ponto(s) lançado."
            if efeito.delta
            else "Avaliação revisada. A pontuação não mudou."
        )
    else:
        mensagem = f"Sugestão avaliada: {sugestao.pontuacao_final} ponto(s) creditado(s)."

    return ResultadoAvaliacaoSugestao(
        sugestao_id=sugestao.id,
        nota_original=sugestao.nota_original or Decimal("0.00"),
        dias_atraso=sugestao.dias_atraso,
        fator_reducao=sugestao.fator_reducao or Decimal("1.000000"),
        pontuacao_final=sugestao.pontuacao_final or Decimal("0.00"),
        pontos_creditados=efeito.pontos_depois,
        delta=efeito.delta,
        mensagem=mensagem,
    )


@gestao.patch("/{sugestao_id}/status", response_model=SugestaoGestor)
def mudar_status(
    sugestao_id: int,
    dados: StatusEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> SugestaoGestor:
    """Move a sugestão no fluxo sem atribuir nota (seção 13.2)."""
    campanhas.garantir_editavel(campanha, "alterar sugestões")
    sugestao = servico.obter(db, campanha, sugestao_id)
    anterior = sugestao.status

    servico.mudar_status(db, sugestao=sugestao, status=dados.status, autor=autor)

    auditoria.registrar(
        db,
        acao="SUGESTAO_STATUS_ALTERADO",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_anteriores={"status": anterior.value},
        dados_novos={"status": dados.status.value},
        ip=ip,
    )
    db.commit()
    db.refresh(sugestao)
    return _gestor_saida(db, campanha, sugestao)


@gestao.get("/{sugestao_id}/historico", response_model=list[AvaliacaoNoHistorico])
def historico(
    sugestao_id: int, db: SessaoDB, campanha: CampanhaGerida
) -> list[AvaliacaoNoHistorico]:
    """Todas as avaliações já feitas, inclusive as substituídas (seção 13.5)."""
    sugestao = servico.obter(db, campanha, sugestao_id)
    return [_historico_saida(item) for item in servico.historico(db, sugestao.id)]


@gestao.post("/{sugestao_id}/destaque", response_model=SugestaoGestor)
def escolher_destaque(
    sugestao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> SugestaoGestor:
    """Escolhe a ideia entre as melhores, com um clique (tela de Ideias)."""
    campanhas.garantir_editavel(campanha, "alterar sugestões")
    sugestao = servico.obter(db, campanha, sugestao_id)
    servico.escolher_como_melhor(db, campanha=campanha, sugestao=sugestao, autor=autor)
    auditoria.registrar(
        db,
        acao="SUGESTAO_DESTAQUE_ESCOLHIDO",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    db.refresh(sugestao)
    return _gestor_saida(db, campanha, sugestao)


@gestao.delete("/{sugestao_id}/destaque", response_model=Mensagem)
def remover_destaque(
    sugestao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> Mensagem:
    campanhas.garantir_editavel(campanha, "alterar sugestões")
    sugestao = servico.obter(db, campanha, sugestao_id)
    sugestao.destaque = False
    # Quem saiu da escolha volta a ser só avaliada (ou recebida, sem nota).
    if sugestao.status is StatusSugestao.SELECIONADA:
        sugestao.status = (
            StatusSugestao.AVALIADA if sugestao.avaliado_em else StatusSugestao.RECEBIDA
        )

    auditoria.registrar(
        db,
        acao="SUGESTAO_DESTAQUE_REMOVIDO",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem="Destaque removido.")
