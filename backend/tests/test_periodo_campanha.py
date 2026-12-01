"""Participação só dentro do período da campanha (seção 19).

Responder atrasado é permitido (seção 8.3), mas dentro da campanha. Passado o
último dia, a participação se encerra mesmo que o gestor ainda não tenha
mudado a campanha para "encerrada": sem isso, uma campanha esquecida como
publicada continuaria aceitando respostas e mexendo no ranking depois do fim.

A consulta continua aberta: passaportes e históricos de campanhas encerradas
seguem disponíveis (seção 19).
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import FUSO_LOCAL, hoje_local
from app.models import (
    AtitudeEstacao,
    Campanha,
    DesafioDiario,
    LancamentoPonto,
    PerfilUsuario,
    PoliticaAtraso,
)
from app.services.calendario import SituacaoDesafio, estado
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar


def preparar(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    autenticar,
    *,
    fim_ha_dias: int,
):
    """Campanha publicada que começou há 5 dias e terminou há `fim_ha_dias`."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")

    hoje = hoje_local()
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        inicio=hoje - timedelta(days=5),
        fim=hoje - timedelta(days=fim_ha_dias),
    )
    questao = adicionar_questao(db, campanha.id, estacao_de(db, campanha.id).id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, questao


def responder(client: TestClient, db: Session, questao, cabecalho: dict):
    return client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )


# --------------------------------------------------------------------------
# Respostas
# --------------------------------------------------------------------------
def test_resposta_depois_do_fim_da_campanha_e_recusada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, fim_ha_dias=1
    )

    resposta = responder(client, db, questao, autenticar("000123"))

    assert resposta.status_code == 409
    assert "encerrad" in resposta.json()["detail"]
    assert db.query(LancamentoPonto).filter_by(campanha_id=campanha.id).count() == 0


def test_resposta_no_ultimo_dia_da_campanha_e_aceita(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """O último dia conta inteiro: o período é inclusivo."""
    _, questao = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, fim_ha_dias=0
    )

    resposta = responder(client, db, questao, autenticar("000123"))

    assert resposta.status_code == 201, resposta.text


def test_conteudo_segue_consultavel_depois_do_fim(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, fim_ha_dias=1
    )
    estacao = estacao_de(db, campanha.id)

    resposta = client.get(
        f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("000123")
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["estado"]["situacao"] == "ENCERRADO"
    assert corpo["estado"]["aceita_resposta"] is False


# --------------------------------------------------------------------------
# Sugestões
# --------------------------------------------------------------------------
def test_sugestao_depois_do_fim_da_campanha_e_recusada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    hoje = hoje_local()
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        inicio=hoje - timedelta(days=5),
        fim=hoje - timedelta(days=1),
    )
    estacao = estacao_de(db, campanha.id)
    estacao.atitude = AtitudeEstacao.MELHORAR
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.post(
        "/api/v1/jornada/sugestoes",
        headers=autenticar("000123"),
        json={
            "descricao": "Revisar o checklist de liberação de lote a cada turno.",
            "beneficios": ["EVITAR_ERROS"],
        },
    )

    assert resposta.status_code == 409
    assert "encerrad" in resposta.json()["detail"]


# --------------------------------------------------------------------------
# Regra pura
# --------------------------------------------------------------------------
def _instante(dia, hora: int) -> datetime:
    return datetime.combine(dia, time(hora, 0), tzinfo=FUSO_LOCAL).astimezone(UTC)


def _cenario() -> tuple[DesafioDiario, Campanha]:
    inicio = datetime(2026, 5, 11).date()
    campanha = Campanha(
        nome="Teste",
        data_inicio=inicio,
        data_fim=inicio + timedelta(days=5),
        politica_atraso=PoliticaAtraso.DIVISOR_DIAS_MAIS_UM,
        permite_resposta_atrasada=True,
    )
    desafio = DesafioDiario(
        estacao_id=1,
        campanha_id=1,
        dia=1,
        liberar_em=_instante(inicio, 8),
        aceita_resposta_atrasada=True,
        pontuacao_maxima=Decimal("120.00"),
    )
    return desafio, campanha


def test_ultimo_minuto_do_ultimo_dia_ainda_aceita() -> None:
    """23h59 local do último dia: ainda dentro, com 5 dias de atraso.

    O corte segue o fuso de São Paulo. Em UTC este instante já é o dia
    seguinte ao fim da campanha: comparar em UTC encerraria a participação
    três horas antes do que o participante vê no relógio.
    """
    desafio, campanha = _cenario()
    agora = datetime.combine(
        campanha.data_fim, time(23, 59), tzinfo=FUSO_LOCAL
    ).astimezone(UTC)
    assert agora.date() == campanha.data_fim + timedelta(days=1)

    resultado = estado(desafio, campanha, agora=agora)

    assert resultado.aceita_resposta is True
    assert resultado.dias_atraso == 5


def test_primeiro_minuto_depois_do_fim_ja_encerra() -> None:
    """00h00 local do dia seguinte já é fora do período."""
    desafio, campanha = _cenario()
    agora = datetime.combine(
        campanha.data_fim + timedelta(days=1), time(0, 0), tzinfo=FUSO_LOCAL
    ).astimezone(UTC)

    resultado = estado(desafio, campanha, agora=agora)

    assert resultado.situacao is SituacaoDesafio.ENCERRADO
    assert resultado.aceita_resposta is False
