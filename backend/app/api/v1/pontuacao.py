"""Avaliação manual de respostas e gestão de pontuação (seções 11 e 15)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import IpCliente, SessaoDB, UsuarioGestao
from app.core.erros import Conflito, NaoEncontrado
from app.models.campanha import Campanha, Estacao, Inscricao
from app.models.questao import Questao
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem
from app.schemas.pontuacao import (
    AjusteEntrada,
    AvaliacaoEntrada,
    LancamentoSaida,
    PontuacaoParticipante,
    RespostaPendente,
    ResultadoAvaliacao,
)
from app.schemas.usuario import UsuarioResumo
from app.services import auditoria, campanhas
from app.services import avaliacao as servico
from app.services.permissoes import participa_da
from app.services.pontuacao import percentual_recebido
from app.services.usuarios import obter_ou_404

router = APIRouter(prefix="/campanhas/{campanha_id}/pontuacao", tags=["Pontuação"])


def campanha_do_gestor(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> Campanha:
    return campanhas.obter_para_gestao(db, campanha_id, autor)


CampanhaGerida = Annotated[Campanha, Depends(campanha_do_gestor)]


# --------------------------------------------------------------------------
# Avaliação manual
# --------------------------------------------------------------------------
@router.get("/pendentes", response_model=list[RespostaPendente])
def listar_pendentes(db: SessaoDB, campanha: CampanhaGerida) -> list[RespostaPendente]:
    """Respostas descritivas aguardando nota.

    A tela mostra os dias de atraso já registrados no envio, para o gestor
    saber de antemão quanto da nota o participante vai receber.
    """
    saida: list[RespostaPendente] = []
    # Só participantes: respostas antigas de quem virou gestor e as do gestor
    # no modo colaborador ficam fora da fila.
    participantes = set(db.scalars(campanhas.ids_participantes(campanha.id)))

    for resposta in servico.respostas_pendentes(db, campanha.id):
        if resposta.usuario_id not in participantes:
            continue
        questao = db.get(Questao, resposta.questao_id)
        participante = db.get(Usuario, resposta.usuario_id)
        estacao = db.get(Estacao, resposta.estacao_id) if resposta.estacao_id else None
        if questao is None or participante is None:
            continue

        saida.append(
            RespostaPendente(
                resposta_id=resposta.id,
                participante=UsuarioResumo.model_validate(participante),
                estacao=estacao.nome if estacao else None,
                questao=questao.titulo,
                enunciado=questao.enunciado,
                texto=str((resposta.conteudo or {}).get("texto") or ""),
                enviado_em=resposta.enviado_em,
                dias_atraso=resposta.dias_atraso,
                fator_reducao=resposta.fator_reducao,
                pontuacao_maxima=resposta.pontuacao_maxima,
                percentual_disponivel=percentual_recebido(
                    resposta.dias_atraso, resposta.politica_atraso
                ),
            )
        )

    return saida


@router.post("/respostas/{resposta_id}/avaliar", response_model=ResultadoAvaliacao)
def avaliar(
    resposta_id: int,
    dados: AvaliacaoEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> ResultadoAvaliacao:
    """Atribui nota a uma resposta descritiva.

    Reavaliar é permitido: a diferença entra como lançamento de ajuste, sem
    apagar nada e sem contar pontos duas vezes (seção 13.5).
    """
    campanhas.garantir_editavel(campanha, "avaliar respostas")
    resposta = servico.obter_resposta(db, campanha, resposta_id)

    reavaliacao = not resposta.avaliacao_pendente
    if reavaliacao and not (dados.motivo_revisao or "").strip():
        raise Conflito("Informe o motivo da revisão desta avaliação.")

    nota_anterior = resposta.pontuacao_bruta
    efeito = servico.avaliar_resposta(
        db,
        campanha=campanha,
        resposta=resposta,
        autor=autor,
        nota=dados.nota,
        feedback=dados.feedback,
    )

    auditoria.registrar(
        db,
        acao="RESPOSTA_REAVALIADA" if reavaliacao else "RESPOSTA_AVALIADA",
        entidade="respostas",
        entidade_id=resposta.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=dados.motivo_revisao,
        dados_anteriores={"nota": str(nota_anterior), "pontos": str(efeito.pontos_antes)},
        dados_novos={
            "nota": str(resposta.pontuacao_bruta),
            "pontos": str(efeito.pontos_depois),
            "feedback": dados.feedback,
        },
        ip=ip,
    )
    db.commit()

    if reavaliacao and efeito.houve_mudanca:
        mensagem = (
            f"Avaliação revisada. Lançado ajuste de {efeito.delta} ponto(s) "
            "para o saldo ficar correto."
        )
    elif reavaliacao:
        mensagem = "Avaliação revisada. A pontuação final não mudou."
    else:
        mensagem = f"Resposta avaliada: {resposta.pontuacao_final} ponto(s)."

    return ResultadoAvaliacao(
        resposta_id=resposta.id,
        nota=resposta.pontuacao_bruta,
        dias_atraso=resposta.dias_atraso,
        fator_reducao=resposta.fator_reducao,
        pontuacao_final=resposta.pontuacao_final,
        pontos_antes=efeito.pontos_antes,
        delta=efeito.delta,
        mensagem=mensagem,
    )


# --------------------------------------------------------------------------
# Gestão de pontuação
# --------------------------------------------------------------------------
@router.get("", response_model=list[PontuacaoParticipante])
def listar_pontuacao(
    db: SessaoDB,
    campanha: CampanhaGerida,
    busca: Annotated[str | None, Query(description="Nome ou matrícula")] = None,
) -> list[PontuacaoParticipante]:
    """Pontos por participante, para conferência do gestor."""
    consulta = campanhas.consulta_participantes(campanha.id)
    if busca:
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            Usuario.nome_completo.ilike(termo) | Usuario.matricula.ilike(termo)
        )

    participantes = db.scalars(consulta.order_by(Usuario.nome_completo)).all()
    saida: list[PontuacaoParticipante] = []

    for participante in participantes:
        pendentes, _ = servico.pendencias_do_participante(db, campanha.id, participante.id)
        enviadas = (
            db.scalar(
                select(func.count(Resposta.id)).where(
                    Resposta.campanha_id == campanha.id,
                    Resposta.usuario_id == participante.id,
                )
            )
            or 0
        )
        concluidas = (
            db.scalar(
                select(func.count(ProgressoEstacao.id)).where(
                    ProgressoEstacao.campanha_id == campanha.id,
                    ProgressoEstacao.usuario_id == participante.id,
                    ProgressoEstacao.concluido_em.isnot(None),
                )
            )
            or 0
        )

        saida.append(
            PontuacaoParticipante(
                usuario=UsuarioResumo.model_validate(participante),
                pontos_confirmados=servico.total_confirmado(
                    db, campanha.id, participante.id, com_ocultos=True
                ),
                pontos_perdidos_atraso=servico.pontos_perdidos_por_atraso(
                    db, campanha.id, participante.id
                ),
                itens_pendentes=pendentes,
                respostas_enviadas=enviadas,
                estacoes_concluidas=concluidas,
            )
        )

    return saida


@router.get("/extrato/{usuario_id}", response_model=list[LancamentoSaida])
def extrato_do_participante(
    usuario_id: int, db: SessaoDB, campanha: CampanhaGerida
) -> list[LancamentoSaida]:
    """Todos os lançamentos de um participante, para auditoria."""
    if usuario_id not in set(db.scalars(campanhas.ids_participantes(campanha.id))):
        raise NaoEncontrado("Participante não encontrado nesta campanha.")
    return [
        LancamentoSaida.model_validate(item)
        for item in servico.extrato(db, campanha.id, usuario_id, com_ocultos=True)
    ]


@router.post("/ajuste", response_model=Mensagem)
def ajustar(
    dados: AjusteEntrada,
    db: SessaoDB,
    campanha: CampanhaGerida,
    autor: UsuarioGestao,
    ip: IpCliente,
) -> Mensagem:
    """Ajuste administrativo de pontos, sempre com motivo e auditoria.

    Não altera lançamentos existentes: entra como linha nova no ledger.
    """
    campanhas.garantir_editavel(campanha, "ajustar a pontuação")
    participante = obter_ou_404(db, dados.usuario_id)

    inscrito = db.scalar(
        select(Inscricao).where(
            Inscricao.campanha_id == campanha.id,
            Inscricao.usuario_id == participante.id,
            Inscricao.ativa.is_(True),
        )
    )
    # ``participa`` e não ``participa_da``: o gestor no modo colaborador joga,
    # mas não tem pontuação a ajustar pela gestão.
    conta = participante.participa or (campanha.eh_teste and participa_da(participante, campanha))
    if inscrito is None or not conta:
        raise Conflito("Este colaborador não participa desta campanha.")

    lancamento = servico.lancar_ajuste(
        db,
        campanha=campanha,
        usuario=participante,
        autor=autor,
        pontos=Decimal(dados.pontos),
        motivo=dados.motivo,
    )

    auditoria.registrar(
        db,
        acao="PONTOS_AJUSTADOS",
        entidade="lancamentos_pontos",
        entidade_id=lancamento.id,
        campanha_id=campanha.id,
        usuario_id=autor.id,
        descricao=dados.motivo,
        dados_novos={
            "participante": participante.matricula,
            "pontos": str(lancamento.pontos),
        },
        ip=ip,
    )
    db.commit()

    total = servico.total_confirmado(db, campanha.id, participante.id, com_ocultos=True)
    return Mensagem(
        mensagem=(
            f"Ajuste de {lancamento.pontos} ponto(s) lançado para "
            f"{participante.nome_completo}. Novo saldo: {total}."
        )
    )
