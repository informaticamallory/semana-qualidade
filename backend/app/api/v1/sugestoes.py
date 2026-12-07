"""Sugestões de melhoria: envio pelo colaborador e avaliação pela gestão.

O avaliador de ideias (participante marcado pelo Superadmin) também dá nota,
com as regras de ``campanha_das_ideias``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi import status as http
from sqlalchemy import func, select

from app.api.deps import (
    IpCliente,
    SessaoDB,
    UsuarioAtual,
    UsuarioGestao,
    UsuarioParticipante,
    UsuarioSuperadmin,
)
from app.core.armazenamento import url_anexo_ideia
from app.core.erros import NaoEncontrado, SemPermissao
from app.models.campanha import Campanha, Estacao
from app.models.enums import StatusSugestao
from app.models.organizacao import Setor
from app.models.sugestao import BENEFICIOS_PADRAO, AvaliacaoSugestao, Sugestao
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem
from app.schemas.sugestao import (
    AnexoDaIdeia,
    AvaliacaoDoAvaliador,
    AvaliacaoNoHistorico,
    AvaliacaoSugestaoEntrada,
    BeneficioDisponivel,
    ExclusaoDeIdeiaEntrada,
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
from app.services import anexos_ideia, auditoria, campanhas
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


def campanha_das_ideias(campanha_id: int, db: SessaoDB, usuario: UsuarioAtual) -> Campanha:
    """Campanha cujas ideias o usuário pode ler e avaliar.

    A gestão, em qualquer campanha. O avaliador de ideias (participante com a
    marcação do Superadmin) só na campanha que ele joga, e só a partir do dia
    seguinte ao prazo das ideias: antes disso ele ainda concorre e leria as
    ideias dos colegas. Escolher as melhores e mudar a situação continuam só
    com a gestão (``CampanhaGerida``).
    """
    if usuario.administrativo:
        return campanhas.obter_para_gestao(db, campanha_id, usuario)
    if not usuario.avaliador_de_ideias:
        raise SemPermissao("Esta área é exclusiva da gestão da qualidade.")
    campanha = campanhas.campanha_do_participante(db, usuario)
    if campanha is None or campanha.id != campanha_id:
        raise SemPermissao("Você avalia apenas as ideias da campanha de que participa.")
    if not servico.avaliacao_aberta_para_avaliadores(campanha):
        abre = servico.abertura_para_avaliadores(campanha)
        raise SemPermissao(f"A avaliação das ideias abre em {abre:%d/%m/%Y}.")
    return campanha


CampanhaDasIdeias = Annotated[Campanha, Depends(campanha_das_ideias)]


def _campanha_do_participante(db: SessaoDB, usuario: Usuario) -> Campanha:
    campanha = campanhas.campanha_do_participante(db, usuario)
    if campanha is None:
        raise NaoEncontrado(
            "Você ainda não está inscrito em nenhuma campanha publicada. "
            "Procure a gestão da qualidade."
        )
    return campanha


def _historico_saida(avaliacao: AvaliacaoSugestao, interno: bool = True) -> AvaliacaoNoHistorico:
    saida = AvaliacaoNoHistorico.model_validate(avaliacao)
    saida.avaliador = (
        UsuarioResumo.model_validate(avaliacao.avaliador)
        if avaliacao.avaliador is not None
        else None
    )
    if not interno:
        # A observação interna é só da gestão; o avaliador de ideias não a vê.
        saida.observacao_interna = None
    return saida


def _anexo_saida(sugestao: Sugestao) -> AnexoDaIdeia | None:
    url = url_anexo_ideia(sugestao.id, sugestao.anexo_path)
    if url is None:
        return None
    return AnexoDaIdeia(
        nome=sugestao.anexo_nome or "anexo",
        tipo=sugestao.anexo_tipo or anexos_ideia.IMAGEM,
        tamanho=sugestao.anexo_tamanho or 0,
        url=url,
    )


def _minha_saida(db: SessaoDB, sugestao: Sugestao) -> MinhaSugestao:
    saida = MinhaSugestao.model_validate(sugestao)
    saida.anexo = _anexo_saida(sugestao)
    vigente = servico.avaliacao_vigente(db, sugestao.id)
    # A justificativa do gestor é devolutiva ao autor; a observação interna não.
    saida.justificativa = vigente.justificativa if vigente else None
    return saida


def _gestor_saida(
    db: SessaoDB, campanha: Campanha, sugestao: Sugestao, interno: bool = True
) -> SugestaoGestor:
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
        avaliacao_vigente=_historico_saida(vigente, interno) if vigente else None,
        total_avaliacoes=total,
        anexo=_anexo_saida(sugestao),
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


@participante.get("/avaliacao", response_model=AvaliacaoDoAvaliador)
def avaliacao_do_avaliador(db: SessaoDB, usuario: UsuarioAtual) -> AvaliacaoDoAvaliador:
    """Para o avaliador de ideias: a campanha que ele avalia e desde quando."""
    if not usuario.avaliador_de_ideias:
        raise SemPermissao("Sua conta não está marcada para avaliar as ideias.")
    campanha = _campanha_do_participante(db, usuario)
    return AvaliacaoDoAvaliador(
        campanha_id=campanha.id,
        campanha=campanha.nome,
        aberta=servico.avaliacao_aberta_para_avaliadores(campanha),
        abre_em=servico.abertura_para_avaliadores(campanha),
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
    # Com a estação aberta (a ideia ganhou referência de liberação), mandar a
    # Ideia que Vale também abre a partida da estação. Antes de a estação abrir
    # a ideia é só registrada: a partida e o progresso esperam a estação. A
    # ideia é opcional: a estação conclui com o jogo.
    if estacao is not None and sugestao.liberado_em is not None:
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


@participante.post("/{sugestao_id}/anexo", response_model=MinhaSugestao)
def anexar_arquivo(
    sugestao_id: int,
    db: SessaoDB,
    usuario: UsuarioParticipante,
    ip: IpCliente,
    arquivo: UploadFile = File(..., description="Imagem (JPG, PNG, WebP) ou PDF, até 10 MB"),
) -> MinhaSugestao:
    """Anexa uma imagem ou um PDF à própria ideia (opcional, pedido de 07/12/2026).

    Só o autor anexa, e só enquanto a ideia não foi avaliada. Um anexo por
    ideia: mandar outro troca o anterior.
    """
    sugestao = db.get(Sugestao, sugestao_id)
    if sugestao is None or sugestao.usuario_id != usuario.id:
        raise NaoEncontrado("Ideia não encontrada.")
    # Lê no máximo 1 byte além do limite: o resto nem chega à memória.
    dados = arquivo.file.read(anexos_ideia.LIMITE_BYTES + 1)
    anterior = anexos_ideia.anexar(sugestao, dados, arquivo.filename)
    auditoria.registrar(
        db,
        acao="SUGESTAO_ANEXO",
        entidade="sugestoes",
        entidade_id=sugestao.id,
        campanha_id=sugestao.campanha_id,
        usuario_id=usuario.id,
        descricao=f"{sugestao.anexo_tipo}: {sugestao.anexo_nome}",
        ip=ip,
    )
    db.commit()
    anexos_ideia.apagar_arquivo(anterior)
    db.refresh(sugestao)
    return _minha_saida(db, sugestao)


# --------------------------------------------------------------------------
# Gestor
# --------------------------------------------------------------------------
@gestao.get("/resumo", response_model=ResumoSugestoes)
def resumo(db: SessaoDB, campanha: CampanhaDasIdeias) -> ResumoSugestoes:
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
    campanha: CampanhaDasIdeias,
    usuario: UsuarioAtual,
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
    return [_gestor_saida(db, campanha, item, usuario.administrativo) for item in itens]


@gestao.get("/{sugestao_id}", response_model=SugestaoDetalhe)
def obter(
    sugestao_id: int, db: SessaoDB, campanha: CampanhaDasIdeias, usuario: UsuarioAtual
) -> SugestaoDetalhe:
    interno = usuario.administrativo
    sugestao = servico.obter(db, campanha, sugestao_id)
    base = _gestor_saida(db, campanha, sugestao, interno)
    return SugestaoDetalhe(
        **base.model_dump(),
        historico=[
            _historico_saida(item, interno) for item in servico.historico(db, sugestao.id)
        ],
    )


@gestao.post("/{sugestao_id}/avaliar", response_model=ResultadoAvaliacaoSugestao)
def avaliar(
    sugestao_id: int,
    dados: AvaliacaoSugestaoEntrada,
    db: SessaoDB,
    campanha: CampanhaDasIdeias,
    autor: UsuarioAtual,
    ip: IpCliente,
) -> ResultadoAvaliacaoSugestao:
    """Atribui nota à sugestão.

    A decisão sobre o valor da sugestão é de uma pessoa — gestão ou avaliador
    de ideias: o sistema não pontua sozinho nem classifica por inteligência
    artificial (seção 13.3). Ninguém avalia a própria ideia.
    """
    campanhas.garantir_editavel(campanha, "avaliar ideias")
    sugestao = servico.obter(db, campanha, sugestao_id)

    vigente = servico.avaliacao_vigente(db, sugestao.id)
    reavaliacao = vigente is not None
    nota_anterior = sugestao.nota_original

    status_novo, destaque, observacao = dados.status, dados.destaque, dados.observacao_interna
    if not autor.administrativo:
        # O avaliador só dá a nota: a escolha das melhores e a observação
        # interna continuam como a gestão deixou.
        destaque = sugestao.destaque
        status_novo = StatusSugestao.SELECIONADA if destaque else StatusSugestao.AVALIADA
        observacao = vigente.observacao_interna if vigente else None

    efeito = servico.avaliar(
        db,
        campanha=campanha,
        sugestao=sugestao,
        autor=autor,
        nota=Decimal(dados.nota),
        justificativa=dados.justificativa,
        status=status_novo,
        destaque=destaque,
        observacao_interna=observacao,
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
            "Ideia avaliada. Como não é a primeira do participante nesta campanha, "
            "ela não gera pontos."
        )
    elif reavaliacao:
        mensagem = (
            f"Avaliação revisada. Ajuste de {efeito.delta} ponto(s) lançado."
            if efeito.delta
            else "Avaliação revisada. A pontuação não mudou."
        )
    else:
        mensagem = f"Ideia avaliada: {sugestao.pontuacao_final} ponto(s) creditado(s)."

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
    campanhas.garantir_editavel(campanha, "alterar ideias")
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
    sugestao_id: int, db: SessaoDB, campanha: CampanhaDasIdeias, usuario: UsuarioAtual
) -> list[AvaliacaoNoHistorico]:
    """Todas as avaliações já feitas, inclusive as substituídas (seção 13.5)."""
    sugestao = servico.obter(db, campanha, sugestao_id)
    return [
        _historico_saida(item, usuario.administrativo)
        for item in servico.historico(db, sugestao.id)
    ]


@gestao.post("/{sugestao_id}/destaque", response_model=SugestaoGestor)
def escolher_destaque(
    sugestao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> SugestaoGestor:
    """Escolhe a ideia entre as melhores, com um clique (tela de Ideias)."""
    campanhas.garantir_editavel(campanha, "alterar ideias")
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
    campanhas.garantir_editavel(campanha, "alterar ideias")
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


@gestao.post("/{sugestao_id}/excluir", response_model=Mensagem)
def excluir_ideia(
    sugestao_id: int,
    dados: ExclusaoDeIdeiaEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> Mensagem:
    """Apaga a ideia de vez, com motivo. Só o Superadmin (pedido de 07/12/2026).

    O que existia (textos, nota, pontos) fica no Histórico Administrativo.
    """
    campanhas.garantir_editavel(campanha, "excluir ideias")
    sugestao = servico.obter(db, campanha, sugestao_id)
    nome = sugestao.usuario.nome_completo if sugestao.usuario else "participante"
    anexo = sugestao.anexo_path
    registro = servico.excluir(db, campanha=campanha, sugestao=sugestao, autor=autor)

    auditoria.registrar(
        db,
        acao="SUGESTAO_EXCLUIDA",
        entidade="sugestoes",
        entidade_id=sugestao_id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=dados.motivo.strip(),
        dados_anteriores=registro,
        ip=ip,
    )
    db.commit()
    anexos_ideia.apagar_arquivo(anexo)

    pontos = Decimal(str(registro["pontos_retirados"]))
    detalhe = f" {pontos} ponto(s) saíram do ranking." if pontos else ""
    if "passou_a_valer" in registro:
        detalhe += " A ideia seguinte dessa pessoa passou a contar pontos."
    return Mensagem(mensagem=f"Ideia de {nome} excluída.{detalhe}")
