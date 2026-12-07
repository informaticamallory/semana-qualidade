"""Pontuação das tripulações: a planilha da #SDQ26 na plataforma (07/12/2026)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import LogAuditoria, StatusCampanha
from app.services.pontuacao_tripulacoes import (
    FALTA_CONFERIR,
    FALTA_DATA,
    FORA_DO_PRAZO,
    MENOS_DA_METADE,
    NAO_REALIZADA,
    PENDENTE,
    VALIDADA,
    LinhaTripulacao,
    Parametros,
    calcular,
    classificar,
    status_da_atividade,
)
from tests.test_sugestoes import preparar

SDQ26 = Parametros(
    prazo_segundou=date(2026, 12, 8),
    inicio_dinamica=date(2026, 12, 7),
    prazo_dinamica=date(2026, 12, 10),
    peso_participacao=Decimal("50"),
    pontos_dinamica=Decimal("30"),
    pontos_segundou=Decimal("20"),
    estacoes_por_colaborador=6,
)
DIA_7 = date(2026, 12, 7)


def test_status_segue_a_ordem_da_planilha() -> None:
    prazo = {"inicio": DIA_7, "prazo": date(2026, 12, 10)}
    assert status_da_atividade(None, None, None, **prazo) == PENDENTE
    assert status_da_atividade(False, DIA_7, True, **prazo) == NAO_REALIZADA
    assert status_da_atividade(True, None, True, **prazo) == FALTA_DATA
    assert status_da_atividade(True, date(2026, 12, 11), True, **prazo) == FORA_DO_PRAZO
    assert status_da_atividade(True, date(2026, 12, 6), True, **prazo) == FORA_DO_PRAZO
    assert status_da_atividade(True, DIA_7, False, **prazo) == MENOS_DA_METADE
    assert status_da_atividade(True, date(2026, 12, 10), True, **prazo) == VALIDADA
    assert status_da_atividade(True, DIA_7, None, **prazo) == FALTA_CONFERIR


def test_calcula_participacao_atividades_total_e_media() -> None:
    linha = calcular(
        LinhaTripulacao(
            codigo="TRIP02",
            nome="Injeção – 2º turno",
            colaboradores=10,
            estacoes_realizadas=31,  # 31 / 60 = 51,67%
            soma_pontos=Decimal("123.45"),
            segundou_postou=True,
            segundou_data=DIA_7,
            segundou_metade=True,
            dinamica_postou=True,
            dinamica_data=date(2026, 12, 11),  # depois do prazo
            dinamica_metade=True,
        ),
        SDQ26,
    )
    assert linha.participacao == Decimal("0.5167")
    assert linha.pontos_participacao == Decimal("25.8")
    assert (linha.segundou_status, linha.pontos_segundou) == (VALIDADA, Decimal("20"))
    assert (linha.dinamica_status, linha.pontos_dinamica) == (FORA_DO_PRAZO, Decimal("0"))
    assert linha.total == Decimal("45.8")
    assert linha.media_pontos == Decimal("12.3")

    # Mais estações que o esperado não passa de 100% nem de 50 pontos.
    cheia = calcular(
        LinhaTripulacao(codigo="TRIP06", nome="x", colaboradores=2, estacoes_realizadas=20), SDQ26
    )
    assert cheia.participacao == Decimal("1.0000")
    assert cheia.pontos_participacao == Decimal("50.0")
    # Sem colaboradores, sem participação (como o "" da planilha).
    vazia = calcular(LinhaTripulacao(codigo="TRIP07", nome="x"), SDQ26)
    assert vazia.participacao is None and vazia.total == Decimal("0.0")


def test_desempate_participacao_depois_media_e_empate_divide() -> None:
    def linha(codigo: str, estacoes: int, soma: str, segundou: bool) -> LinhaTripulacao:
        return calcular(
            LinhaTripulacao(
                codigo=codigo,
                nome=codigo,
                colaboradores=10,
                estacoes_realizadas=estacoes,
                soma_pontos=Decimal(soma),
                segundou_postou=segundou or None,
                segundou_data=DIA_7 if segundou else None,
                segundou_metade=True if segundou else None,
            ),
            SDQ26,
        )

    # A e B: 30 estações → 25 + 20 = 45; C: 31 estações sem SEGUNDOU → 25.8.
    # B tem média maior que A; D é igual a A em tudo.
    a = linha("TRIP01", 30, "100", True)
    b = linha("TRIP02", 30, "150", True)
    c = linha("TRIP03", 31, "900", False)
    d = linha("TRIP04", 30, "100", True)
    ordem = classificar([a, b, c, d])
    assert [(item.codigo, item.posicao) for item in ordem] == [
        ("TRIP02", 1),
        ("TRIP01", 2),
        ("TRIP04", 2),
        ("TRIP03", 4),
    ]


def _url(campanha_id: int) -> str:
    return f"/api/v1/campanhas/{campanha_id}/tripulacoes"


def test_gestao_preenche_e_participante_nao_ve(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    gestao = autenticar("SGQ001")

    assert client.get(f"{_url(campanha.id)}/pontuacao", headers=autenticar("0123")).status_code == 403

    inicial = client.get(f"{_url(campanha.id)}/pontuacao", headers=gestao)
    assert inicial.status_code == 200, inicial.text
    dados = inicial.json()
    assert len(dados["tripulacoes"]) == 19
    assert dados["parametros"]["salvos"] is False
    # Sem parâmetros salvos: prazos contados do início da campanha.
    inicio = campanha.data_inicio
    assert dados["parametros"]["inicio_dinamica"] == inicio.isoformat()
    assert dados["parametros"]["prazo_segundou"] == (inicio + timedelta(days=1)).isoformat()
    assert dados["parametros"]["prazo_dinamica"] == (inicio + timedelta(days=3)).isoformat()

    salvo = client.put(
        f"{_url(campanha.id)}/pontuacao/trip15",
        headers=gestao,
        json={
            "colaboradores": 4,
            "estacoes_realizadas": 24,
            "soma_pontos": "800.00",
            "segundou_postou": True,
            "segundou_data": inicio.isoformat(),
            "segundou_metade": True,
            "observacoes": "  Conferido no Feedz por Ana.  ",
        },
    )
    assert salvo.status_code == 200, salvo.text
    primeira = salvo.json()["tripulacoes"][0]
    assert primeira["codigo"] == "TRIP15" and primeira["posicao"] == 1
    assert Decimal(primeira["total"]) == Decimal("70.0")  # 50 + 20
    assert primeira["dinamica_status"] == PENDENTE
    assert primeira["observacoes"] == "Conferido no Feedz por Ana."
    log = db.query(LogAuditoria).filter_by(acao="TRIPULACAO_PONTUACAO").one()
    assert log.dados_anteriores is None and log.dados_novos["colaboradores"] == 4

    # Mudar o prazo do SEGUNDOU para antes da postagem tira os 20 pontos.
    params = client.put(
        f"{_url(campanha.id)}/parametros",
        headers=gestao,
        json={
            "prazo_segundou": (inicio - timedelta(days=1)).isoformat(),
            "inicio_dinamica": inicio.isoformat(),
            "prazo_dinamica": (inicio + timedelta(days=3)).isoformat(),
            "peso_participacao": "50",
            "pontos_dinamica": "30",
            "pontos_segundou": "20",
            "estacoes_por_colaborador": 6,
        },
    )
    assert params.status_code == 200, params.text
    assert params.json()["parametros"]["salvos"] is True
    trip15 = next(t for t in params.json()["tripulacoes"] if t["codigo"] == "TRIP15")
    assert trip15["segundou_status"] == FORA_DO_PRAZO
    assert Decimal(trip15["total"]) == Decimal("50.0")


def test_recusa_codigo_inexistente_dado_invalido_e_campanha_arquivada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    gestao = autenticar("SGQ001")
    url = f"{_url(campanha.id)}/pontuacao"

    assert client.put(f"{url}/TRIP99", headers=gestao, json={}).status_code == 404
    assert client.put(f"{url}/TRIP01", headers=gestao, json={"colaboradores": -1}).status_code == 422
    assert (
        client.put(f"{url}/TRIP01", headers=autenticar("0123"), json={}).status_code == 403
    )

    campanha.status = StatusCampanha.ARQUIVADA
    db.commit()
    arquivada = client.put(f"{url}/TRIP01", headers=gestao, json={"colaboradores": 3})
    assert arquivada.status_code == 409
