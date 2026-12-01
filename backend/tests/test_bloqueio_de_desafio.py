"""Bloquear e liberar desafios pela gestão, e de quando conta o atraso.

Regras (decididas pelo negócio):

* "Bloquear" vale para qualquer estação liberada. Liberada antes da hora, ela
  volta a abrir sozinha no dia programado. Aberta pela própria data, fica
  fechada até "Liberar agora" ou uma nova data de liberação.
* O atraso nunca começa antes do dia programado. Reabrir depois de um bloqueio
  recomeça a contagem dali.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import FUSO_LOCAL, hoje_local
from app.models import DesafioDiario, LogAuditoria, PerfilUsuario, Resposta
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar


def _cenario(client, db, criar_usuario, criar_campanha, autenticar, *, dias_atras: int = 0):
    """Campanha publicada; a estação 1 é programada ``dias_atras`` dias antes de hoje
    e a estação 2 para o dia seguinte a ela."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    ana = criar_usuario(matricula="000101", nome="Ana Souza")
    campanha = criar_campanha(
        gestor, estacoes=2, hora_local=0, inicio=hoje_local() - timedelta(days=dias_atras)
    )
    primeira = adicionar_questao(db, campanha.id, estacao_de(db, campanha.id).id, pontos="60.00")
    segunda = adicionar_questao(
        db, campanha.id, estacao_de(db, campanha.id, ordem=2).id, pontos="60.00"
    )
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, gestor, ana, primeira, segunda


def _url(campanha_id: int, estacao_id: int, acao: str) -> str:
    return f"/api/v1/campanhas/{campanha_id}/estacoes/{estacao_id}/{acao}"


def _responder(client, db, questao, cabecalho):
    return client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )


# --------------------------------------------------------------------------
# Liberada antes da hora
# --------------------------------------------------------------------------
def test_antecipada_nao_gera_atraso_antes_do_dia_programado(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """O caso do print: estação 6 liberada dias antes aparecia com 2 dias de atraso."""
    campanha, _, _, _, segunda = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    estacao = estacao_de(db, campanha.id, ordem=2)  # programada para amanhã
    cabecalho = autenticar("000101")

    liberada = client.post(_url(campanha.id, estacao.id, "liberar"), headers=autenticar("SGQ001"))
    assert liberada.status_code == 200

    envio = _responder(client, db, segunda, cabecalho)
    assert envio.status_code == 201, envio.text
    assert envio.json()["dias_atraso"] == 0
    assert envio.json()["pontuacao_final"] == "60.00"

    # A referência gravada é o dia programado: liberado_em × enviado_em fecha
    # com os dias de atraso na memória de cálculo.
    db.expire_all()
    resposta = db.query(Resposta).filter_by(questao_id=segunda.id).one()
    desafio = db.query(DesafioDiario).filter_by(estacao_id=estacao.id).one()
    assert resposta.liberado_em == desafio.liberar_em


def test_bloquear_antecipada_volta_para_a_data_programada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, _, _ = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    estacao = estacao_de(db, campanha.id, ordem=2)
    cabecalho = autenticar("SGQ001")
    client.post(_url(campanha.id, estacao.id, "liberar"), headers=cabecalho)

    bloqueada = client.post(_url(campanha.id, estacao.id, "bloquear"), headers=cabecalho)

    assert bloqueada.status_code == 200, bloqueada.text
    corpo = bloqueada.json()
    assert corpo["estado"]["situacao"] == "BLOQUEADO"
    # Não é um bloqueio "pela gestão": abre sozinha no dia programado.
    assert corpo["estado"]["bloqueado_pela_gestao"] is False
    assert corpo["desafio"]["liberado_manualmente_em"] is None

    jornada = client.get("/api/v1/jornada/minha", headers=autenticar("000101")).json()
    segunda = next(item for item in jornada["estacoes"] if item["ordem"] == 2)
    assert segunda["status"] == "BLOQUEADA"
    assert segunda["liberado_em"] is not None  # "Libera em" continua anunciado
    assert jornada["proxima_liberacao"] is not None


# --------------------------------------------------------------------------
# Aberta pela própria data
# --------------------------------------------------------------------------
def test_bloquear_estacao_aberta_fecha_ate_nova_liberacao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, primeira, _ = _cenario(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atras=3
    )
    estacao = estacao_de(db, campanha.id)
    participante = autenticar("000101")

    bloqueada = client.post(_url(campanha.id, estacao.id, "bloquear"), headers=autenticar("SGQ001"))

    assert bloqueada.status_code == 200, bloqueada.text
    assert bloqueada.json()["estado"]["situacao"] == "BLOQUEADO"
    assert bloqueada.json()["estado"]["bloqueado_pela_gestao"] is True

    # O participante não abre, não responde e não vê "Libera em" com data passada.
    aberta = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=participante)
    assert aberta.status_code == 403
    assert "bloqueado pela gestão" in aberta.json()["detail"]
    assert _responder(client, db, primeira, participante).status_code == 403
    jornada = client.get("/api/v1/jornada/minha", headers=participante).json()
    linha = next(item for item in jornada["estacoes"] if item["ordem"] == 1)
    assert linha["status"] == "BLOQUEADA"
    assert linha["bloqueada_pela_gestao"] is True
    assert linha["liberado_em"] is None

    log = db.query(LogAuditoria).filter_by(acao="DESAFIO_BLOQUEADO_MANUALMENTE").one()
    assert log.dados_novos == {"resultado": "SUSPENSO"}


