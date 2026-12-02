"""Envio de respostas, progresso e conclusão da jornada."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import (
    Alternativa,
    Estacao,
    LancamentoPonto,
    OrigemPonto,
    Passaporte,
    PerfilUsuario,
    ProgressoEstacao,
    Questao,
    RascunhoResposta,
    Resposta,
    StatusConteudo,
    TipoQuestao,
)


def adicionar_questao(
    db: Session,
    campanha_id: int,
    estacao_id: int,
    *,
    tipo: TipoQuestao = TipoQuestao.MULTIPLA_ESCOLHA,
    pontos: str = "20.00",
    obrigatoria: bool = True,
    titulo: str = "Pergunta",
    config: dict | None = None,
) -> Questao:
    questao = Questao(
        campanha_id=campanha_id,
        estacao_id=estacao_id,
        tipo=tipo,
        titulo=titulo,
        enunciado="Qual alternativa está correta?",
        obrigatoria=obrigatoria,
        pontuacao_maxima=Decimal(pontos),
        status=StatusConteudo.PUBLICADA,
        config=config or {},
    )
    db.add(questao)
    db.flush()

    if tipo in (
        TipoQuestao.MULTIPLA_ESCOLHA,
        TipoQuestao.VERDADEIRO_FALSO,
        TipoQuestao.DECISAO_SITUACIONAL,
        TipoQuestao.CHECKBOX,
    ):
        db.add_all(
            [
                Alternativa(questao_id=questao.id, ordem=1, texto="Certa", correta=True),
                Alternativa(questao_id=questao.id, ordem=2, texto="Errada", correta=False),
            ]
        )
    db.commit()
    db.refresh(questao)
    return questao


def publicar(client: TestClient, campanha_id: int, cabecalho: dict) -> None:
    resposta = client.post(f"/api/v1/campanhas/{campanha_id}/publicar", headers=cabecalho)
    assert resposta.status_code == 200, resposta.text


def estacao_de(db: Session, campanha_id: int, ordem: int = 1) -> Estacao:
    return db.query(Estacao).filter_by(campanha_id=campanha_id, ordem=ordem).one()


def id_correta(db: Session, questao_id: int) -> int:
    return db.query(Alternativa).filter_by(questao_id=questao_id, correta=True).one().id


def id_errada(db: Session, questao_id: int) -> int:
    return db.query(Alternativa).filter_by(questao_id=questao_id, correta=False).first().id


# --------------------------------------------------------------------------
# Abertura da estação
# --------------------------------------------------------------------------
def test_abrir_estacao_entrega_as_perguntas_sem_gabarito(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))
    estacao = estacao_de(db, campanha.id)

    corpo = client.get(
        f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("000123")
    ).json()

    assert corpo["estado"]["situacao"] == "DISPONIVEL"
    assert len(corpo["itens"]) == 1

    # O gabarito é conferido na estrutura, não por substring: a palavra
    # "correta" aparece legitimamente no enunciado da pergunta.
    questao = corpo["itens"][0]["questao"]
    assert "correta" not in questao
    assert "regioes" not in questao
    for alternativa in questao["alternativas"]:
        assert set(alternativa) == {"id", "ordem", "texto"}


def test_abrir_estacao_bloqueada_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))
    segunda = estacao_de(db, campanha.id, ordem=2)

    resposta = client.get(
        f"/api/v1/jornada/estacoes/{segunda.id}", headers=autenticar("000123")
    )

    assert resposta.status_code == 403
    assert "não foi liberado" in resposta.json()["detail"]


def test_abrir_estacao_marca_o_inicio_da_jornada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 18.1: participante iniciou ao começar a primeira estação."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))
    estacao = estacao_de(db, campanha.id)

    client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("000123"))

    db.expire_all()
    passaporte = (
        db.query(Passaporte)
        .filter_by(campanha_id=campanha.id, usuario_id=participante.id)
        .one()
    )
    assert passaporte.iniciado_em is not None


# --------------------------------------------------------------------------
# Envio
# --------------------------------------------------------------------------
def test_resposta_certa_no_prazo_pontua_integral(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    resultado = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert resultado.status_code == 201
    corpo = resultado.json()
    assert corpo["correta"] is True
    assert corpo["dias_atraso"] == 0
    assert corpo["pontuacao_final"] == "20.00"
    assert corpo["pontos_totais"] == "20.00"

    lancamento = (
        db.query(LancamentoPonto)
        .filter_by(campanha_id=campanha.id, usuario_id=participante.id)
        .one()
    )
    assert lancamento.origem is OrigemPonto.QUESTAO
    assert lancamento.pontos == Decimal("20.00")


def test_resposta_atrasada_recebe_pontuacao_reduzida(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 9: um dia de atraso vale metade."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(
        gestor, estacoes=1, inicio=hoje_local() - timedelta(days=1), hora_local=0
    )
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    ).json()

    assert corpo["dias_atraso"] == 1
    assert corpo["pontuacao_bruta"] == "20.00"
    assert corpo["pontuacao_final"] == "10.00"
    assert corpo["fator_reducao"] == "0.500000"


def test_primeira_resposta_e_a_que_vale(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.2: a segunda tentativa é recusada."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")
    url = f"/api/v1/jornada/questoes/{questao.id}/responder"

    primeira = client.post(
        url, headers=cabecalho, json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}}
    )
    segunda = client.post(
        url, headers=cabecalho, json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}}
    )

    assert primeira.status_code == 201
    assert segunda.status_code == 409
    assert db.query(Resposta).filter_by(questao_id=questao.id).count() == 1
    assert db.query(LancamentoPonto).count() == 0


def test_resposta_errada_nao_gera_lancamento(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
    ).json()

    assert corpo["correta"] is False
    assert corpo["pontuacao_final"] == "0.00"
    assert db.query(LancamentoPonto).count() == 0


def test_responder_desafio_bloqueado_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    segunda = estacao_de(db, campanha.id, ordem=2)
    questao = adicionar_questao(db, campanha.id, segunda.id)
    adicionar_questao(db, campanha.id, estacao_de(db, campanha.id).id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert resposta.status_code == 403
    assert db.query(Resposta).count() == 0


def test_alternativa_de_outra_pergunta_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """O servidor confere os ids contra a própria pergunta."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    primeira = adicionar_questao(db, campanha.id, estacao.id, titulo="Primeira")
    segunda = adicionar_questao(db, campanha.id, estacao.id, titulo="Segunda")
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.post(
        f"/api/v1/jornada/questoes/{primeira.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, segunda.id)}},
    )

    assert resposta.status_code == 409


