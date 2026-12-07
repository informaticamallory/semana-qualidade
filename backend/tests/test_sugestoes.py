"""Sugestões de melhoria: envio, avaliação e seleção das melhores."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import hoje_local
from app.models import (
    Area,
    AtitudeEstacao,
    AvaliacaoSugestao,
    Campanha,
    Estacao,
    LancamentoPonto,
    LogAuditoria,
    Notificacao,
    OrigemPonto,
    Partida,
    PerfilUsuario,
    ProgressoEstacao,
    Setor,
    StatusSugestao,
    Sugestao,
    Usuario,
)
from tests.test_respostas import publicar

TEXTO = (
    "Proponho padronizar a conferência de etiquetas na entrada do material, "
    "com uma lista de verificação afixada na bancada."
)


def preparar(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    autenticar,
    *,
    dias_atraso: int = 0,
    teto: str = "100.00",
):
    """Campanha publicada cuja única estação é a de melhorias."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123", nome="Ana Souza")
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=dias_atraso),
    )

    # A estação 1 do fixture nasce com atitude PERCEBER; aqui ela é a de
    # melhorias, que é a estação cuja atividade é a sugestão.
    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    estacao.atitude = AtitudeEstacao.MELHORAR
    estacao.nome = "Se Fosse Você..."
    db.query(Campanha).filter_by(id=campanha.id).update(
        {"pontuacao_maxima_sugestao": Decimal(teto)}
    )
    db.commit()

    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, participante, estacao


def enviar(client: TestClient, cabecalho: dict, **ajustes):
    corpo = {"descricao": TEXTO, "beneficios": ["EVITAR_ERROS", "REDUZIR_RETRABALHO"]}
    corpo.update(ajustes)
    return client.post("/api/v1/jornada/sugestoes", headers=cabecalho, json=corpo)


