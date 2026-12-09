"""Banco de Questões e Desafios (seção 10)."""

from __future__ import annotations

import secrets
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy import func, or_, select

from app.api.deps import IpCliente, SessaoDB, UsuarioGestao
from app.core import armazenamento
from app.core.erros import Conflito
from app.core.tempo import agora_utc
from app.models.campanha import Campanha
from app.models.enums import PerfilUsuario, StatusConteudo, TipoQuestao
from app.models.questao import Alternativa, Questao, RegiaoInterativa
from app.models.resposta import Resposta
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem
from app.schemas.jornada import (
    EnvioResposta,
    ResultadoTeste,
    TesteDeJogoEntrada,
    TesteDeJogoSaida,
)
from app.schemas.questao import (
    ProblemaQuestao,
    QuestaoAtualizacao,
    QuestaoEntrada,
    QuestaoGestor,
    QuestaoParticipante,
    QuestaoResumo,
    ReordenarEntrada,
    VersaoQuestao,
)
from app.services import auditoria, campanhas
from app.services import questoes as servico
from app.services.correcao import corrigir
from app.services.imagens import salvar_imagem_questao
from app.services.jogos import motor_de
from app.services.respostas import validar_conteudo

router = APIRouter(prefix="/campanhas/{campanha_id}/questoes", tags=["Banco de Questões"])


def campanha_do_gestor(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> Campanha:
    """Resolve a campanha aplicando o escopo do gestor (seção 3.2)."""
    return campanhas.obter_para_gestao(db, campanha_id, autor)


CampanhaGerida = Annotated[Campanha, Depends(campanha_do_gestor)]


# --------------------------------------------------------------------------
# Montagem das respostas
# --------------------------------------------------------------------------
def _contar_respostas(db: SessaoDB, questao: Questao) -> int:
    """Respostas recebidas; as do gestor no modo colaborador não contam.

    Na campanha real, só as de perfil participante (o gestor no modo
    colaborador fica fora). Na de teste quem joga é a gestão, então contam
    todas. É só o número da tela: a proteção contra excluir pergunta
    respondida usa ``servico.tem_respostas``, que vê todas.
    """
    consulta = select(func.count(Resposta.id)).where(Resposta.questao_id == questao.id)
    campanha = db.get(Campanha, questao.campanha_id)
    if campanha is not None and not campanha.eh_teste:
        consulta = consulta.join(Usuario, Usuario.id == Resposta.usuario_id).where(
            Usuario.perfil == PerfilUsuario.COLABORADOR
        )
    return db.scalar(consulta) or 0


def _resumo(db: SessaoDB, questao: Questao) -> QuestaoResumo:
    saida = QuestaoResumo.model_validate(questao)
    saida.total_respostas = _contar_respostas(db, questao)
    saida.pronta = not servico.validar(questao)
    return saida


def _detalhe(db: SessaoDB, questao: Questao) -> QuestaoGestor:
    saida = QuestaoGestor.model_validate(questao)
    saida.total_respostas = _contar_respostas(db, questao)
    problemas = servico.validar(questao)
    saida.pronta = not problemas
    saida.problemas = [
        ProblemaQuestao(campo=item.campo, mensagem=item.mensagem) for item in problemas
    ]
    return saida


def _substituir_alternativas(db: SessaoDB, questao: Questao, entradas: list) -> None:
    for antiga in list(questao.alternativas):
        db.delete(antiga)
    db.flush()

    for indice, entrada in enumerate(entradas, start=1):
        db.add(
            Alternativa(
                questao_id=questao.id,
                ordem=indice,
                texto=entrada.texto,
                texto_par=entrada.texto_par,
                correta=entrada.correta,
                posicao_correta=entrada.posicao_correta,
                peso=entrada.peso,
                feedback=entrada.feedback,
            )
        )
    db.flush()


def _substituir_regioes(db: SessaoDB, questao: Questao, entradas: list) -> None:
    for antiga in list(questao.regioes):
        db.delete(antiga)
    db.flush()

    for indice, entrada in enumerate(entradas, start=1):
        db.add(
            RegiaoInterativa(
                questao_id=questao.id,
                ordem=indice,
                forma=entrada.forma,
                x=entrada.x,
                y=entrada.y,
                raio=entrada.raio,
                largura=entrada.largura,
                altura=entrada.altura,
                rotulo=entrada.rotulo,
                descricao=entrada.descricao,
                explicacao=entrada.explicacao,
                pontos=entrada.pontos,
            )
        )
    db.flush()


# --------------------------------------------------------------------------
# Listagem e criação
# --------------------------------------------------------------------------
@router.get("", response_model=list[QuestaoResumo])
def listar(
    db: SessaoDB,
    campanha: CampanhaGerida,
    estacao_id: int | None = None,
    status_questao: Annotated[StatusConteudo | None, Query(alias="status")] = None,
    tipo: TipoQuestao | None = None,
    incluir_arquivadas: bool = False,
    busca: Annotated[str | None, Query(max_length=120, description="Título ou enunciado")] = None,
) -> list[QuestaoResumo]:
    consulta = select(Questao).where(Questao.campanha_id == campanha.id)

    if estacao_id is not None:
        consulta = consulta.where(Questao.estacao_id == estacao_id)
    if tipo is not None:
        consulta = consulta.where(Questao.tipo == tipo)
    if status_questao is not None:
        consulta = consulta.where(Questao.status == status_questao)
    elif not incluir_arquivadas:
        consulta = consulta.where(Questao.status != StatusConteudo.ARQUIVADA)
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            or_(Questao.titulo.ilike(termo), Questao.enunciado.ilike(termo))
        )

    itens = db.scalars(consulta.order_by(Questao.estacao_id, Questao.ordem, Questao.id)).all()
    return [_resumo(db, item) for item in itens]