def test_descritiva_fica_pendente_e_nao_lanca_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db,
        campanha.id,
        estacao.id,
        tipo=TipoQuestao.DESCRITIVA,
        pontos="50.00",
        config={"min_caracteres": 10, "max_caracteres": 500},
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"texto": "Proponho revisar o fluxo de recebimento do material."}},
    ).json()

    assert corpo["avaliacao_pendente"] is True
    assert corpo["correta"] is None
    assert corpo["pontos_totais"] == "0.00"
    assert db.query(LancamentoPonto).count() == 0


def test_descritiva_curta_demais_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db,
        campanha.id,
        estacao.id,
        tipo=TipoQuestao.DESCRITIVA,
        config={"min_caracteres": 50, "max_caracteres": 500},
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"texto": "Curto."}},
    )

    assert resposta.status_code == 409
    assert "50 caracteres" in resposta.json()["detail"]


# --------------------------------------------------------------------------
# Progresso e conclusão
# --------------------------------------------------------------------------
def test_responder_as_obrigatorias_conclui_a_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    primeira = adicionar_questao(db, campanha.id, estacao.id, titulo="Obrigatória 1")
    segunda = adicionar_questao(db, campanha.id, estacao.id, titulo="Obrigatória 2")
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")

    uma = client.post(
        f"/api/v1/jornada/questoes/{primeira.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, primeira.id)}},
    ).json()
    assert uma["estacao_concluida"] is False

    duas = client.post(
        f"/api/v1/jornada/questoes/{segunda.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, segunda.id)}},
    ).json()
    assert duas["estacao_concluida"] is True

    db.expire_all()
    progresso = (
        db.query(ProgressoEstacao)
        .filter_by(usuario_id=participante.id, estacao_id=estacao.id)
        .one()
    )
    assert progresso.concluido_em is not None


def test_resposta_errada_tambem_conclui_a_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 26.17: errar não impede concluir a jornada."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
    ).json()

    assert corpo["correta"] is False
    assert corpo["estacao_concluida"] is True


def test_pergunta_opcional_nao_trava_a_conclusao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    obrigatoria = adicionar_questao(db, campanha.id, estacao.id, titulo="Obrigatória")
    adicionar_questao(db, campanha.id, estacao.id, titulo="Extra", obrigatoria=False)
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.post(
        f"/api/v1/jornada/questoes/{obrigatoria.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, obrigatoria.id)}},
    ).json()

    assert corpo["estacao_concluida"] is True


def test_concluir_todas_as_estacoes_emite_o_selo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(
        gestor, estacoes=2, hora_local=0, inicio=hoje_local() - timedelta(days=1)
    )
    cabecalho = autenticar("000123")

    questoes = [
        adicionar_questao(db, campanha.id, estacao_de(db, campanha.id, ordem).id)
        for ordem in (1, 2)
    ]
    publicar(client, campanha.id, autenticar("SGQ001"))

    for questao in questoes[:-1]:
        client.post(
            f"/api/v1/jornada/questoes/{questao.id}/responder",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
        )

    final = client.post(
        f"/api/v1/jornada/questoes/{questoes[-1].id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questoes[-1].id)}},
    ).json()

    assert final["jornada_concluida"] is True

    db.expire_all()
    passaporte = (
        db.query(Passaporte)
        .filter_by(campanha_id=campanha.id, usuario_id=participante.id)
        .one()
    )
    assert passaporte.concluido_em is not None
    assert passaporte.selo_emitido_em is not None