# --------------------------------------------------------------------------
# Envio
# --------------------------------------------------------------------------
def test_enviar_sugestao_registra_beneficios(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = enviar(client, autenticar("0123"))

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["status"] == "RECEBIDA"
    assert corpo["pontuavel"] is True
    assert sorted(corpo["beneficios"]) == ["EVITAR_ERROS", "REDUZIR_RETRABALHO"]
    assert corpo["pontuacao_final"] is None


def test_sugestao_exige_descricao_e_ganhos_sao_opcionais(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Ideia que Vale: a descrição é obrigatória no formulário; os ganhos, não."""
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")

    curta = enviar(client, cabecalho, descricao="Melhorar")
    sem_ganho = enviar(client, cabecalho, beneficios=[])

    assert curta.status_code == 422
    assert sem_ganho.status_code == 201, sem_ganho.text
    assert sem_ganho.json()["beneficios"] == []


def test_beneficio_desconhecido_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = enviar(client, autenticar("0123"), beneficios=["INVENTADO"])

    assert resposta.status_code == 409


def test_ideia_depois_do_prazo_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Pedido do cliente: ideias até 10/12; no dia 11 a equipe avalia."""
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=1)
    ontem = hoje_local() - timedelta(days=1)
    db.query(Campanha).filter_by(id=campanha.id).update({"sugestoes_ate": ontem})
    db.commit()
    cabecalho = autenticar("0123")

    prazo = client.get("/api/v1/jornada/sugestoes/prazo", headers=cabecalho).json()
    resposta = enviar(client, cabecalho)

    assert prazo == {"sugestoes_ate": ontem.isoformat(), "encerrado": True}
    assert resposta.status_code == 409
    assert "prazo para enviar ideias terminou" in resposta.json()["detail"]
    assert db.query(Sugestao).count() == 0


def test_ideia_no_ultimo_dia_do_prazo_e_aceita(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    db.query(Campanha).filter_by(id=campanha.id).update({"sugestoes_ate": hoje_local()})
    db.commit()
    cabecalho = autenticar("0123")

    prazo = client.get("/api/v1/jornada/sugestoes/prazo", headers=cabecalho).json()
    resposta = enviar(client, cabecalho)

    assert prazo["encerrado"] is False
    assert resposta.status_code == 201, resposta.text


def test_sem_prazo_das_ideias_nada_muda(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")

    prazo = client.get("/api/v1/jornada/sugestoes/prazo", headers=cabecalho).json()

    assert prazo == {"sugestoes_ate": None, "encerrado": False}
    assert enviar(client, cabecalho).status_code == 201


def test_gestao_define_o_prazo_dentro_do_periodo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    gestao = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}"

    fora = client.patch(url, headers=gestao, json={"sugestoes_ate": "2099-01-01"})
    dentro = client.patch(
        url, headers=gestao, json={"sugestoes_ate": campanha.data_inicio.isoformat()}
    )
    limpo = client.patch(url, headers=gestao, json={"sugestoes_ate": None})

    assert fora.status_code == 409
    assert dentro.status_code == 200, dentro.text
    assert dentro.json()["sugestoes_ate"] == campanha.data_inicio.isoformat()
    assert limpo.json()["sugestoes_ate"] is None


def test_somente_a_primeira_sugestao_e_pontuavel(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15: sem esse limite a pontuação por sugestões seria ilimitada."""
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")

    primeira = enviar(client, cabecalho).json()
    segunda = enviar(client, cabecalho, descricao=TEXTO + " Outra ideia.").json()

    assert primeira["pontuavel"] is True
    assert segunda["pontuavel"] is False


def test_sugestao_conclui_a_estacao_de_melhorias(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 12: a sugestão é a atividade da estação MELHORAR."""
    campanha, participante, estacao = preparar(
        client, db, criar_usuario, criar_campanha, autenticar
    )

    enviar(client, autenticar("0123"))

    db.expire_all()
    progresso = (
        db.query(ProgressoEstacao)
        .filter_by(usuario_id=participante.id, estacao_id=estacao.id)
        .one()
    )
    assert progresso.concluido_em is not None
    assert progresso.questoes_obrigatorias == 1
    assert progresso.questoes_respondidas == 1


def test_desafio_informa_a_nota_maxima_da_ideia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """A tela mostra até quanto a ideia pode valer, conforme a campanha."""
    _, _, estacao = preparar(client, db, criar_usuario, criar_campanha, autenticar, teto="80.00")

    corpo = client.get(
        f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("0123")
    ).json()

    assert corpo["exige_sugestao"] is True
    assert Decimal(corpo["pontuacao_maxima_sugestao"]) == Decimal("80")


def test_campanha_com_estacao_de_melhorias_sem_perguntas_publica(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """A estação MELHORAR não precisa de perguntas: a atividade é a sugestão."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    estacao.atitude = AtitudeEstacao.MELHORAR
    db.commit()

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/prontidao", headers=autenticar("SGQ001")
    ).json()

    assert prontidao["pronta"] is True


def test_ideia_antes_de_a_estacao_abrir_e_aceita_sem_mexer_na_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Decisão do cliente (07/12/2026): a ideia vale a qualquer momento.

    Com a estação Melhorar ainda fechada, a ideia é só registrada: sem
    partida, sem progresso, sem referência de atraso.
    """
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123")
    campanha = criar_campanha(
        gestor, estacoes=1, hora_local=0, inicio=hoje_local() + timedelta(days=3)
    )
    estacao = db.query(Estacao).filter_by(campanha_id=campanha.id, ordem=1).one()
    estacao.atitude = AtitudeEstacao.MELHORAR
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = enviar(client, autenticar("0123"))

    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["pontuavel"] is True
    db.expire_all()
    ideia = db.query(Sugestao).one()
    assert ideia.liberado_em is None
    assert ideia.dias_atraso == 0
    assert db.query(Partida).filter_by(usuario_id=participante.id).count() == 0
    assert (
        db.query(ProgressoEstacao)
        .filter_by(usuario_id=participante.id, estacao_id=estacao.id)
        .one_or_none()
        is None
    )


def test_listar_minhas_sugestoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")
    enviar(client, cabecalho)

    lista = client.get("/api/v1/jornada/sugestoes", headers=cabecalho).json()

    assert len(lista) == 1
    assert lista[0]["descricao"] == TEXTO


def test_beneficios_disponiveis_tem_rotulo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lista = client.get(
        "/api/v1/jornada/sugestoes/beneficios", headers=autenticar("0123")
    ).json()

    # Os seis ganhos da Ideia que Vale, na ordem do jogo original.
    assert [item["rotulo"] for item in lista] == [
        "Qualidade",
        "Segurança",
        "Menos tempo",
        "Menos custo",
        "Organização",
        "Satisfação do cliente",
    ]


# --------------------------------------------------------------------------
# Avaliação
# --------------------------------------------------------------------------
def test_sugestao_nao_pontua_antes_da_avaliacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.4: os pontos só entram depois da confirmação do gestor."""
    preparar(client, db, criar_usuario, criar_campanha, autenticar)
    enviar(client, autenticar("0123"))

    extrato = client.get(
        "/api/v1/jornada/pontuacao", headers=autenticar("0123")
    ).json()

    assert extrato["pontos_confirmados"] == "0.00"
    assert db.query(LancamentoPonto).count() == 0


def test_avaliar_aplica_a_regra_de_atraso(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 9.4: nota 90 com dois dias de atraso rende 30 pontos."""
    campanha, participante, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=2
    )
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={
            "nota": "90.00",
            "justificativa": "Ideia viável e de impacto direto.",
            "status": "SELECIONADA",
            "destaque": True,
        },
    )

    assert resultado.status_code == 200
    corpo = resultado.json()
    assert corpo["nota_original"] == "90.00"
    assert corpo["dias_atraso"] == 2
    assert corpo["pontuacao_final"] == "30.00"

    db.expire_all()
    sugestao = db.get(Sugestao, sugestao_id)
    assert sugestao.status is StatusSugestao.SELECIONADA
    assert sugestao.destaque is True

    lancamento = db.query(LancamentoPonto).one()
    assert lancamento.origem is OrigemPonto.SUGESTAO
    assert lancamento.pontos == Decimal("30.00")
    assert lancamento.usuario_id == participante.id


def test_nota_acima_do_teto_da_campanha_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, teto="50.00"
    )
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "80.00"},
    )

    assert resultado.status_code == 409
    assert "50" in resultado.json()["detail"]


