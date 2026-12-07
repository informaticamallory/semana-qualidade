"""Gestão de campanhas, estações e calendário de desafios."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.api.deps import IpCliente, SessaoDB, UsuarioGestao
from app.core import armazenamento
from app.core.erros import Conflito
from app.models.campanha import Campanha, CampanhaGestor, DesafioDiario, Estacao
from app.models.enums import StatusCampanha, StatusConteudo
from app.models.questao import Questao
from app.schemas.campanha import (
    CampanhaAtualizacao,
    CampanhaCriacao,
    CampanhaDetalhe,
    CampanhaResumo,
    DesafioEntrada,
    DesafioSaida,
    EstacaoAtualizacao,
    EstacaoEntrada,
    EstacaoSaida,
    EstacoesPadraoEntrada,
    EstadoDesafioSaida,
    ExclusaoCampanha,
    GestorVinculado,
    PendenciaSaida,
    ProntidaoCampanha,
    TempoDaEstacaoEntrada,
    VincularGestorEntrada,
)
from app.schemas.comum import Mensagem, Pagina
from app.schemas.usuario import UsuarioResumo
from app.services import auditoria, calendario, campanha_teste, cronometro, curiosidades
from app.services import campanhas as servico
from app.services.usuarios import obter_ou_404

router = APIRouter(prefix="/campanhas", tags=["Campanhas"])


# --------------------------------------------------------------------------
# Montagem das respostas
# --------------------------------------------------------------------------
def _detalhe(db: SessaoDB, campanha: Campanha) -> CampanhaDetalhe:
    saida = CampanhaDetalhe.model_validate(campanha)
    saida.curiosidade_encerramento_sugerida = curiosidades.SUGESTAO_ENCERRAMENTO
    saida.total_estacoes = (
        db.scalar(select(func.count(Estacao.id)).where(Estacao.campanha_id == campanha.id)) or 0
    )
    saida.total_inscritos = (
        db.scalar(
            select(func.count()).select_from(
                servico.consulta_participantes(campanha.id).subquery()
            )
        )
        or 0
    )
    return saida


def _estacao_saida(db: SessaoDB, campanha: Campanha, estacao: Estacao) -> EstacaoSaida:
    saida = EstacaoSaida.model_validate(estacao)
    saida.curiosidade_sugerida = curiosidades.sugestao_da_estacao(estacao)
    saida.tempo_travado = cronometro.tem_partida(db, estacao.id)

    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    if desafio is not None:
        saida.desafio = DesafioSaida.model_validate(desafio)
        estado = calendario.estado(desafio, campanha)
        saida.estado = EstadoDesafioSaida(
            situacao=estado.situacao,
            liberado_em=estado.liberado_em,
            encerra_em=estado.encerra_em,
            dias_atraso=estado.dias_atraso,
            percentual_disponivel=estado.percentual_disponivel,
            aceita_resposta=estado.aceita_resposta,
            atrasado=estado.atrasado,
            bloqueado_pela_gestao=estado.bloqueado_pela_gestao,
        )

    saida.total_questoes = (
        db.scalar(select(func.count(Questao.id)).where(Questao.estacao_id == estacao.id)) or 0
    )
    saida.questoes_publicadas = (
        db.scalar(
            select(func.count(Questao.id)).where(
                Questao.estacao_id == estacao.id,
                Questao.status == StatusConteudo.PUBLICADA,
            )
        )
        or 0
    )
    return saida


# --------------------------------------------------------------------------
# Campanhas
# --------------------------------------------------------------------------
@router.get("", response_model=Pagina[CampanhaResumo])
def listar(
    db: SessaoDB,
    autor: UsuarioGestao,
    status_campanha: Annotated[StatusCampanha | None, Query(alias="status")] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Pagina[CampanhaResumo]:
    """Todas as campanhas: Superadmin e Gestor da Qualidade administram todas."""
    consulta = servico.consulta_visivel(autor)
    if status_campanha is not None:
        consulta = consulta.where(Campanha.status == status_campanha)

    total = db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    # As reais primeiro: a de teste nunca vira a campanha padrão das telas.
    itens = db.scalars(
        consulta.order_by(
            Campanha.eh_teste.asc(), Campanha.data_inicio.desc(), Campanha.id.desc()
        )
        .offset((pagina - 1) * tamanho)
        .limit(tamanho)
    ).all()

    return Pagina(
        itens=[CampanhaResumo.model_validate(item) for item in itens],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
    )


@router.post("", response_model=CampanhaDetalhe, status_code=status.HTTP_201_CREATED)
def criar(
    dados: CampanhaCriacao, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> CampanhaDetalhe:
    """Cria a campanha em rascunho e vincula quem criou como responsável."""
    corpo = dados.model_dump()
    campanha = servico.criar_campanha(
        db,
        autor=autor,
        nome=corpo.pop("nome"),
        data_inicio=corpo.pop("data_inicio"),
        data_fim=corpo.pop("data_fim"),
        **corpo,
    )
    auditoria.registrar(
        db,
        acao="CAMPANHA_CRIADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"nome": campanha.nome},
        ip=ip,
    )
    db.commit()
    db.refresh(campanha)
    return _detalhe(db, campanha)


@router.get("/{campanha_id}", response_model=CampanhaDetalhe)
def obter(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> CampanhaDetalhe:
    return _detalhe(db, servico.obter_para_gestao(db, campanha_id, autor))


@router.patch("/{campanha_id}", response_model=CampanhaDetalhe)
def atualizar(
    campanha_id: int,
    dados: CampanhaAtualizacao,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> CampanhaDetalhe:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha)

    alteracoes = dados.model_dump(exclude_unset=True)
    inicio = alteracoes.get("data_inicio", campanha.data_inicio)
    fim = alteracoes.get("data_fim", campanha.data_fim)
    if fim < inicio:
        raise Conflito("A data de encerramento não pode ser anterior à de início.")
    prazo_ideias = alteracoes.get("sugestoes_ate", campanha.sugestoes_ate)
    if prazo_ideias is not None and not inicio <= prazo_ideias <= fim:
        raise Conflito("O prazo das ideias precisa estar dentro do período da campanha.")

    antes = {campo: getattr(campanha, campo) for campo in alteracoes}
    for campo, valor in alteracoes.items():
        setattr(campanha, campo, valor)

    auditoria.registrar(
        db,
        acao="CAMPANHA_ATUALIZADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_anteriores={k: str(v) for k, v in antes.items()},
        dados_novos={k: str(v) for k, v in alteracoes.items()},
        ip=ip,
    )
    db.commit()
    db.refresh(campanha)
    return _detalhe(db, campanha)


# --------------------------------------------------------------------------
# Publicação
# --------------------------------------------------------------------------
@router.get("/{campanha_id}/prontidao", response_model=ProntidaoCampanha)
def prontidao(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> ProntidaoCampanha:
    """O que ainda falta para a campanha poder ser publicada (seção 18.2)."""
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    pendencias = servico.pendencias_para_publicar(db, campanha)
    return ProntidaoCampanha(
        pronta=not pendencias,
        pendencias=[PendenciaSaida(campo=p.campo, mensagem=p.mensagem) for p in pendencias],
    )


@router.post("/{campanha_id}/publicar", response_model=Mensagem)
def publicar(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    inscritos = servico.publicar(db, campanha)

    auditoria.registrar(
        db,
        acao="CAMPANHA_PUBLICADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"{len(inscritos)} participante(s) inscrito(s).",
        ip=ip,
    )
    db.commit()
    return Mensagem(
        mensagem=f"Campanha publicada. {len(inscritos)} participante(s) inscrito(s)."
    )


@router.post("/{campanha_id}/encerrar", response_model=Mensagem)
def encerrar(campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente) -> Mensagem:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.encerrar(db, campanha)
    auditoria.registrar(
        db,
        acao="CAMPANHA_ENCERRADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    return Mensagem(
        mensagem="Campanha encerrada. Passaportes e históricos seguem disponíveis para consulta."
    )


@router.post("/{campanha_id}/arquivar", response_model=Mensagem)
def arquivar(campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente) -> Mensagem:
    """Tira a campanha de circulação sem apagar nada."""
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    anterior = campanha.status
    servico.arquivar(db, campanha)
    auditoria.registrar(
        db,
        acao="CAMPANHA_ARQUIVADA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"Campanha \"{campanha.nome}\" arquivada.",
        dados_anteriores={"status": anterior.value},
        dados_novos={"status": campanha.status.value},
        ip=ip,
    )
    db.commit()
    return Mensagem(
        mensagem="Campanha arquivada. Respostas, pontuações e históricos foram preservados."
    )


@router.get("/{campanha_id}/exclusao", response_model=ExclusaoCampanha)
def conferir_exclusao(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao
) -> ExclusaoCampanha:
    """O que impede a exclusão, para a tela avisar antes de pedir confirmação."""
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    registros = {
        nome: total
        for nome, total in servico.registros_de_participacao(db, campanha.id).items()
        if total
    }
    motivo: str | None = None
    if campanha.status is StatusCampanha.PUBLICADA:
        motivo = "A campanha está publicada. Encerre-a ou devolva-a ao rascunho antes de excluir."
    elif registros:
        motivo = (
            "A campanha já tem participação registrada. Arquive-a para preservar "
            "respostas, pontuações e históricos."
        )
    return ExclusaoCampanha(
        pode_excluir=motivo is None, motivo=motivo, participacao=registros
    )


@router.delete("/{campanha_id}", response_model=Mensagem)
def excluir(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
    confirmacao: Annotated[
        str, Query(description="Nome exato da campanha, para evitar exclusão acidental")
    ],
) -> Mensagem:
    """Exclui definitivamente uma campanha sem participação.

    Exige o nome exato da campanha como confirmação. O registro da exclusão
    fica no histórico administrativo, que não depende da campanha existir.
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    if confirmacao.strip() != campanha.nome.strip():
        raise Conflito("Digite o nome exato da campanha para confirmar a exclusão.")

    resumo = {
        "nome": campanha.nome,
        "status": campanha.status.value,
        "data_inicio": str(campanha.data_inicio),
        "data_fim": str(campanha.data_fim),
    }
    caminhos = servico.excluir(db, campanha)
    auditoria.registrar(
        db,
        acao="CAMPANHA_EXCLUIDA",
        entidade="campanhas",
        entidade_id=campanha_id,
        campanha_id=campanha_id,
        usuario_id=autor.id,
        descricao=f"Campanha \"{resumo['nome']}\" excluída definitivamente.",
        dados_anteriores=resumo,
        ip=ip,
    )
    db.commit()

    # Depois do commit: se algo falhasse antes, os arquivos ainda seriam usados.
    for caminho in servico.arquivos_sem_uso(db, caminhos):
        armazenamento.remover(caminho)

    return Mensagem(mensagem=f"Campanha \"{resumo['nome']}\" excluída.")