# --------------------------------------------------------------------------
# Rascunho e revisão
# --------------------------------------------------------------------------
def test_rascunho_e_devolvido_ao_reabrir_a_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 8.3: permitir retomar atividades não enviadas."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db, campanha.id, estacao.id, tipo=TipoQuestao.DESCRITIVA, config={"min_caracteres": 5}
    )
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")

    client.put(
        f"/api/v1/jornada/questoes/{questao.id}/rascunho",
        headers=cabecalho,
        json={"conteudo": {"texto": "Ainda estou escrevendo"}},
    )

    corpo = client.get(
        f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho
    ).json()

    assert corpo["itens"][0]["rascunho"]["texto"] == "Ainda estou escrevendo"


def test_rascunho_some_depois_do_envio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")

    client.put(
        f"/api/v1/jornada/questoes/{questao.id}/rascunho",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
    )
    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert db.query(RascunhoResposta).count() == 0


def test_revisao_nao_altera_a_pontuacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 11: revisões não sobrescrevem a resposta original."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
    )

    revisao = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/revisar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert revisao.status_code == 200
    assert revisao.json()["correta"] is True

    db.expire_all()
    original = db.query(Resposta).filter_by(questao_id=questao.id).one()
    assert original.correta is False
    assert original.pontuacao_final == Decimal("0.00")
    assert db.query(LancamentoPonto).count() == 0


def test_revisar_sem_ter_respondido_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/revisar",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert resposta.status_code == 409


def test_revisao_desligada_na_campanha_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """SDQ26: uma única partida por estação, nem para praticar se refaz."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    cabecalho_gestor = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho_gestor)
    alterada = client.patch(
        f"/api/v1/campanhas/{campanha.id}",
        headers=cabecalho_gestor,
        json={"permite_revisao": False},
    )
    assert alterada.status_code == 200, alterada.text
    assert alterada.json()["permite_revisao"] is False

    cabecalho = autenticar("000123")
    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
    )
    estacao_aberta = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho)
    assert estacao_aberta.json()["permite_revisao"] is False

    revisao = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/revisar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    assert revisao.status_code == 409
    assert "única partida" in revisao.json()["detail"]


# --------------------------------------------------------------------------
# Passaporte
# --------------------------------------------------------------------------
def test_passaporte_mostra_progresso_e_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    adicionar_questao(db, campanha.id, estacao_de(db, campanha.id, 2).id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("000123")

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    corpo = client.get("/api/v1/jornada/passaporte", headers=cabecalho).json()

    assert corpo["nome_completo"] == "Ana Souza"
    assert corpo["total_estacoes"] == 2
    assert corpo["estacoes_concluidas"] == 1
    assert corpo["percentual_progresso"] == 50
    assert corpo["pontos_confirmados"] == "20.00"
    assert corpo["selo"] is False
    assert corpo["estacoes"][0]["pontos"] == "20.00"


def test_passaporte_conta_os_dias_ate_o_inicio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Publicada antes do primeiro dia, o passaporte já aparece com a contagem."""
    from datetime import timedelta

    from app.core.tempo import hoje_local

    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    inicio = hoje_local() + timedelta(days=5)
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, inicio=inicio)
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/passaporte", headers=autenticar("000123")).json()

    assert corpo["data_inicio"] == inicio.isoformat()
    assert corpo["dias_para_comecar"] == 5
    assert corpo["estacoes_concluidas"] == 0


def test_passaporte_sem_contagem_depois_do_inicio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))

    corpo = client.get("/api/v1/jornada/passaporte", headers=autenticar("000123")).json()

    assert corpo["dias_para_comecar"] == 0


def test_passaporte_em_imagem_e_um_png(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))

    resposta = client.get(
        "/api/v1/jornada/passaporte/imagem", headers=autenticar("000123")
    )

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/png"
    assert resposta.content.startswith(b"\x89PNG")
    assert "passaporte-000123.png" in resposta.headers["content-disposition"]


def test_passaporte_exige_autenticacao(client: TestClient) -> None:
    assert client.get("/api/v1/jornada/passaporte").status_code == 401


def test_participante_de_outra_campanha_nao_responde(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.7: as campanhas são isoladas."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    outro_gestor = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")

    publicada = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, publicada.id, autenticar("SGQ001"))

    outra = criar_campanha(outro_gestor, estacoes=1, nome="Outra campanha", hora_local=0)
    questao_alheia = adicionar_questao(
        db, outra.id, estacao_de(db, outra.id).id
    )

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao_alheia.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao_alheia.id)}},
    )

    assert resposta.status_code == 404
    assert db.query(Resposta).count() == 0


def test_resposta_e_lancamento_entram_juntos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 24.1: resposta e pontuação na mesma transação."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    db.expire_all()
    resposta = db.query(Resposta).one()
    lancamento = db.query(LancamentoPonto).one()
    assert lancamento.resposta_id == resposta.id
    assert lancamento.pontos == resposta.pontuacao_final
    assert lancamento.criado_em is not None
    assert resposta.enviado_em <= agora_utc()