def test_ideia_sem_pontos_e_escolhida_sem_creditar_nada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Teto zero: a sugestão vira a Ideia que Vale da SDQ26, sem pontos."""
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar, teto="0")
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar"

    com_nota = client.post(url, headers=autenticar("SGQ001"), json={"nota": "10.00"})
    assert com_nota.status_code == 409

    vencedora = client.post(
        url,
        headers=autenticar("SGQ001"),
        json={"nota": "0", "status": "SELECIONADA", "destaque": True},
    )
    assert vencedora.status_code == 200, vencedora.text

    db.expire_all()
    assert db.get(Sugestao, sugestao_id).destaque is True
    assert db.query(LancamentoPonto).count() == 0


def test_ideia_sem_pontos_pendente_nao_trava_a_homologacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Avaliar uma ideia sem pontos depois não muda o ranking congelado."""
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar, teto="0")
    enviar(client, autenticar("0123"))

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/homologacao", headers=autenticar("SGQ001")
    ).json()

    assert prontidao["sugestoes_pendentes"] == 1
    assert not any("sugest" in pendencia for pendencia in prontidao["pendencias"])


def test_segunda_sugestao_avaliada_nao_credita_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")
    enviar(client, cabecalho)
    segunda_id = enviar(client, cabecalho, descricao=TEXTO + " Outra.").json()["id"]

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{segunda_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "100.00"},
    )

    assert resultado.status_code == 200
    assert resultado.json()["pontos_creditados"] == "0.00"
    assert db.query(LancamentoPonto).count() == 0


