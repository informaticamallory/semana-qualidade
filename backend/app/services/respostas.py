"""Envio de respostas, progresso e conclusão da jornada.

Regras que este módulo garante (seções 8, 11, 15 e 26):

* Desafio bloqueado não aceita resposta.
* A **primeira** resposta válida é a que vale, e não é sobrescrita.
* O atraso é calculado pelo servidor e a pontuação regressiva é aplicada uma
  única vez, na gravação.
* Resposta e lançamento de pontos entram na mesma transação.
* Resposta errada não impede a conclusão da estação.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado, SemPermissao
from app.core.tempo import agora_utc
from app.models.campanha import Campanha, DesafioDiario, Estacao, Passaporte
from app.models.enums import AtitudeEstacao, OrigemPonto, StatusConteudo, TipoQuestao
from app.models.partida import Partida
from app.models.pontuacao import LancamentoPonto
from app.models.questao import Questao
from app.models.resposta import ProgressoEstacao, RascunhoResposta, Resposta, RespostaRevisao
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario
from app.services import calendario, conquistas, cronometro, partidas
from app.services.correcao import ResultadoCorrecao, corrigir
from app.services.pontuacao import aplicar_atraso
from app.services.questoes import gabarito_associacao

MAX_CARACTERES_ABSOLUTO = 20000


@dataclass(slots=True)
class RespostaRegistrada:
    resposta: Resposta
    questao: Questao
    estacao_concluida: bool
    jornada_concluida: bool


# --------------------------------------------------------------------------
# Consultas auxiliares
# --------------------------------------------------------------------------
def questoes_publicadas(db: Session, estacao_id: int) -> list[Questao]:
    return list(
        db.scalars(
            select(Questao)
            .where(
                Questao.estacao_id == estacao_id,
                Questao.status == StatusConteudo.PUBLICADA,
            )
            .order_by(Questao.ordem, Questao.id)
        )
    )


def obter_desafio(db: Session, estacao_id: int) -> DesafioDiario | None:
    return db.scalar(select(DesafioDiario).where(DesafioDiario.estacao_id == estacao_id))


def resposta_existente(
    db: Session, campanha_id: int, usuario_id: int, questao_id: int
) -> Resposta | None:
    return db.scalar(
        select(Resposta).where(
            Resposta.campanha_id == campanha_id,
            Resposta.usuario_id == usuario_id,
            Resposta.questao_id == questao_id,
        )
    )


def garantir_estacao_liberada(
    db: Session, campanha: Campanha, estacao: Estacao, *, para_responder: bool
) -> calendario.EstadoDesafio:
    """Confere o calendário antes de entregar ou aceitar conteúdo."""
    desafio = obter_desafio(db, estacao.id)
    if desafio is None:
        raise Conflito("Esta estação ainda não tem data de liberação definida.")

    estado = calendario.estado(desafio, campanha)

    if not estado.liberado:
        if estado.bloqueado_pela_gestao:
            raise SemPermissao(
                "Este desafio foi bloqueado pela gestão da qualidade e voltará a ser "
                "liberado em breve."
            )
        raise SemPermissao(
            "Este desafio ainda não foi liberado. Volte na data indicada na sua jornada."
        )
    if para_responder and not estado.aceita_resposta:
        raise Conflito(
            "O prazo de resposta deste desafio foi encerrado. "
            "Você ainda pode consultar o conteúdo."
        )
    return estado


# --------------------------------------------------------------------------
# Validação do conteúdo enviado
# --------------------------------------------------------------------------
def validar_conteudo(questao: Questao, conteudo: dict[str, Any]) -> None:
    """Confere o formato e a coerência do que o navegador enviou.

    Nada aqui depende de validação feita no cliente: ids são conferidos contra
    as alternativas da própria questão.
    """
    ids_validos = {item.id for item in questao.alternativas}
    config = questao.config or {}

    match questao.tipo:
        case (
            TipoQuestao.MULTIPLA_ESCOLHA
            | TipoQuestao.VERDADEIRO_FALSO
            | TipoQuestao.DECISAO_SITUACIONAL
        ):
            escolhida = conteudo.get("alternativa_id")
            if escolhida not in ids_validos:
                raise Conflito("Escolha uma das alternativas apresentadas.")

            exigencia = str(config.get("justificativa") or "NENHUMA")
            justificativa = (conteudo.get("justificativa") or "").strip()
            if exigencia == "OBRIGATORIA" and not justificativa:
                raise Conflito("Escreva a justificativa da sua escolha.")
            if len(justificativa) > MAX_CARACTERES_ABSOLUTO:
                raise Conflito("A justificativa está longa demais.")

        case TipoQuestao.CHECKBOX:
            escolhidas = conteudo.get("alternativas_ids")
            if not isinstance(escolhidas, list) or not escolhidas:
                raise Conflito("Selecione pelo menos uma alternativa.")
            if len(set(escolhidas)) != len(escolhidas):
                raise Conflito("Há alternativa repetida na sua resposta.")
            if not set(escolhidas) <= ids_validos:
                raise Conflito("Há alternativa que não pertence a esta pergunta.")

        case TipoQuestao.ORDENAR_ETAPAS:
            ordem = conteudo.get("ordem")
            if not isinstance(ordem, list) or set(ordem) != ids_validos:
                raise Conflito("Ordene todas as etapas apresentadas, sem repetir nenhuma.")

        case TipoQuestao.ASSOCIACAO:
            pares = conteudo.get("pares")
            if not isinstance(pares, list) or len(pares) != len(ids_validos):
                raise Conflito("Associe todos os itens da primeira coluna.")

            usados_a = [par.get("a") for par in pares]
            usados_b = [par.get("b") for par in pares]
            if set(usados_a) != ids_validos:
                raise Conflito("Cada item da primeira coluna precisa de exatamente um par.")
            if len(set(usados_b)) != len(usados_b):
                raise Conflito("O mesmo item da segunda coluna foi usado mais de uma vez.")

        case TipoQuestao.DESCRITIVA:
            texto = (conteudo.get("texto") or "").strip()
            minimo = int(config.get("min_caracteres") or 0)
            maximo = int(config.get("max_caracteres") or 0)
            if not texto:
                raise Conflito("Escreva sua resposta.")
            if minimo and len(texto) < minimo:
                raise Conflito(f"Escreva pelo menos {minimo} caracteres.")
            if maximo and len(texto) > maximo:
                raise Conflito(f"O limite é de {maximo} caracteres.")
            if len(texto) > MAX_CARACTERES_ABSOLUTO:
                raise Conflito("A resposta está longa demais.")

        case TipoQuestao.ENCONTRE_ERROS:
            cliques = conteudo.get("cliques")
            if not isinstance(cliques, list) or not cliques:
                raise Conflito("Marque ao menos um ponto na imagem.")

            limite = int(config.get("max_cliques") or 0) or len(questao.regioes)
            if len(cliques) > limite:
                raise Conflito(f"Você pode marcar no máximo {limite} pontos.")

            for clique in cliques:
                try:
                    x = float(clique["x"])
                    y = float(clique["y"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise Conflito("Marcação inválida na imagem.") from exc
                if not (0 <= x <= 1 and 0 <= y <= 1):
                    raise Conflito("Há marcação fora da área da imagem.")


# --------------------------------------------------------------------------
# Progresso
# --------------------------------------------------------------------------
def obter_progresso(
    db: Session, campanha_id: int, usuario_id: int, estacao_id: int
) -> ProgressoEstacao:
    progresso = db.scalar(
        select(ProgressoEstacao).where(
            ProgressoEstacao.campanha_id == campanha_id,
            ProgressoEstacao.usuario_id == usuario_id,
            ProgressoEstacao.estacao_id == estacao_id,
        )
    )
    if progresso is None:
        progresso = ProgressoEstacao(
            campanha_id=campanha_id, usuario_id=usuario_id, estacao_id=estacao_id
        )
        db.add(progresso)
        db.flush()
    return progresso


def marcar_inicio(
    db: Session, campanha: Campanha, usuario: Usuario, estacao: Estacao
) -> ProgressoEstacao:
    """Registra que o participante abriu a estação (seção 18.1)."""
    progresso = obter_progresso(db, campanha.id, usuario.id, estacao.id)
    agora = agora_utc()

    if progresso.iniciado_em is None:
        progresso.iniciado_em = agora

    passaporte = db.scalar(
        select(Passaporte).where(
            Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario.id
        )
    )
    if passaporte is not None and passaporte.iniciado_em is None:
        passaporte.iniciado_em = agora

    return progresso


def exige_sugestao(estacao: Estacao) -> bool:
    """A estação MELHORAR tem a Ideia que Vale (seção 12).

    O nome ficou por compatibilidade com a tela: hoje quer dizer que a estação
    *tem* a ideia, não que ela é obrigatória. Desde 04/12/2026 a ideia é
    opcional quando a estação tem pergunta obrigatória (o jogo "Por quê, por
    quê?"); só numa estação de melhoria sem pergunta ela é a atividade.

    A checagem é feita aqui pela atitude, e não importando o módulo de
    sugestões, que por sua vez depende deste — importar os dois criaria ciclo.
    """
    return estacao.atitude is AtitudeEstacao.MELHORAR


def _enviou_sugestao(db: Session, campanha_id: int, usuario_id: int) -> bool:
    return bool(
        db.scalar(
            select(func.count(Sugestao.id)).where(
                Sugestao.campanha_id == campanha_id, Sugestao.usuario_id == usuario_id
            )
        )
    )


def atualizar_progresso(
    db: Session, campanha: Campanha, usuario: Usuario, estacao: Estacao
) -> ProgressoEstacao:
    """Recalcula o progresso da estação a partir do que foi gravado.

    Resposta incorreta conta como respondida: errar não impede concluir
    (seção 26.17). Na estação MELHORAR a Ideia que Vale é opcional: a estação
    conclui com as perguntas obrigatórias (o jogo). Só quando ela não tem
    pergunta obrigatória a ideia é a atividade que conclui.
    """
    questoes = questoes_publicadas(db, estacao.id)
    obrigatorias = {item.id for item in questoes if item.obrigatoria}

    respondidas = set(
        db.scalars(
            select(Resposta.questao_id).where(
                Resposta.campanha_id == campanha.id,
                Resposta.usuario_id == usuario.id,
                Resposta.questao_id.in_({item.id for item in questoes} or {0}),
            )
        )
    )

    sugestao_necessaria = exige_sugestao(estacao) and not obrigatorias
    sugestao_enviada = (
        _enviou_sugestao(db, campanha.id, usuario.id) if sugestao_necessaria else False
    )

    progresso = obter_progresso(db, campanha.id, usuario.id, estacao.id)
    progresso.questoes_respondidas = len(respondidas) + (1 if sugestao_enviada else 0)
    progresso.questoes_obrigatorias = len(obrigatorias) + (1 if sugestao_necessaria else 0)

    tem_requisito = bool(obrigatorias) or sugestao_necessaria
    questoes_ok = obrigatorias <= respondidas
    sugestao_ok = not sugestao_necessaria or sugestao_enviada

    # Na Melhoria em Cadeia só o "Por quê, por quê?" é obrigatório. A Ideia
    # que Vale é opcional (decisão da Qualidade, 04/12/2026): quem mandar
    # ganha a nota da avaliação, mas a estação conclui sem ela.
    concluiu = tem_requisito and questoes_ok and sugestao_ok

    if concluiu and progresso.concluido_em is None:
        progresso.concluido_em = agora_utc()
    # Uma estação concluída permanece concluída, mesmo que o gestor publique
    # novas perguntas depois (seção 17).

    db.flush()
    return progresso


def atualizar_passaporte(db: Session, campanha: Campanha, usuario: Usuario) -> Passaporte | None:
    """Marca a jornada como concluída quando todas as estações terminam."""
    passaporte = db.scalar(
        select(Passaporte).where(
            Passaporte.campanha_id == campanha.id, Passaporte.usuario_id == usuario.id
        )
    )
    if passaporte is None:
        return None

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
            select(func.count(ProgressoEstacao.id))
            .join(Estacao, Estacao.id == ProgressoEstacao.estacao_id)
            .where(
                ProgressoEstacao.campanha_id == campanha.id,
                ProgressoEstacao.usuario_id == usuario.id,
                ProgressoEstacao.concluido_em.isnot(None),
                Estacao.ativa.is_(True),
            )
        )
        or 0
    )

    if total_estacoes and concluidas >= total_estacoes and passaporte.concluido_em is None:
        agora = agora_utc()
        passaporte.concluido_em = agora
        passaporte.selo_emitido_em = agora

    db.flush()
    return passaporte


# --------------------------------------------------------------------------
# Envio
# --------------------------------------------------------------------------
def registrar_lancamento(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    resposta: Resposta,
    estacao_id: int | None,
    descricao: str,
) -> LancamentoPonto | None:
    """Lança os pontos da resposta no ledger.

    O índice único parcial sobre (campanha, usuário, origem, referência) impede
    um segundo lançamento para a mesma resposta (seção 15.5).
    """
    if resposta.pontuacao_final <= 0:
        return None

    lancamento = LancamentoPonto(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        origem=OrigemPonto.QUESTAO,
        referencia_id=resposta.id,
        pontos=resposta.pontuacao_final,
        descricao=descricao,
        resposta_id=resposta.id,
        estacao_id=estacao_id,
        criado_em=agora_utc(),
    )
    db.add(lancamento)
    db.flush()
    return lancamento


def enviar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    questao: Questao,
    conteudo: dict[str, Any],
    agora: datetime | None = None,
) -> RespostaRegistrada:
    """Grava a primeira resposta, corrige e lança os pontos.

    Tudo em uma transação só: ou resposta, progresso e pontos entram juntos, ou
    nada entra (seção 24.1).
    """
    if questao.status is not StatusConteudo.PUBLICADA:
        raise Conflito("Esta pergunta não está disponível.")
    if questao.estacao_id is None:
        raise Conflito("Esta pergunta não está vinculada a nenhuma estação.")

    estacao = db.get(Estacao, questao.estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")

    if questao.tipo.e_jogo:
        raise Conflito("Esta estação é um jogo: as jogadas vão pela partida da estação.")

    if resposta_existente(db, campanha.id, usuario.id, questao.id) is not None:
        raise Conflito(
            "Você já respondeu esta pergunta. A primeira resposta é a que vale; "
            "use a revisão para praticar sem alterar sua pontuação."
        )

    estado = garantir_estacao_liberada(db, campanha, estacao, para_responder=True)
    validar_conteudo(questao, conteudo)

    instante = agora or agora_utc()

    # Responder sem ter clicado em "Começar" (rota antiga, integração) também
    # abre a partida: a estação conta como iniciada do mesmo jeito.
    partida, _ = partidas.comecar(
        db, campanha=campanha, usuario=usuario, estacao=estacao, agora=instante
    )
    # Estação com tempo: depois do fim (com a tolerância), a resposta não vale.
    if cronometro.esgotado(partida, instante):
        raise Conflito(cronometro.MENSAGEM_ESGOTADO)

    resultado = corrigir(
        questao,
        conteudo,
        mapa_pares=(
            gabarito_associacao(questao, usuario.id)
            if questao.tipo is TipoQuestao.ASSOCIACAO
            else None
        ),
    )
    return gravar_resposta(
        db,
        campanha=campanha,
        usuario=usuario,
        questao=questao,
        estacao=estacao,
        conteudo=conteudo,
        resultado=resultado,
        estado=estado,
        instante=instante,
        partida=partida,
    )


def gravar_resposta(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    questao: Questao,
    estacao: Estacao,
    conteudo: dict[str, Any],
    resultado: ResultadoCorrecao,
    estado: calendario.EstadoDesafio,
    instante: datetime,
    partida: Partida,
) -> RespostaRegistrada:
    """Grava a resposta já corrigida, lança os pontos e atualiza a jornada.

    Serve às perguntas (corrigidas por ``corrigir``) e às estações-jogo
    (pontuadas pelo motor do jogo no servidor).
    """
    # A regra de atraso usa a data desta primeira resposta, nunca a data de uma
    # avaliação posterior (seção 9.3).
    calculo = aplicar_atraso(
        resultado.pontuacao_bruta, estado.dias_atraso, campanha.politica_atraso
    )

    resposta = Resposta(
        campanha_id=campanha.id,
        usuario_id=usuario.id,
        questao_id=questao.id,
        estacao_id=estacao.id,
        questao_versao=questao.versao,
        conteudo=conteudo,
        enviado_em=instante,
        # Referência do atraso (dia programado ou reabertura), não a liberação
        # antecipada: assim liberado_em × enviado_em reproduz dias_atraso.
        liberado_em=estado.prazo_desde or estado.liberado_em,
        politica_atraso=campanha.politica_atraso,
        dias_atraso=calculo.dias_atraso,
        fator_reducao=calculo.fator_reducao,
        pontuacao_maxima=questao.pontuacao_maxima,
        pontuacao_bruta=calculo.pontuacao_bruta,
        pontuacao_final=calculo.pontuacao_final,
        correta=resultado.correta,
        detalhe_correcao=resultado.detalhe,
        avaliacao_pendente=resultado.avaliacao_pendente,
    )
    db.add(resposta)
    db.flush()

    if not resultado.avaliacao_pendente:
        registrar_lancamento(
            db,
            campanha=campanha,
            usuario=usuario,
            resposta=resposta,
            estacao_id=estacao.id,
            descricao=f"{estacao.nome} — {questao.titulo}",
        )

    limpar_rascunho(db, campanha.id, usuario.id, questao.id)

    marcar_inicio(db, campanha, usuario, estacao)
    progresso = atualizar_progresso(db, campanha, usuario, estacao)
    passaporte = atualizar_passaporte(db, campanha, usuario)
    if progresso.concluido_em is not None:
        partidas.encerrar(partida, partidas.MOTIVO_CONCLUIDA, instante)

    # As conquistas são avaliadas depois do progresso, para que medalhas de
    # estação e de jornada enxerguem o estado já atualizado.
    conquistas.avaliar(db, campanha, usuario)

    return RespostaRegistrada(
        resposta=resposta,
        questao=questao,
        estacao_concluida=progresso.concluido_em is not None,
        jornada_concluida=passaporte is not None and passaporte.concluido_em is not None,
    )


# --------------------------------------------------------------------------
# Rascunho e revisão
# --------------------------------------------------------------------------
def salvar_rascunho(
    db: Session, campanha_id: int, usuario_id: int, questao_id: int, conteudo: dict[str, Any]
) -> RascunhoResposta:
    """Guarda a resposta em andamento, para o participante retomar depois."""
    rascunho = db.scalar(
        select(RascunhoResposta).where(
            RascunhoResposta.campanha_id == campanha_id,
            RascunhoResposta.usuario_id == usuario_id,
            RascunhoResposta.questao_id == questao_id,
        )
    )
    if rascunho is None:
        rascunho = RascunhoResposta(
            campanha_id=campanha_id,
            usuario_id=usuario_id,
            questao_id=questao_id,
            conteudo=conteudo,
            atualizado_em=agora_utc(),
        )
        db.add(rascunho)
    else:
        rascunho.conteudo = conteudo
        rascunho.atualizado_em = agora_utc()

    db.flush()
    return rascunho


def obter_rascunho(
    db: Session, campanha_id: int, usuario_id: int, questao_id: int
) -> RascunhoResposta | None:
    return db.scalar(
        select(RascunhoResposta).where(
            RascunhoResposta.campanha_id == campanha_id,
            RascunhoResposta.usuario_id == usuario_id,
            RascunhoResposta.questao_id == questao_id,
        )
    )


def limpar_rascunho(db: Session, campanha_id: int, usuario_id: int, questao_id: int) -> None:
    rascunho = obter_rascunho(db, campanha_id, usuario_id, questao_id)
    if rascunho is not None:
        db.delete(rascunho)
        db.flush()


def revisar(
    db: Session,
    *,
    campanha: Campanha,
    usuario: Usuario,
    questao: Questao,
    conteudo: dict[str, Any],
) -> tuple[RespostaRevisao, Any]:
    """Refaz a pergunta só para aprender.

    Não altera a resposta original nem gera pontos (seção 11).
    """
    original = resposta_existente(db, campanha.id, usuario.id, questao.id)
    if original is None:
        raise Conflito("Responda a pergunta antes de revisá-la.")

    validar_conteudo(questao, conteudo)
    resultado = corrigir(
        questao,
        conteudo,
        mapa_pares=(
            gabarito_associacao(questao, usuario.id)
            if questao.tipo is TipoQuestao.ASSOCIACAO
            else None
        ),
    )

    revisao = RespostaRevisao(
        resposta_id=original.id,
        usuario_id=usuario.id,
        questao_id=questao.id,
        conteudo=conteudo,
        correta=resultado.correta,
        criado_em=agora_utc(),
    )
    db.add(revisao)
    db.flush()
    return revisao, resultado


def total_pontos(db: Session, campanha_id: int, usuario_id: int) -> Decimal:
    """Soma do ledger: a única fonte de pontos confirmados.

    Sem os pontos das estações que só mostram o resultado depois de fechar
    (services.resultado_oculto): é o total que o participante vê.
    """
    from app.services import resultado_oculto

    ocultas = resultado_oculto.estacoes_ocultas(db, campanha_id)
    total = db.scalar(
        select(func.coalesce(func.sum(LancamentoPonto.pontos), 0)).where(
            LancamentoPonto.campanha_id == campanha_id,
            LancamentoPonto.usuario_id == usuario_id,
            resultado_oculto.condicao_lancamento(ocultas),
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.01"))