@router.post("", response_model=QuestaoGestor, status_code=status.HTTP_201_CREATED)
def criar(
    dados: QuestaoEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuestaoGestor:
    campanhas.garantir_editavel(campanha, "criar perguntas")
    servico.validar_estacao(db, campanha, dados.estacao_id)

    questao = Questao(
        campanha_id=campanha.id,
        estacao_id=dados.estacao_id,
        tipo=dados.tipo,
        titulo=dados.titulo,
        enunciado=dados.enunciado,
        instrucoes=dados.instrucoes,
        ordem=dados.ordem or servico.proxima_ordem(db, dados.estacao_id),
        obrigatoria=dados.obrigatoria,
        pontuacao_maxima=dados.pontuacao_maxima,
        config=dados.config if dados.config is not None else servico.config_padrao(dados.tipo),
        feedback_correto=dados.feedback_correto,
        feedback_incorreto=dados.feedback_incorreto,
        explicacao=dados.explicacao,
        video_url=dados.video_url,
        revisar_sgq=dados.revisar_sgq,
        nota_revisao=dados.nota_revisao,
        status=StatusConteudo.RASCUNHO,
        criado_por_id=autor.id,
    )
    db.add(questao)
    db.flush()

    if dados.alternativas:
        _substituir_alternativas(db, questao, dados.alternativas)
    if dados.regioes:
        _substituir_regioes(db, questao, dados.regioes)

    auditoria.registrar(
        db,
        acao="QUESTAO_CRIADA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"titulo": questao.titulo, "tipo": questao.tipo.value},
        ip=ip,
    )
    db.commit()
    db.refresh(questao)
    return _detalhe(db, questao)


# --------------------------------------------------------------------------
# Leitura, edição e versionamento
# --------------------------------------------------------------------------
@router.get("/{questao_id}", response_model=QuestaoGestor)
def obter(questao_id: int, db: SessaoDB, campanha: CampanhaGerida) -> QuestaoGestor:
    return _detalhe(db, servico.obter(db, campanha, questao_id))


@router.get("/{questao_id}/previa", response_model=QuestaoParticipante)
def previa(
    questao_id: int, db: SessaoDB, campanha: CampanhaGerida, autor: UsuarioGestao
) -> QuestaoParticipante:
    """Pré-visualização exatamente como o colaborador verá.

    Devolve a mesma estrutura entregue ao participante, sem gabarito: é o que
    permite ao gestor conferir o enunciado sem enxergar a resposta por engano.
    """
    questao = servico.obter(db, campanha, questao_id)
    return servico.para_participante(questao, autor.id)


@router.get("/{questao_id}/versoes", response_model=list[VersaoQuestao])
def versoes(questao_id: int, db: SessaoDB, campanha: CampanhaGerida) -> list[VersaoQuestao]:
    """Histórico de versões da pergunta (seção 19.1)."""
    questao = servico.obter(db, campanha, questao_id)
    origem = questao.questao_origem_id or questao.id

    itens = db.scalars(
        select(Questao)
        .where((Questao.id == origem) | (Questao.questao_origem_id == origem))
        .order_by(Questao.versao)
    ).all()

    saida: list[VersaoQuestao] = []
    for item in itens:
        versao = VersaoQuestao.model_validate(item)
        versao.total_respostas = _contar_respostas(db, item)
        saida.append(versao)
    return saida


@router.patch("/{questao_id}", response_model=QuestaoGestor)
def atualizar(
    questao_id: int,
    dados: QuestaoAtualizacao,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuestaoGestor:
    """Edita a pergunta, criando nova versão quando necessário.

    Se a pergunta já tem respostas e a alteração é estrutural, a versão atual é
    arquivada e uma nova nasce com as mudanças. Quem já respondeu continua
    vinculado à versão que respondeu (seção 19.1).
    """
    campanhas.garantir_editavel(campanha, "alterar perguntas")
    questao = servico.obter(db, campanha, questao_id)

    alteracoes = dados.model_dump(exclude_unset=True)
    novas_alternativas = alteracoes.pop("alternativas", None)
    novas_regioes = alteracoes.pop("regioes", None)

    if "estacao_id" in alteracoes:
        servico.validar_estacao(db, campanha, alteracoes["estacao_id"])

    estrutural = servico.alteracao_e_estrutural(
        questao,
        alteracoes,
        mexeu_em_alternativas=novas_alternativas is not None,
        mexeu_em_regioes=novas_regioes is not None,
    )
    versionou = False

    if estrutural and servico.tem_respostas(db, questao.id):
        questao = servico.clonar_para_nova_versao(db, questao)
        versionou = True

    for campo, valor in alteracoes.items():
        setattr(questao, campo, valor)

    if novas_alternativas is not None:
        _substituir_alternativas(db, questao, dados.alternativas or [])
    if novas_regioes is not None:
        _substituir_regioes(db, questao, dados.regioes or [])

    auditoria.registrar(
        db,
        acao="QUESTAO_VERSIONADA" if versionou else "QUESTAO_ATUALIZADA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=(
            f"Nova versão {questao.versao} criada: a anterior já tinha respostas."
            if versionou
            else None
        ),
        dados_novos={k: str(v) for k, v in alteracoes.items()},
        ip=ip,
    )
    db.commit()
    db.refresh(questao)
    return _detalhe(db, questao)


# --------------------------------------------------------------------------
# Ciclo de vida
# --------------------------------------------------------------------------
@router.post("/{questao_id}/publicar", response_model=QuestaoGestor)
def publicar(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuestaoGestor:
    campanhas.garantir_editavel(campanha, "publicar perguntas")
    questao = servico.obter(db, campanha, questao_id)
    servico.publicar(db, questao)

    auditoria.registrar(
        db,
        acao="QUESTAO_PUBLICADA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    db.refresh(questao)
    return _detalhe(db, questao)


@router.post("/{questao_id}/arquivar", response_model=QuestaoGestor)
def arquivar(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuestaoGestor:
    """Tira a pergunta de circulação sem apagar o histórico."""
    campanhas.garantir_editavel(campanha, "arquivar perguntas")
    questao = servico.obter(db, campanha, questao_id)
    servico.arquivar(db, questao)

    auditoria.registrar(
        db,
        acao="QUESTAO_ARQUIVADA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    db.refresh(questao)
    return _detalhe(db, questao)


@router.post(
    "/{questao_id}/duplicar", response_model=QuestaoGestor, status_code=status.HTTP_201_CREATED
)
def duplicar(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> QuestaoGestor:
    campanhas.garantir_editavel(campanha, "duplicar perguntas")
    questao = servico.obter(db, campanha, questao_id)
    copia = servico.duplicar(db, questao)

    auditoria.registrar(
        db,
        acao="QUESTAO_DUPLICADA",
        entidade="questoes",
        entidade_id=copia.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=f"Cópia da pergunta {questao.id}.",
        ip=ip,
    )
    db.commit()
    db.refresh(copia)
    return _detalhe(db, copia)


@router.post("/reordenar", response_model=list[QuestaoResumo])
def reordenar(
    dados: ReordenarEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> list[QuestaoResumo]:
    """Define a ordem de apresentação das perguntas."""
    campanhas.garantir_editavel(campanha, "reordenar perguntas")

    itens = [servico.obter(db, campanha, questao_id) for questao_id in dados.questoes_ids]
    for posicao, questao in enumerate(itens, start=1):
        questao.ordem = posicao

    auditoria.registrar(
        db,
        acao="QUESTOES_REORDENADAS",
        entidade="questoes",
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_novos={"ordem": dados.questoes_ids},
        ip=ip,
    )
    db.commit()
    return [_resumo(db, questao) for questao in itens]


# --------------------------------------------------------------------------
# Imagem do desafio
# --------------------------------------------------------------------------
@router.put("/{questao_id}/imagem", response_model=QuestaoGestor)
def enviar_imagem(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
    arquivo: UploadFile = File(..., description="Imagem JPG, PNG ou WebP"),
) -> QuestaoGestor:
    """Envia ou troca a imagem do desafio de identificação de erros.

    Se a pergunta já foi respondida, a troca cria uma versão nova em rascunho,
    sem pontos marcados; a resposta devolve essa versão. A respondida fica
    intacta e no ar até a nova ser publicada (ver
    ``servico.nova_versao_para_trocar_imagem``).
    """
    campanhas.garantir_editavel(campanha, "alterar perguntas")
    questao = servico.obter(db, campanha, questao_id)
    conteudo = arquivo.file.read()

    nova_versao = servico.tem_respostas(db, questao.id)
    alvo = servico.nova_versao_para_trocar_imagem(db, questao) if nova_versao else questao

    # Se o arquivo for inválido, a exceção desfaz também a versão recém-criada:
    # nada foi confirmado ainda.
    novo_caminho = salvar_imagem_questao(alvo.id, conteudo, arquivo.filename)
    caminho_anterior = alvo.imagem_path
    alvo.imagem_path = novo_caminho

    auditoria.registrar(
        db,
        acao="QUESTAO_NOVA_VERSAO_IMAGEM" if nova_versao else "QUESTAO_IMAGEM_ATUALIZADA",
        entidade="questoes",
        entidade_id=alvo.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_anteriores={"questao_id": questao.id, "versao": questao.versao},
        dados_novos={"questao_id": alvo.id, "versao": alvo.versao},
        ip=ip,
    )
    db.commit()
    db.refresh(alvo)

    if (
        caminho_anterior
        and caminho_anterior != novo_caminho
        and not servico.imagem_em_uso(db, caminho_anterior, exceto_questao_id=alvo.id)
    ):
        armazenamento.remover(caminho_anterior)

    return _detalhe(db, alvo)


@router.post("/{questao_id}/testar", response_model=ResultadoTeste)
def testar(
    questao_id: int,
    dados: EnvioResposta,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
) -> ResultadoTeste:
    """Corrige uma resposta de teste, exatamente como seria corrigida de verdade.

    Nada é gravado: nem resposta, nem ponto, nem rascunho, nem revisão — o
    ranking não muda. Vale também para rascunho, que é justamente quando o
    gestor quer testar. A ordem embaralhada das etapas e colunas é a mesma que
    a pré-visualização mostrou a este gestor.
    """
    questao = servico.obter(db, campanha, questao_id)
    validar_conteudo(questao, dados.conteudo)

    resultado = corrigir(
        questao,
        dados.conteudo,
        mapa_pares=(
            servico.gabarito_associacao(questao, autor.id)
            if questao.tipo is TipoQuestao.ASSOCIACAO
            else None
        ),
    )
    if resultado.avaliacao_pendente:
        feedback = "No desafio real, esta resposta iria para a avaliação do gestor."
    elif resultado.correta:
        feedback = questao.feedback_correto
    else:
        feedback = questao.feedback_incorreto

    return ResultadoTeste(
        questao_id=questao.id,
        correta=resultado.correta,
        avaliacao_pendente=resultado.avaliacao_pendente,
        enviado_em=agora_utc(),
        dias_atraso=0,
        fator_reducao=Decimal("1.000000"),
        pontuacao_maxima=questao.pontuacao_maxima,
        pontuacao_bruta=resultado.pontuacao_bruta,
        pontuacao_final=resultado.pontuacao_bruta,
        feedback=feedback,
        explicacao=questao.explicacao,
        detalhe=resultado.detalhe or {},
    )


@router.post("/{questao_id}/testar-jogo", response_model=TesteDeJogoSaida)
def testar_jogo(
    questao_id: int,
    dados: TesteDeJogoEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
) -> TesteDeJogoSaida:
    """Joga uma estação-jogo como colaborador, sem gravar nada.

    O estado da partida de teste vai e volta pela tela (a gestão conhece o
    gabarito, então não há o que esconder) e nada entra no banco: nem
    partida, nem resposta, nem ponto.
    """
    questao = servico.obter(db, campanha, questao_id)
    if not questao.tipo.e_jogo:
        raise Conflito("Esta pergunta não é uma estação-jogo; use o teste comum.")
    motor = motor_de(questao.tipo)
    conteudo = questao.conteudo_jogo or {}
    agora = agora_utc()

    if dados.estado is None:
        # Semente nova a cada teste: recomeçar sorteia de novo (casos da
        # Melhoria em Cadeia, ordem das opções), como partidas diferentes.
        semente = f"teste:{autor.id}:{questao.id}:{secrets.token_hex(8)}"
        estado = motor.iniciar(conteudo, semente, agora)
        retorno = None
    else:
        estado = dados.estado
        if dados.acao is None:
            raise Conflito("Informe a jogada.")
        try:
            retorno = motor.jogar(conteudo, estado, dados.acao, agora)
        except (KeyError, TypeError, ValueError):
            raise Conflito("Estado de teste inválido. Recomece o teste.") from None

    terminou = motor.terminou(estado)
    return TesteDeJogoSaida(
        estado=estado,
        jogo=motor.visivel(conteudo, estado, agora),
        retorno=retorno,
        terminou=terminou,
        pontos=motor.pontos(conteudo, estado, agora, abandonada=False) if terminou else None,
    )


@router.delete("/{questao_id}", response_model=Mensagem)
def excluir(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> Mensagem:
    """Exclui uma pergunta que nunca foi usada (seção 10.1).

    Usada é a que tem resposta ou faz parte de um histórico de versões: essas
    só podem ser arquivadas, porque apagá-las levaria junto o que os
    participantes responderam. O banco reforça a regra — respostas impedem a
    exclusão da pergunta.
    """
    campanhas.garantir_editavel(campanha, "excluir perguntas")
    questao = servico.obter(db, campanha, questao_id)

    respostas = db.scalar(
        select(func.count(Resposta.id)).where(Resposta.questao_id == questao.id)
    )
    tem_versoes = db.scalar(
        select(func.count(Questao.id)).where(Questao.questao_origem_id == questao.id)
    )
    if respostas or tem_versoes or questao.versao > 1:
        raise Conflito(
            "Esta pergunta já foi respondida ou tem histórico de versões. "
            "Arquive-a em vez de excluir."
        )

    imagem = questao.imagem_path
    auditoria.registrar(
        db,
        acao="QUESTAO_EXCLUIDA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        dados_anteriores={"titulo": questao.titulo, "tipo": questao.tipo.value},
        ip=ip,
    )
    questao_id_excluida = questao.id
    db.delete(questao)
    db.commit()
    if imagem and not servico.imagem_em_uso(db, imagem, exceto_questao_id=questao_id_excluida):
        armazenamento.remover(imagem)
    return Mensagem(mensagem="Pergunta excluída.")


@router.delete("/{questao_id}/imagem", response_model=Mensagem)
def remover_imagem(
    questao_id: int,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> Mensagem:
    campanhas.garantir_editavel(campanha, "alterar perguntas")
    questao = servico.obter(db, campanha, questao_id)

    if not questao.imagem_path:
        return Mensagem(mensagem="Esta pergunta não possui imagem.")

    caminho_anterior = questao.imagem_path
    questao.imagem_path = None

    auditoria.registrar(
        db,
        acao="QUESTAO_IMAGEM_REMOVIDA",
        entidade="questoes",
        entidade_id=questao.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        ip=ip,
    )
    db.commit()
    if not servico.imagem_em_uso(db, caminho_anterior, exceto_questao_id=questao.id):
        armazenamento.remover(caminho_anterior)
    return Mensagem(mensagem="Imagem removida.")