# --------------------------------------------------------------------------
# Ambiente de teste
# --------------------------------------------------------------------------
@router.post(
    "/{campanha_id}/teste", response_model=CampanhaResumo, status_code=status.HTTP_201_CREATED
)
def criar_teste(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> CampanhaResumo:
    """Cria a cópia de teste da campanha: só a gestão joga, tudo aberto na hora."""
    origem = servico.obter_para_gestao(db, campanha_id, autor)
    teste = campanha_teste.criar(db, autor=autor, origem=origem)
    auditoria.registrar(
        db,
        acao="CAMPANHA_TESTE_CRIADA",
        entidade="campanhas",
        entidade_id=teste.id,
        campanha_id=teste.id,
        usuario_id=autor.id,
        descricao=f"Ambiente de teste criado a partir de \"{origem.nome}\".",
        dados_novos={"campanha_origem_id": origem.id},
        ip=ip,
    )
    db.commit()
    db.refresh(teste)
    return CampanhaResumo.model_validate(teste)


@router.post("/{campanha_id}/teste/recomecar", response_model=Mensagem)
def recomecar_teste(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    """Apaga a participação do teste e abre todas as estações de novo."""
    teste = servico.obter_para_gestao(db, campanha_id, autor)
    apagados = campanha_teste.recomecar(db, teste)
    auditoria.registrar(
        db,
        acao="CAMPANHA_TESTE_RECOMECADA",
        entidade="campanhas",
        entidade_id=teste.id,
        campanha_id=teste.id,
        usuario_id=autor.id,
        descricao="Teste recomeçado: participação apagada e estações abertas de novo.",
        dados_anteriores={nome: total for nome, total in apagados.items() if total},
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem="Teste recomeçado. Pode jogar de novo, do zero.")


@router.delete("/{campanha_id}/teste", response_model=Mensagem)
def excluir_teste(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    """Exclui o ambiente de teste. A campanha real não é tocada."""
    teste = servico.obter_para_gestao(db, campanha_id, autor)
    nome = teste.nome
    caminhos = campanha_teste.excluir(db, teste)
    auditoria.registrar(
        db,
        acao="CAMPANHA_TESTE_EXCLUIDA",
        entidade="campanhas",
        entidade_id=campanha_id,
        campanha_id=campanha_id,
        usuario_id=autor.id,
        descricao=f"Ambiente de teste \"{nome}\" excluído.",
        ip=ip,
    )
    db.commit()

    # As imagens são as mesmas da campanha real: só sai o que ninguém usa.
    for caminho in servico.arquivos_sem_uso(db, caminhos):
        armazenamento.remover(caminho)

    return Mensagem(mensagem="Ambiente de teste excluído.")


@router.post("/{campanha_id}/reabrir", response_model=Mensagem)
def reabrir(campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente) -> Mensagem:
    """Devolve a campanha ao rascunho para ajustes antes do início."""
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.reabrir(db, campanha)
    auditoria.registrar(
        db,
        acao="CAMPANHA_REABERTA",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem="Campanha devolvida para rascunho.")


# --------------------------------------------------------------------------
# Gestores e inscrições
# --------------------------------------------------------------------------
@router.get("/{campanha_id}/gestores", response_model=list[GestorVinculado])
def listar_gestores(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao
) -> list[GestorVinculado]:
    servico.obter_para_gestao(db, campanha_id, autor)
    vinculos = db.scalars(
        select(CampanhaGestor).where(CampanhaGestor.campanha_id == campanha_id)
    ).all()
    return [
        GestorVinculado(
            usuario=UsuarioResumo.model_validate(vinculo.usuario),
            responsavel=vinculo.responsavel,
        )
        for vinculo in vinculos
    ]


@router.post(
    "/{campanha_id}/gestores", response_model=Mensagem, status_code=status.HTTP_201_CREATED
)
def vincular_gestor(
    campanha_id: int,
    dados: VincularGestorEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> Mensagem:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    usuario = obter_ou_404(db, dados.usuario_id)
    servico.vincular_gestor(db, campanha, usuario, responsavel=dados.responsavel)

    auditoria.registrar(
        db,
        acao="GESTOR_VINCULADO",
        entidade="campanha_gestores",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"gestor": usuario.matricula},
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem=f"{usuario.nome_completo} agora é gestor desta campanha.")


@router.delete("/{campanha_id}/gestores/{usuario_id}", response_model=Mensagem)
def desvincular_gestor(
    campanha_id: int, usuario_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.desvincular_gestor(db, campanha, usuario_id)
    auditoria.registrar(
        db,
        acao="GESTOR_DESVINCULADO",
        entidade="campanha_gestores",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem="Gestor removido da campanha.")


@router.post("/{campanha_id}/inscricoes/sincronizar", response_model=Mensagem)
def sincronizar_inscricoes(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, ip: IpCliente
) -> Mensagem:
    """Inscreve os colaboradores ativos que ainda não participam.

    Útil depois de importar gente nova com a campanha já publicada.
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    if campanha.status is not StatusCampanha.PUBLICADA:
        raise Conflito("Publique a campanha antes de inscrever participantes.")

    novos = servico.inscrever_ativos(db, campanha)
    auditoria.registrar(
        db,
        acao="INSCRICOES_SINCRONIZADAS",
        entidade="inscricoes",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"{len(novos)} novo(s) participante(s).",
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem=f"{len(novos)} participante(s) inscrito(s).")


# --------------------------------------------------------------------------
# Estações
# --------------------------------------------------------------------------
@router.get("/{campanha_id}/estacoes", response_model=list[EstacaoSaida])
def listar_estacoes(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> list[EstacaoSaida]:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    return [
        _estacao_saida(db, campanha, estacao)
        for estacao in servico.listar_estacoes(db, campanha.id)
    ]


@router.post(
    "/{campanha_id}/estacoes", response_model=EstacaoSaida, status_code=status.HTTP_201_CREATED
)
def criar_estacao(
    campanha_id: int,
    dados: EstacaoEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "criar estações")

    corpo = dados.model_dump()
    ordem = corpo.pop("ordem") or servico.proxima_ordem(db, campanha.id)

    estacao = Estacao(campanha_id=campanha.id, ordem=ordem, **corpo)
    db.add(estacao)
    db.flush()

    auditoria.registrar(
        db,
        acao="ESTACAO_CRIADA",
        entidade="estacoes",
        entidade_id=estacao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"nome": estacao.nome, "ordem": ordem},
        ip=ip,
    )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)


@router.post(
    "/{campanha_id}/estacoes/padrao",
    response_model=list[EstacaoSaida],
    status_code=status.HTTP_201_CREATED,
)
def criar_estacoes_padrao(
    campanha_id: int,
    dados: EstacoesPadraoEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> list[EstacaoSaida]:
    """Cria as seis estações da jornada, uma liberada por dia (seção 8.2).

    Atalho para a campanha recém-criada pela tela, que nasce sem estações.
    Nomes, mensagens e datas podem ser editados em seguida.
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "criar estações")

    criadas = servico.criar_estacoes_padrao(db, campanha, dados.horario)
    auditoria.registrar(
        db,
        acao="ESTACOES_PADRAO_CRIADAS",
        entidade="campanhas",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"estacoes": len(criadas), "horario": dados.horario.isoformat()},
        ip=ip,
    )
    db.commit()
    return [_estacao_saida(db, campanha, estacao) for estacao in criadas]


@router.patch("/{campanha_id}/estacoes/{estacao_id}", response_model=EstacaoSaida)
def atualizar_estacao(
    campanha_id: int,
    estacao_id: int,
    dados: EstacaoAtualizacao,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "alterar estações")
    estacao = servico.obter_estacao(db, campanha, estacao_id)

    alteracoes = dados.model_dump(exclude_unset=True)
    antes = {campo: getattr(estacao, campo) for campo in alteracoes}
    for campo, valor in alteracoes.items():
        setattr(estacao, campo, valor)

    auditoria.registrar(
        db,
        acao="ESTACAO_ATUALIZADA",
        entidade="estacoes",
        entidade_id=estacao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_anteriores={k: str(v) for k, v in antes.items()},
        dados_novos={k: str(v) for k, v in alteracoes.items()},
        ip=ip,
    )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)


@router.put("/{campanha_id}/estacoes/{estacao_id}/tempo", response_model=EstacaoSaida)
def definir_tempo(
    campanha_id: int,
    estacao_id: int,
    dados: TempoDaEstacaoEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    """Tempo da partida da estação (o gestor decide), critério de desempate.

    Gestão: Superadmin e Gestor. Só muda enquanto a estação não tem partida,
    para o tempo valer igual para todos (services.cronometro).
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "alterar o tempo da estação")
    estacao = servico.obter_estacao(db, campanha, estacao_id)

    antes = estacao.tempo_limite_segundos
    cronometro.definir_limite(db, estacao, dados.segundos)
    if antes != estacao.tempo_limite_segundos:
        auditoria.registrar(
            db,
            acao="TEMPO_DA_ESTACAO",
            entidade="estacoes",
            entidade_id=estacao.id,
            campanha_id=campanha.id,
            usuario_id=autor.id,
            descricao=f"Estação {estacao.ordem} ({estacao.nome}).",
            dados_anteriores={"tempo_limite_segundos": antes},
            dados_novos={"tempo_limite_segundos": estacao.tempo_limite_segundos},
            ip=ip,
        )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)


# --------------------------------------------------------------------------
# Calendário de desafios
# --------------------------------------------------------------------------
@router.put("/{campanha_id}/estacoes/{estacao_id}/desafio", response_model=EstacaoSaida)
def definir_desafio(
    campanha_id: int,
    estacao_id: int,
    dados: DesafioEntrada,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    """Programa a liberação da estação.

    Alterações de calendário em campanha publicada afetam participantes, por
    isso ficam registradas na auditoria (seção 19.1).
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "alterar o calendário")
    estacao = servico.obter_estacao(db, campanha, estacao_id)

    anterior = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    antes = (
        {
            "liberar_em": str(anterior.liberar_em),
            "encerrar_em": str(anterior.encerrar_em),
            "pontuacao_maxima": str(anterior.pontuacao_maxima),
        }
        if anterior is not None
        else None
    )

    corpo = dados.model_dump()
    desafio = servico.definir_desafio(
        db,
        estacao,
        dia=corpo.pop("dia"),
        liberar_em=corpo.pop("liberar_em"),
        encerrar_em=corpo.pop("encerrar_em"),
        **corpo,
    )

    auditoria.registrar(
        db,
        acao="CALENDARIO_DEFINIDO",
        entidade="desafios_diarios",
        entidade_id=desafio.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"Estação {estacao.ordem} ({estacao.nome}).",
        dados_anteriores=antes,
        dados_novos={
            "liberar_em": str(desafio.liberar_em),
            "encerrar_em": str(desafio.encerrar_em),
            "pontuacao_maxima": str(desafio.pontuacao_maxima),
        },
        ip=ip,
    )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)


