"""Conteúdo das estações SDQ26 carregado do pacote aprovado."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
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


def test_fazer_tem_dez_situacoes_com_peso_por_nivel(
    db: Session, criar_usuario, criar_campanha
) -> None:
    """Especificação TI (04/12/2026): fácil 5, médio 10, difícil 20; total 100."""
    campanha = carregar(db, criar_usuario, criar_campanha)
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)

    questoes = db.query(Questao).filter_by(estacao_id=estacao.id).order_by(Questao.ordem).all()

    assert len(questoes) == 10
    assert sum(item.pontuacao_maxima for item in questoes) == Decimal("100.00")
    assert [int(item.pontuacao_maxima) for item in questoes] == [10, 10, 20, 10, 5, 5, 10, 20, 5, 5]
    assert [item.config["nivel"] for item in questoes] == [
        "MEDIO", "MEDIO", "DIFICIL", "MEDIO", "FACIL", "FACIL", "MEDIO", "DIFICIL", "FACIL", "FACIL",
    ]  # fmt: skip
    assert all(item.status is StatusConteudo.PUBLICADA for item in questoes)
    assert all(item.config.get("embaralhar_alternativas") for item in questoes)
    assert all(len(item.alternativas) == 4 for item in questoes)
    # Gabarito da especificação (índice na lista do HTML).
    corretas = [
        [alt.ordem - 1 for alt in item.alternativas if alt.correta][0] for item in questoes
    ]
    assert corretas == [2, 0, 1, 2, 1, 3, 2, 3, 1, 3]
    desafio = db.query(DesafioDiario).filter_by(estacao_id=estacao.id).one()
    assert desafio.pontuacao_maxima == Decimal("100.00")


@pytest.mark.parametrize(
    ("erradas", "esperado"),
    [
        ((), "100.00"),
        ((3,), "80.00"),
        ((2,), "90.00"),
        ((5,), "95.00"),
        ((1, 4, 8), "60.00"),
    ],
)
def test_fazer_testes_de_aceite_da_especificacao(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    autenticar,
    erradas: tuple[int, ...],
    esperado: str,
) -> None:
    criar_usuario(matricula="0123", nome="Ana Souza")
    campanha = carregar(db, criar_usuario, criar_campanha)
    for estacao in db.query(Estacao).filter_by(campanha_id=campanha.id):
        if estacao.atitude is not AtitudeEstacao.FAZER:
            estacao.ativa = False
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)
    cabecalho = autenticar("0123")
    corpo = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()

    for numero, item in enumerate(corpo["itens"], start=1):
        alternativa = (
            db.query(Alternativa)
            .filter_by(questao_id=item["questao"]["id"], correta=numero not in erradas)
            .first()
        )
        envio = client.post(
            f"/api/v1/jornada/questoes/{item['questao']['id']}/responder",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": alternativa.id}},
        )
        assert envio.status_code == 201, envio.text

    [linha] = ranking.calcular(db, db.get(Campanha, campanha.id))
    assert linha.pontos_total == Decimal(esperado)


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
    criar_usuario(matricula="0123", nome="Ana Souza")
    campanha = carregar(db, criar_usuario, criar_campanha)
    # Só as estações carregadas precisam de perguntas para publicar.
    for estacao in db.query(Estacao).filter_by(campanha_id=campanha.id):
        if estacao.atitude not in (AtitudeEstacao.FAZER, AtitudeEstacao.AVALIAR):
            estacao.ativa = False
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.FAZER)
    cabecalho = autenticar("0123")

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


# --------------------------------------------------------------------------
# Troca do jogo numa campanha já carregada (08/12/2026)
# --------------------------------------------------------------------------
def test_atualizar_jogo_troca_o_contra_o_relogio_enquanto_ninguem_jogou(
    db: Session, criar_usuario, criar_campanha
) -> None:
    """A versão revisada do Contra o Relógio entra na campanha já publicada."""
    campanha = carregar(db, criar_usuario, criar_campanha)
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.AGIR)
    questao = db.query(Questao).filter_by(estacao_id=estacao.id).one()
    # Simula a versão antiga: 7 cartas de etapa e 9 armadilhas.
    antiga = dict(questao.conteudo_jogo)
    antiga["cartas"] = antiga["cartas"][:16]
    questao.conteudo_jogo = antiga
    db.commit()

    troca = conteudo_sdq26.atualizar_jogo(db, campanha, AtitudeEstacao.AGIR)
    db.commit()

    db.refresh(questao)
    assert (troca.cartas_antes, troca.cartas_depois) == (16, 21)
    assert len(questao.conteudo_jogo["cartas"]) == 21
    assert questao.conteudo_jogo == conteudo_sdq26.ler("agir")
    desafio = db.query(DesafioDiario).filter_by(estacao_id=estacao.id).one()
    assert desafio.mensagem_apresentacao.endswith("Cada item afetado tira 1 ponto.")


def test_atualizar_jogo_poe_o_banco_de_casos_na_melhoria_em_cadeia(
    db: Session, criar_usuario, criar_campanha
) -> None:
    """Especificação de 08/12/2026: a versão simples vira o banco de 6 casos.

    Uma Ideia que Vale já enviada abre a partida sem o jogo: não impede a
    troca, e o jogo novo entra quando a pessoa clicar em Começar.
    """
    from app.core.tempo import agora_utc
    from app.models.partida import Partida

    campanha = carregar(db, criar_usuario, criar_campanha)
    pessoa = criar_usuario(matricula="0123", nome="Ana Souza")
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.MELHORAR)
    questao = db.query(Questao).filter_by(estacao_id=estacao.id).one()
    questao.conteudo_jogo = conteudo_sdq26.ler("melhorar_simples")
    agora = agora_utc()
    db.add(
        Partida(
            campanha_id=campanha.id,
            usuario_id=pessoa.id,
            estacao_id=estacao.id,
            iniciada_em=agora,
            atualizada_em=agora,
        )
    )
    db.commit()

    troca = conteudo_sdq26.atualizar_jogo(db, campanha, AtitudeEstacao.MELHORAR)
    db.commit()

    db.refresh(questao)
    assert (troca.cartas_antes, troca.cartas_depois) == (1, 6)
    assert questao.conteudo_jogo == conteudo_sdq26.ler("melhorar")


def test_atualizar_jogo_recusa_se_alguem_ja_comecou_e_estacao_sem_jogo(
    db: Session, criar_usuario, criar_campanha
) -> None:
    from app.core.erros import Conflito
    from app.core.tempo import agora_utc
    from app.models.partida import Partida

    campanha = carregar(db, criar_usuario, criar_campanha)
    pessoa = criar_usuario(matricula="0123", nome="Ana Souza")
    estacao = estacao_por_atitude(db, campanha.id, AtitudeEstacao.AGIR)
    questao = db.query(Questao).filter_by(estacao_id=estacao.id).one()
    agora = agora_utc()
    db.add(
        Partida(
            campanha_id=campanha.id,
            usuario_id=pessoa.id,
            estacao_id=estacao.id,
            questao_id=questao.id,
            iniciada_em=agora,
            atualizada_em=agora,
        )
    )
    db.commit()
    antes = questao.conteudo_jogo

    with pytest.raises(Conflito, match="1 partida"):
        conteudo_sdq26.atualizar_jogo(db, campanha, AtitudeEstacao.AGIR)
    db.rollback()
    db.refresh(questao)
    assert questao.conteudo_jogo == antes

    with pytest.raises(Conflito, match="não é um jogo"):
        conteudo_sdq26.atualizar_jogo(db, campanha, AtitudeEstacao.FAZER)