def test_varias_sugestoes_podem_receber_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.4: várias sugestões podem ser pontuadas, uma por participante."""
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    outro = criar_usuario(matricula="0124", nome="Bruno Lima")
    client.post(f"/api/v1/campanhas/{campanha.id}/inscricoes/sincronizar", headers=autenticar("SGQ001"))

    primeira = enviar(client, autenticar("0123")).json()["id"]
    segunda = enviar(client, autenticar("0124")).json()["id"]
    cabecalho = autenticar("SGQ001")

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{primeira}/avaliar",
        headers=cabecalho,
        json={"nota": "80.00", "destaque": True},
    )
    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{segunda}/avaliar",
        headers=cabecalho,
        json={"nota": "60.00"},
    )

    db.expire_all()
    assert db.query(LancamentoPonto).count() == 2
    assert outro.id in {item.usuario_id for item in db.query(LancamentoPonto).all()}


def test_avaliacao_notifica_o_colaborador(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.4, passo 6."""
    campanha, participante, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "70.00"},
    )

    # A avaliação também pode conceder a medalha "Ideia em Destaque", que
    # gera a sua própria notificação; aqui interessa só a da avaliação.
    notificacao = (
        db.query(Notificacao)
        .filter_by(usuario_id=participante.id)
        .filter(Notificacao.tipo == "SUGESTAO_AVALIADA")
        .one()
    )
    assert "70.00" in notificacao.mensagem


def test_autor_ve_a_justificativa_mas_nao_a_observacao_interna(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")
    sugestao_id = enviar(client, cabecalho).json()["id"]

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={
            "nota": "70.00",
            "justificativa": "Boa ideia, vamos levar à reunião.",
            "observacao_interna": "Checar custo com a Engenharia antes de prometer.",
        },
    )

    minhas = client.get("/api/v1/jornada/sugestoes", headers=cabecalho).json()
    bruto = str(minhas)

    assert "vamos levar à reunião" in bruto
    assert "Checar custo" not in bruto


# --------------------------------------------------------------------------
# Reavaliação e auditoria
# --------------------------------------------------------------------------
def test_reavaliar_sem_motivo_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "60"})
    segunda = client.post(url, headers=cabecalho, json={"nota": "90"})

    assert segunda.status_code == 409
    assert "motivo" in segunda.json()["detail"]