@router.post("/{campanha_id}/estacoes/{estacao_id}/liberar", response_model=EstacaoSaida)
def liberar_agora(
    campanha_id: int,
    estacao_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    """Abre agora um desafio bloqueado: antecipa ou reabre (seção 8.1)."""
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "liberar desafios")
    estacao = servico.obter_estacao(db, campanha, estacao_id)

    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    if desafio is None:
        raise Conflito("Esta estação ainda não tem calendário definido.")

    reabertura = desafio.bloqueado_manualmente_em is not None
    servico.liberar_manualmente(db, desafio)
    auditoria.registrar(
        db,
        acao="DESAFIO_LIBERADO_MANUALMENTE",
        entidade="desafios_diarios",
        entidade_id=desafio.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=(
            f"Estação {estacao.ordem} ({estacao.nome}) reaberta depois de bloqueada."
            if reabertura
            else f"Estação {estacao.ordem} ({estacao.nome}) liberada antes do horário."
        ),
        ip=ip,
    )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)


@router.post("/{campanha_id}/estacoes/{estacao_id}/bloquear", response_model=EstacaoSaida)
def bloquear(
    campanha_id: int,
    estacao_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> EstacaoSaida:
    """Fecha um desafio liberado.

    Se ele foi liberado antes da hora, volta a abrir sozinho no dia
    programado. Se já estava aberto pela própria data, fica fechado até
    "Liberar agora". Respostas e pontos já registrados não mudam.
    """
    campanha = servico.obter_para_gestao(db, campanha_id, autor)
    servico.garantir_editavel(campanha, "bloquear desafios")
    estacao = servico.obter_estacao(db, campanha, estacao_id)

    desafio = db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao.id))
    if desafio is None:
        raise Conflito("Esta estação ainda não tem calendário definido.")

    resultado = servico.bloquear_manualmente(db, desafio)
    auditoria.registrar(
        db,
        acao="DESAFIO_BLOQUEADO_MANUALMENTE",
        entidade="desafios_diarios",
        entidade_id=desafio.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=(
            f"Estação {estacao.ordem} ({estacao.nome}) bloqueada: volta a abrir na data "
            "programada."
            if resultado == "PROGRAMADO"
            else f"Estação {estacao.ordem} ({estacao.nome}) bloqueada até nova liberação."
        ),
        dados_novos={"resultado": resultado},
        ip=ip,
    )
    db.commit()
    db.refresh(estacao)
    return _estacao_saida(db, campanha, estacao)
