"""Conteúdo das estações SDQ26 carregado do pacote aprovado."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import hoje_local
from app.models import (
    Alternativa,
    AtitudeEstacao,
    Campanha,
    DesafioDiario,
    Estacao,
    PerfilUsuario,
    PoliticaAtraso,
    Questao,
    StatusConteudo,
)
from app.services import conteudo_sdq26, ranking
from tests.test_respostas import publicar


def estacao_por_atitude(db: Session, campanha_id: int, atitude: AtitudeEstacao) -> Estacao:
    return db.query(Estacao).filter_by(campanha_id=campanha_id, atitude=atitude).one()


def carregar(db: Session, criar_usuario, criar_campanha) -> Campanha:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    # Começou há seis dias: todas as estações já estão liberadas.
    campanha = criar_campanha(
        gestor, estacoes=6, hora_local=0, inicio=hoje_local() - timedelta(days=6)
    )
    # Regra da SDQ26: responder depois do dia não reduz os pontos.
    campanha.politica_atraso = PoliticaAtraso.SEM_REDUCAO
    conteudo_sdq26.carregar_estacoes(db, campanha)
    db.commit()
    return campanha


def test_fazer_tem_dez_situacoes_de_dez_pontos(db: Session, criar_usuario, criar_campanha) -> None:
    campanha = carregar(db, criar_usuario, criar_campanha)
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)

    questoes = db.query(Questao).filter_by(estacao_id=estacao.id).order_by(Questao.ordem).all()

    assert len(questoes) == 10
    assert sum(item.pontuacao_maxima for item in questoes) == Decimal("100.00")
    assert all(item.status is StatusConteudo.PUBLICADA for item in questoes)
    assert all(item.config.get("embaralhar_alternativas") for item in questoes)
    # Gabarito do HTML original: c = 0,2,0,1,2,0,1,2,1,2.
    corretas = [
        [alt.ordem - 1 for alt in item.alternativas if alt.correta][0] for item in questoes
    ]
    assert corretas == [0, 2, 0, 1, 2, 0, 1, 2, 1, 2]
    desafio = db.query(DesafioDiario).filter_by(estacao_id=estacao.id).one()
    assert desafio.pontuacao_maxima == Decimal("100.00")


def test_avaliar_tem_duas_fases_de_cem_pontos(db: Session, criar_usuario, criar_campanha) -> None:
    campanha = carregar(db, criar_usuario, criar_campanha)
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.AVALIAR)

    questoes = db.query(Questao).filter_by(estacao_id=estacao.id).order_by(Questao.ordem).all()

    fase1 = [item for item in questoes if item.config.get("estilo") == "fato_ou_achismo"]
    fase2 = [item for item in questoes if item.config.get("comparacao")]
    assert (len(fase1), len(fase2)) == (10, 5)
    assert sum(item.pontuacao_maxima for item in questoes) == Decimal("100.00")
    # 5 fatos e 5 achismos; fase 2 com c = 0,1,2,1,0.
    fatos = sum(
        1 for item in fase1 for alt in item.alternativas if alt.correta and alt.texto == "Fato"
    )
    assert fatos == 5
    corretas = [
        [alt.ordem - 1 for alt in item.alternativas if alt.correta][0] for item in fase2
    ]
    assert corretas == [0, 1, 2, 1, 0]


def test_carga_nao_sobrescreve_estacao_com_perguntas(
    db: Session, criar_usuario, criar_campanha
) -> None:
    campanha = carregar(db, criar_usuario, criar_campanha)

    segunda = conteudo_sdq26.carregar_estacoes(db, campanha)

    assert not segunda.criadas
    assert any("já tem" in motivo for motivo in segunda.puladas.values())
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)
    assert db.query(Questao).filter_by(estacao_id=estacao.id).count() == 10


def test_acertar_tudo_vale_cem_e_nota_maxima(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = carregar(db, criar_usuario, criar_campanha)
    # Só as estações carregadas precisam de perguntas para publicar.
    for estacao in db.query(Estacao).filter_by(campanha_id=campanha.id):
        if estacao.atitude not in (AtitudeEstacao.FAZER, AtitudeEstacao.AVALIAR):
            estacao.ativa = False
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)
    cabecalho = autenticar("000123")

    corpo = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()
    assert "correta" not in str(corpo["itens"][0]["questao"])

    for item in corpo["itens"]:
        certa = (
            db.query(Alternativa)
            .filter_by(questao_id=item["questao"]["id"], correta=True)
            .one()
        )
        envio = client.post(
            f"/api/v1/jornada/questoes/{item['questao']['id']}/responder",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": certa.id}},
        )
        assert envio.status_code == 201, envio.text

    [linha] = ranking.calcular(db, db.get(Campanha, campanha.id))
    assert linha.pontos_total == Decimal("100.00")
    assert linha.notas_maximas == 1