def test_reavaliar_preserva_o_historico_e_ajusta_o_saldo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.5: nada é apagado; o saldo é acertado por ajuste."""
    campanha, participante, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "60"})
    client.post(
        url,
        headers=cabecalho,
        json={"nota": "90", "motivo_revisao": "Impacto maior do que o avaliado."},
    )
    client.post(
        url,
        headers=cabecalho,
        json={"nota": "75", "motivo_revisao": "Ajuste fino do critério."},
    )

    db.expire_all()
    avaliacoes = db.query(AvaliacaoSugestao).filter_by(sugestao_id=sugestao_id).all()
    assert len(avaliacoes) == 3
    assert sum(1 for item in avaliacoes if item.vigente) == 1

    total = sum(
        item.pontos
        for item in db.query(LancamentoPonto).filter_by(usuario_id=participante.id)
    )
    assert total == Decimal("75.00")


def test_historico_mostra_quem_avaliou(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    cabecalho = autenticar("SGQ001")

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=cabecalho,
        json={"nota": "60", "justificativa": "Primeira leitura."},
    )

    historico = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/historico",
        headers=cabecalho,
    ).json()

    assert len(historico) == 1
    assert historico[0]["avaliador"]["matricula"] == "SGQ001"
    assert historico[0]["vigente"] is True


def test_avaliacao_fica_na_auditoria(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "60", "justificativa": "Boa proposta."},
    )

    log = db.query(LogAuditoria).filter_by(acao="SUGESTAO_AVALIADA").one()
    assert log.dados_novos["nota"] == "60.00"
    assert log.usuario_id is not None


# --------------------------------------------------------------------------
# Fluxo de status e filtros
# --------------------------------------------------------------------------
def test_mudar_status_sem_nota(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    resposta = client.patch(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/status",
        headers=autenticar("SGQ001"),
        json={"status": "EM_ANALISE"},
    )

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "EM_ANALISE"
    assert db.query(LancamentoPonto).count() == 0


def test_status_que_depende_de_nota_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    resposta = client.patch(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/status",
        headers=autenticar("SGQ001"),
        json={"status": "SELECIONADA"},
    )

    assert resposta.status_code == 409


def test_filtrar_por_destaque_e_status(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="0124", nome="Bruno Lima")
    cabecalho = autenticar("SGQ001")
    client.post(f"/api/v1/campanhas/{campanha.id}/inscricoes/sincronizar", headers=cabecalho)

    primeira = enviar(client, autenticar("0123")).json()["id"]
    enviar(client, autenticar("0124"))

    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{primeira}/avaliar",
        headers=cabecalho,
        json={"nota": "90", "status": "SELECIONADA", "destaque": True},
    )

    destaques = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes",
        headers=cabecalho,
        params={"destaque": True},
    ).json()
    recebidas = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes",
        headers=cabecalho,
        params={"status": "RECEBIDA"},
    ).json()

    assert len(destaques) == 1
    assert len(recebidas) == 1
    assert recebidas[0]["participante"]["nome_completo"] == "Bruno Lima"


def test_resumo_conta_por_status(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, teto="80.00"
    )
    enviar(client, autenticar("0123"))

    resumo = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/resumo", headers=autenticar("SGQ001")
    ).json()

    assert resumo["total"] == 1
    assert resumo["pendentes"] == 1
    assert resumo["destaques"] == 0
    assert resumo["pontuacao_maxima"] == "80.00"


def test_qualquer_gestor_ve_as_sugestoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Gestores administram todas as campanhas, inclusive as sugestões."""
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    enviar(client, autenticar("0123"))

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes", headers=autenticar("SGQ002")
    )

    assert resposta.status_code == 200
    assert len(resposta.json()) == 1


def test_gestor_nao_envia_sugestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    preparar(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = enviar(client, autenticar("SGQ001"))

    assert resposta.status_code == 403


def test_colaborador_nao_acessa_a_area_de_avaliacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes", headers=autenticar("0123")
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Tela de Ideias: escolher a melhor com um clique, filtro por área
# --------------------------------------------------------------------------
def test_escolher_a_melhor_ideia_exige_nota_e_tirar_volta_a_avaliada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    gestor = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}"

    sem_nota = client.post(f"{url}/destaque", headers=gestor)
    assert sem_nota.status_code == 409
    assert "nota" in sem_nota.json()["detail"]

    client.post(f"{url}/avaliar", headers=gestor, json={"nota": "70.00"})
    escolhida = client.post(f"{url}/destaque", headers=gestor)
    assert escolhida.status_code == 200, escolhida.text
    assert escolhida.json()["destaque"] is True
    assert escolhida.json()["status"] == "SELECIONADA"
    assert client.post(f"{url}/destaque", headers=gestor).status_code == 409

    assert client.delete(f"{url}/destaque", headers=gestor).status_code == 200
    db.expire_all()
    sugestao = db.get(Sugestao, sugestao_id)
    assert sugestao.destaque is False
    assert sugestao.status is StatusSugestao.AVALIADA
    acoes = {item.acao for item in db.query(LogAuditoria)}
    assert {"SUGESTAO_DESTAQUE_ESCOLHIDO", "SUGESTAO_DESTAQUE_REMOVIDO"} <= acoes


def test_ideia_sem_pontos_pode_ser_escolhida_sem_nota(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar, teto="0.00")
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]

    escolhida = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/destaque",
        headers=autenticar("SGQ001"),
    )

    assert escolhida.status_code == 200, escolhida.text
    assert escolhida.json()["destaque"] is True


