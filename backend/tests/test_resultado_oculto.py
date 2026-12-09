"""Resultado só depois do fechamento (pedido de 09/12/2026, Fato ou Achismo)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, para_local
from app.models import AtitudeEstacao, DesafioDiario
from app.services import avaliacao, ranking, resultado_oculto
from app.services.respostas import questoes_publicadas
from tests.test_cronometro import abrir, responder
from tests.test_partidas_jogo import comecar, estacao, preparar


def test_acerto_explicacao_e_pontos_so_depois_de_fechar(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    avaliar = estacao(db, campanha, AtitudeEstacao.AVALIAR)
    amanha = para_local(agora_utc() + timedelta(days=1)).replace(tzinfo=None, second=0, microsecond=0)
    marca = resultado_oculto.marcar(db, campanha, AtitudeEstacao.AVALIAR, amanha)
    db.commit()
    assert marca.embaralhadas_fase2 == 5
    desafio = db.query(DesafioDiario).filter_by(estacao_id=avaliar.id).one()
    assert desafio.aceita_resposta_atrasada is False
    # Abre hoje, como na campanha real (sem atraso, que agora não é aceito).
    desafio.liberar_em = agora_utc() - timedelta(hours=1)
    desafio.liberado_manualmente_em = None
    db.commit()

    cabecalho = autenticar("0123")
    comecar(client, avaliar.id, cabecalho)
    questoes = questoes_publicadas(db, avaliar.id)
    enviada = responder(client, questoes[0], cabecalho, certa=True)
    assert enviada.status_code == 201, enviada.text
    corpo = enviada.json()
    assert corpo["resultado_oculto"] is True
    assert corpo["correta"] is None
    assert corpo["explicacao"] is None
    assert Decimal(corpo["pontuacao_final"]) == 0
    assert Decimal(corpo["pontos_totais"]) == 0
    assert "alternativa_correta_id" not in corpo["detalhe"]
    assert corpo["resultado_em"] is not None

    tela = abrir(client, avaliar.id, cabecalho)
    assert tela["resultado_oculto"] is True
    assert tela["feedback_educativo"] is None
    item = next(i for i in tela["itens"] if i["questao"]["id"] == questoes[0].id)
    assert item["resultado"]["correta"] is None
    assert item["resultado"]["explicacao"] is None
    # Revisão também entregaria o gabarito.
    assert (
        client.post(
            f"/api/v1/jornada/questoes/{questoes[1].id}/revisar",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": questoes[1].alternativas[0].id}},
        ).status_code
        == 409
    )

    # Ranking, extrato e passaporte esperam; a gestão (Pontuação) vê tudo.
    linhas = ranking.calcular(db, campanha)
    assert all(linha.pontos_total == 0 for linha in linhas)
    participante = linhas[0].usuario
    usuario_id = participante.id
    assert avaliacao.total_confirmado(db, campanha.id, usuario_id) == 0
    assert avaliacao.total_confirmado(db, campanha.id, usuario_id, com_ocultos=True) == Decimal("5.00")
    extrato = client.get("/api/v1/jornada/extrato", headers=cabecalho)
    if extrato.status_code == 200:
        assert all(r["estacao"] != avaliar.nome for r in extrato.json()["respostas"])

    # Fechou: aparece tudo, e ninguém mais responde.
    desafio.encerrar_em = agora_utc() - timedelta(minutes=1)
    db.commit()
    tela = abrir(client, avaliar.id, cabecalho)
    assert tela["resultado_oculto"] is False
    item = next(i for i in tela["itens"] if i["questao"]["id"] == questoes[0].id)
    assert item["resultado"]["correta"] is True
    assert item["resultado"]["explicacao"]
    assert ranking.calcular(db, campanha)[0].pontos_total == Decimal("5.00")
    assert responder(client, questoes[1], cabecalho).status_code == 409


def test_sem_marca_nada_muda(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    avaliar = estacao(db, campanha, AtitudeEstacao.AVALIAR)
    cabecalho = autenticar("0123")
    comecar(client, avaliar.id, cabecalho)
    enviada = responder(client, questoes_publicadas(db, avaliar.id)[0], cabecalho)
    assert enviada.status_code == 201, enviada.text
    assert enviada.json()["resultado_oculto"] is False
    assert enviada.json()["correta"] is True
    assert Decimal(enviada.json()["pontos_totais"]) == Decimal("5.00")


def test_fase2_passa_a_embaralhar_por_pessoa(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    from app.services.questoes import ordenar_para_participante

    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    avaliar = estacao(db, campanha, AtitudeEstacao.AVALIAR)
    resultado_oculto.marcar(db, campanha, AtitudeEstacao.AVALIAR, None)
    db.commit()
    questoes = questoes_publicadas(db, avaliar.id)
    fase2 = [q.id for q in questoes if (q.config or {}).get("comparacao")]
    assert len(fase2) == 5
    ordens = {
        tuple(q.id for q in ordenar_para_participante(questoes, usuario) if q.id in fase2)
        for usuario in range(1, 30)
    }
    assert len(ordens) > 1
    # A fase 1 continua antes da fase 2.
    ordem = ordenar_para_participante(questoes, 7)
    assert all(q.id in fase2 for q in ordem[-5:])