def test_reabrir_depois_do_bloqueio_recomeca_o_atraso(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Programada há 3 dias, bloqueada e reaberta hoje: quem responde hoje não
    tem atraso — os dias fechados não penalizam."""
    campanha, _, _, primeira, _ = _cenario(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atras=3
    )
    estacao = estacao_de(db, campanha.id)
    gestao = autenticar("SGQ001")
    client.post(_url(campanha.id, estacao.id, "bloquear"), headers=gestao)

    reaberta = client.post(_url(campanha.id, estacao.id, "liberar"), headers=gestao)
    assert reaberta.status_code == 200, reaberta.text
    assert reaberta.json()["estado"]["situacao"] == "DISPONIVEL"
    assert reaberta.json()["estado"]["dias_atraso"] == 0

    envio = _responder(client, db, primeira, autenticar("000101"))
    assert envio.status_code == 201, envio.text
    assert envio.json()["dias_atraso"] == 0
    assert "reaberta" in (
        db.query(LogAuditoria)
        .filter_by(acao="DESAFIO_LIBERADO_MANUALMENTE")
        .order_by(LogAuditoria.id.desc())
        .first()
        .descricao
    )


def test_sem_bloqueio_o_atraso_continua_contando_do_dia_programado(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Controle: sem mexer na liberação, três dias depois são três dias de atraso."""
    campanha, _, _, primeira, _ = _cenario(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atras=3
    )

    envio = _responder(client, db, primeira, autenticar("000101"))

    assert envio.json()["dias_atraso"] == 3
    assert envio.json()["pontuacao_final"] == "15.00"


def test_respostas_ja_enviadas_ficam_depois_do_bloqueio(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, ana, primeira, _ = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    assert _responder(client, db, primeira, autenticar("000101")).status_code == 201

    client.post(
        _url(campanha.id, estacao_de(db, campanha.id).id, "bloquear"), headers=autenticar("SGQ001")
    )

    db.expire_all()
    assert db.query(Resposta).filter_by(usuario_id=ana.id).count() == 1
    extrato = client.get("/api/v1/jornada/pontuacao", headers=autenticar("000101"))
    assert extrato.status_code == 200


def test_nova_data_de_liberacao_desfaz_o_bloqueio(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, _, _ = _cenario(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atras=3
    )
    estacao = estacao_de(db, campanha.id)
    gestao = autenticar("SGQ001")
    client.post(_url(campanha.id, estacao.id, "bloquear"), headers=gestao)
    desafio = db.query(DesafioDiario).filter_by(estacao_id=estacao.id).one()
    # Sem fuso, a API lê como horário de São Paulo; converte por ele, não pelo da máquina.
    mesma_data = desafio.liberar_em.astimezone(FUSO_LOCAL).replace(tzinfo=None).isoformat()

    # Salvar com a mesma data (mudando só a pontuação) mantém o bloqueio.
    mesma = client.put(
        _url(campanha.id, estacao.id, "desafio"),
        headers=gestao,
        json={"dia": 1, "liberar_em": mesma_data, "pontuacao_maxima": "80.00"},
    )
    assert mesma.status_code == 200, mesma.text
    assert mesma.json()["estado"]["bloqueado_pela_gestao"] is True

    # Uma data nova é um novo plano: abre na data nova.
    amanha = (hoje_local() + timedelta(days=1)).isoformat() + "T08:00:00"
    nova = client.put(
        _url(campanha.id, estacao.id, "desafio"),
        headers=gestao,
        json={"dia": 1, "liberar_em": amanha},
    )
    assert nova.status_code == 200, nova.text
    assert nova.json()["estado"]["bloqueado_pela_gestao"] is False
    assert nova.json()["estado"]["situacao"] == "BLOQUEADO"  # até amanhã


# --------------------------------------------------------------------------
# Recusas e permissões
# --------------------------------------------------------------------------
def test_bloquear_o_que_ja_esta_bloqueado_e_recusado(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, _, _ = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    futura = estacao_de(db, campanha.id, ordem=2)

    resposta = client.post(_url(campanha.id, futura.id, "bloquear"), headers=autenticar("SGQ001"))

    assert resposta.status_code == 409


def test_participante_nao_bloqueia_nem_libera(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, _, _ = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    participante = autenticar("000101")

    for acao, ordem in (("bloquear", 1), ("liberar", 2)):
        estacao = estacao_de(db, campanha.id, ordem=ordem)
        assert client.post(_url(campanha.id, estacao.id, acao), headers=participante).status_code == 403


def test_campanha_encerrada_nao_bloqueia(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, _, _, _ = _cenario(client, db, criar_usuario, criar_campanha, autenticar)
    gestao = autenticar("SGQ001")
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=gestao)

    resposta = client.post(
        _url(campanha.id, estacao_de(db, campanha.id).id, "bloquear"), headers=gestao
    )

    assert resposta.status_code == 409