def test_lista_de_ideias_traz_a_area_e_filtra_por_ela(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    fabrica = Area(nome="Fábrica")
    producao = Setor(nome="Produção", ativo=True)
    db.add_all([fabrica, producao])
    db.flush()
    producao.area_id = fabrica.id
    db.query(Usuario).filter_by(id=participante.id).update({"setor_id": producao.id})
    db.commit()
    enviar(client, autenticar("0123"), onde="Expedição", problema="Etiquetas trocadas.")
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes"
    gestor = autenticar("SGQ001")

    da_area = client.get(url, headers=gestor, params={"area_id": fabrica.id}).json()
    outra = client.get(url, headers=gestor, params={"area_id": fabrica.id + 99}).json()
    por_onde = client.get(url, headers=gestor, params={"busca": "expedi"}).json()

    assert [item["area"] for item in da_area] == ["Fábrica"]
    assert outra == []
    assert len(por_onde) == 1


# --------------------------------------------------------------------------
# Excluir ideia (só o Superadmin, pedido de 07/12/2026)
# --------------------------------------------------------------------------
def _url_excluir(campanha_id: int, sugestao_id: int) -> str:
    return f"/api/v1/campanhas/{campanha_id}/sugestoes/{sugestao_id}/excluir"


def test_so_o_superadmin_exclui_ideia_e_com_motivo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    url = _url_excluir(campanha.id, sugestao_id)
    motivo = {"motivo": "Ideia de teste da implantação."}

    assert client.post(url, headers=autenticar("SGQ001"), json=motivo).status_code == 403
    assert client.post(url, headers=autenticar("0123"), json=motivo).status_code == 403
    curto = client.post(url, headers=autenticar("ADM001"), json={"motivo": "x"})
    assert curto.status_code == 422
    assert db.query(Sugestao).count() == 1


def test_excluir_ideia_avaliada_tira_os_pontos_e_registra(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    base = f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}"
    avaliada = client.post(
        f"{base}/avaliar", headers=autenticar("SGQ001"), json={"nota": "90.00", "destaque": True}
    )
    assert avaliada.status_code == 200, avaliada.text
    assert db.query(LancamentoPonto).count() == 1

    resposta = client.post(
        _url_excluir(campanha.id, sugestao_id),
        headers=autenticar("ADM001"),
        json={"motivo": "Ideia de teste da implantação."},
    )

    assert resposta.status_code == 200, resposta.text
    assert "90.00 ponto(s) saíram do ranking" in resposta.json()["mensagem"]
    db.expire_all()
    assert db.query(Sugestao).count() == 0
    assert db.query(AvaliacaoSugestao).count() == 0
    assert db.query(LancamentoPonto).filter_by(usuario_id=participante.id).count() == 0
    log = db.query(LogAuditoria).filter_by(acao="SUGESTAO_EXCLUIDA").one()
    assert log.descricao == "Ideia de teste da implantação."
    assert log.dados_anteriores["descricao"] == TEXTO
    assert log.dados_anteriores["nota"] == "90.00"
    assert log.dados_anteriores["pontos_retirados"] == "90.00"


def test_excluir_a_primeira_ideia_faz_a_seguinte_valer_nota(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    cabecalho = autenticar("0123")
    primeira = enviar(client, cabecalho).json()["id"]
    segunda = enviar(client, cabecalho, descricao=TEXTO + " Outra ideia.").json()["id"]
    gestor = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}/sugestoes"
    client.post(f"{url}/{primeira}/avaliar", headers=gestor, json={"nota": "40.00"})
    sem_pontos = client.post(f"{url}/{segunda}/avaliar", headers=gestor, json={"nota": "70.00"})
    assert sem_pontos.json()["pontos_creditados"] == "0.00"

    resposta = client.post(
        _url_excluir(campanha.id, primeira),
        headers=autenticar("ADM001"),
        json={"motivo": "Enviada por engano, duplicada."},
    )

    assert resposta.status_code == 200, resposta.text
    assert "passou a contar pontos" in resposta.json()["mensagem"]
    db.expire_all()
    restante = db.get(Sugestao, segunda)
    assert restante.pontuavel is True
    total = sum(
        item.pontos for item in db.query(LancamentoPonto).filter_by(usuario_id=participante.id)
    )
    assert total == Decimal("70.00")


def test_nao_exclui_ideia_com_ranking_homologado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    sugestao_id = enviar(client, autenticar("0123")).json()["id"]
    campanha.homologada_em = datetime.now(UTC)
    db.commit()

    resposta = client.post(
        _url_excluir(campanha.id, sugestao_id),
        headers=autenticar("ADM001"),
        json={"motivo": "Ideia de teste da implantação."},
    )

    assert resposta.status_code == 409
    assert db.query(Sugestao).count() == 1


# --------------------------------------------------------------------------
# Anexo da ideia: imagem ou PDF, opcional, até 10 MB (pedido de 07/12/2026)
# --------------------------------------------------------------------------
PDF_MINIMO = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _anexar(client: TestClient, cabecalho: dict, sugestao_id: int, nome: str, dados: bytes, tipo: str):
    return client.post(
        f"/api/v1/jornada/sugestoes/{sugestao_id}/anexo",
        headers=cabecalho,
        files={"arquivo": (nome, dados, tipo)},
    )


def test_autor_anexa_pdf_e_gestao_recebe_o_link(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    from tests.test_perfil_foto import imagem_png

    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")
    sugestao_id = enviar(client, cabecalho).json()["id"]

    resposta = _anexar(client, cabecalho, sugestao_id, "projeto.pdf", PDF_MINIMO, "application/pdf")
    assert resposta.status_code == 200, resposta.text
    anexo = resposta.json()["anexo"]
    assert anexo["tipo"] == "PDF" and anexo["nome"] == "projeto.pdf"

    # A gestão vê o anexo, e o link baixa o PDF como veio.
    lista = client.get(
        f"/api/v1/campanhas/{campanha.id}/sugestoes", headers=autenticar("SGQ001")
    ).json()
    url = lista[0]["anexo"]["url"]
    baixado = client.get(url)
    assert baixado.status_code == 200
    assert baixado.content == PDF_MINIMO
    assert baixado.headers["content-type"] == "application/pdf"
    assert baixado.headers["content-disposition"].startswith("attachment")
    # Sem assinatura, nada.
    assert client.get(url.split("?")[0] + "?exp=1&sig=x").status_code == 403

    # Trocar por uma imagem: vira WebP e o PDF anterior sai.
    troca = _anexar(client, cabecalho, sugestao_id, "foto.png", imagem_png(), "image/png")
    assert troca.status_code == 200, troca.text
    assert troca.json()["anexo"]["tipo"] == "IMAGEM"
    imagem = client.get(troca.json()["anexo"]["url"])
    assert imagem.headers["content-type"] == "image/webp"
    assert imagem.content[:4] == b"RIFF"


def test_anexo_recusa_tipo_errado_grande_e_de_outra_pessoa(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    from app.services import anexos_ideia

    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")
    sugestao_id = enviar(client, cabecalho).json()["id"]

    falso = _anexar(client, cabecalho, sugestao_id, "virus.pdf", b"MZ\x90\x00 nada de pdf", "application/pdf")
    assert falso.status_code == 400
    texto = _anexar(client, cabecalho, sugestao_id, "nota.txt", b"texto", "text/plain")
    assert texto.status_code == 400
    grande = PDF_MINIMO + b"0" * anexos_ideia.LIMITE_BYTES
    assert _anexar(client, cabecalho, sugestao_id, "grande.pdf", grande, "application/pdf").status_code == 400

    criar_usuario(matricula="0124")
    outro = _anexar(client, autenticar("0124"), sugestao_id, "a.pdf", PDF_MINIMO, "application/pdf")
    assert outro.status_code == 404
    db.expire_all()
    assert db.get(Sugestao, sugestao_id).anexo_path is None

    # Avaliada, o anexo não muda mais.
    client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "50.00"},
    )
    depois = _anexar(client, cabecalho, sugestao_id, "a.pdf", PDF_MINIMO, "application/pdf")
    assert depois.status_code == 409
