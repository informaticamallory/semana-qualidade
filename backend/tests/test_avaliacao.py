"""Avaliação manual, ajustes e integridade do ledger de pontos."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import (
    LancamentoPonto,
    LogAuditoria,
    OrigemPonto,
    PerfilUsuario,
    Resposta,
    TipoQuestao,
)
from tests.test_respostas import adicionar_questao, estacao_de, publicar


def preparar_descritiva(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    autenticar,
    *,
    dias_atraso: int = 0,
    pontos: str = "100.00",
):
    """Campanha publicada com uma descritiva já respondida pelo participante."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123", nome="Ana Souza")
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=dias_atraso),
    )
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db,
        campanha.id,
        estacao.id,
        tipo=TipoQuestao.DESCRITIVA,
        pontos=pontos,
        config={"min_caracteres": 10, "max_caracteres": 1000},
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    envio = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"texto": "Proponho revisar o fluxo de recebimento do material."}},
    )
    assert envio.status_code == 201, envio.text

    resposta = db.query(Resposta).filter_by(questao_id=questao.id).one()
    return campanha, participante, resposta


# --------------------------------------------------------------------------
# Avaliação
# --------------------------------------------------------------------------
def test_listar_pendentes_mostra_o_atraso_ja_registrado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=2
    )

    pendentes = client.get(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/pendentes", headers=autenticar("SGQ001")
    ).json()

    assert len(pendentes) == 1
    assert pendentes[0]["participante"]["nome_completo"] == "Ana Souza"
    assert pendentes[0]["dias_atraso"] == 2
    assert pendentes[0]["percentual_disponivel"] == "33.33"
    assert "revisar o fluxo" in pendentes[0]["texto"]


def test_avaliar_aplica_a_reducao_do_atraso_do_envio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 9.4: nota 90 com dois dias de atraso rende 30 pontos."""
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=2
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "90.00", "feedback": "Boa proposta."},
    )

    assert resultado.status_code == 200
    corpo = resultado.json()
    assert corpo["nota"] == "90.00"
    assert corpo["dias_atraso"] == 2
    assert corpo["pontuacao_final"] == "30.00"

    db.expire_all()
    atualizada = db.get(Resposta, resposta.id)
    assert atualizada.avaliacao_pendente is False
    assert atualizada.pontuacao_final == Decimal("30.00")
    assert atualizada.feedback_avaliador == "Boa proposta."

    lancamento = db.query(LancamentoPonto).one()
    assert lancamento.origem is OrigemPonto.QUESTAO
    assert lancamento.pontos == Decimal("30.00")
    assert lancamento.usuario_id == participante.id


def test_avaliar_tarde_nao_aumenta_o_atraso(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 9.3: o atraso é o do envio, não o da avaliação."""
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=1
    )

    # O gestor demora dez dias para avaliar.
    resposta.enviado_em = agora_utc() - timedelta(days=10)
    db.commit()

    corpo = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "100.00"},
    ).json()

    # Continua 1 dia: metade dos pontos, não um décimo.
    assert corpo["dias_atraso"] == 1
    assert corpo["pontuacao_final"] == "50.00"


def test_nota_acima_do_maximo_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, pontos="50.00"
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "80.00"},
    )

    assert resultado.status_code == 409
    assert "50" in resultado.json()["detail"]


def test_nota_zero_e_valida(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "0"},
    )

    assert resultado.status_code == 200
    db.expire_all()
    assert db.get(Resposta, resposta.id).avaliacao_pendente is False
    # Sem pontos, sem lançamento.
    assert db.query(LancamentoPonto).count() == 0


def test_avaliar_questao_objetiva_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    from tests.test_respostas import id_correta

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    resposta = db.query(Resposta).one()

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "10"},
    )

    assert resultado.status_code == 409


def test_colaborador_nao_avalia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("000123"),
        json={"nota": "100"},
    )

    assert resultado.status_code == 403


# --------------------------------------------------------------------------
# Reavaliação
# --------------------------------------------------------------------------
def test_reavaliar_sem_motivo_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    url = f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "60"})
    segunda = client.post(url, headers=cabecalho, json={"nota": "80"})

    assert segunda.status_code == 409
    assert "motivo" in segunda.json()["detail"]


def test_reavaliar_lanca_ajuste_sem_duplicar_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.5: a correção entra como ajuste, nunca sobrescrevendo."""
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    url = f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "60"})
    segunda = client.post(
        url,
        headers=cabecalho,
        json={"nota": "80", "motivo_revisao": "Critério revisado pela Qualidade."},
    ).json()

    assert segunda["pontos_antes"] == "60.00"
    assert segunda["delta"] == "20.00"

    db.expire_all()
    lancamentos = (
        db.query(LancamentoPonto).filter_by(usuario_id=participante.id).all()
    )
    origens = sorted(item.origem.value for item in lancamentos)
    assert origens == ["AJUSTE", "QUESTAO"]

    # O lançamento original continua intacto.
    original = next(i for i in lancamentos if i.origem is OrigemPonto.QUESTAO)
    assert original.pontos == Decimal("60.00")

    # E o saldo bate com a nota nova.
    assert sum(item.pontos for item in lancamentos) == Decimal("80.00")


def test_reavaliar_para_menos_lanca_ajuste_negativo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    url = f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "90"})
    client.post(
        url, headers=cabecalho, json={"nota": "40", "motivo_revisao": "Nota corrigida."}
    )

    db.expire_all()
    total = sum(
        item.pontos
        for item in db.query(LancamentoPonto).filter_by(usuario_id=participante.id)
    )
    assert total == Decimal("40.00")


def test_reavaliacao_fica_na_auditoria(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 13.5: quem avaliou, quando, nota e motivo."""
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    url = f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "60"})
    client.post(
        url, headers=cabecalho, json={"nota": "80", "motivo_revisao": "Critério revisado."}
    )

    log = db.query(LogAuditoria).filter_by(acao="RESPOSTA_REAVALIADA").one()
    assert log.descricao == "Critério revisado."
    assert log.dados_anteriores["nota"] == "60.00"
    assert log.dados_novos["nota"] == "80.00"
    assert log.usuario_id is not None


# --------------------------------------------------------------------------
# Integridade do ledger
# --------------------------------------------------------------------------
def test_banco_impede_dois_lancamentos_para_a_mesma_resposta(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.5: a garantia é do banco, não só do código."""
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "50"},
    )

    db.add(
        LancamentoPonto(
            campanha_id=campanha.id,
            usuario_id=participante.id,
            origem=OrigemPonto.QUESTAO,
            referencia_id=resposta.id,
            pontos=Decimal("50.00"),
            descricao="Tentativa de duplicar",
            criado_em=agora_utc(),
        )
    )

    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_varios_ajustes_sobre_a_mesma_resposta_sao_permitidos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """O índice único é parcial: só QUESTAO e SUGESTAO são únicos."""
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    url = f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar"
    cabecalho = autenticar("SGQ001")

    client.post(url, headers=cabecalho, json={"nota": "30"})
    client.post(url, headers=cabecalho, json={"nota": "50", "motivo_revisao": "Primeira revisão."})
    client.post(url, headers=cabecalho, json={"nota": "70", "motivo_revisao": "Segunda revisão."})

    db.expire_all()
    ajustes = db.query(LancamentoPonto).filter_by(origem=OrigemPonto.AJUSTE).count()
    assert ajustes == 2
    total = sum(item.pontos for item in db.query(LancamentoPonto).all())
    assert total == Decimal("70.00")


# --------------------------------------------------------------------------
# Ajuste administrativo
# --------------------------------------------------------------------------
def test_ajuste_administrativo_altera_o_saldo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, _ = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=autenticar("SGQ001"),
        json={
            "usuario_id": participante.id,
            "pontos": "15.00",
            "motivo": "Compensação por indisponibilidade do sistema.",
        },
    )

    assert resultado.status_code == 200
    db.expire_all()
    lancamento = db.query(LancamentoPonto).filter_by(origem=OrigemPonto.AJUSTE).one()
    assert lancamento.pontos == Decimal("15.00")
    assert lancamento.observacao.startswith("Compensação")
    assert db.query(LogAuditoria).filter_by(acao="PONTOS_AJUSTADOS").count() == 1


def test_ajuste_negativo_desconta(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    cabecalho = autenticar("SGQ001")
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=cabecalho,
        json={"nota": "50"},
    )

    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=cabecalho,
        json={
            "usuario_id": participante.id,
            "pontos": "-20.00",
            "motivo": "Correção de lançamento indevido.",
        },
    )

    db.expire_all()
    total = sum(item.pontos for item in db.query(LancamentoPonto).all())
    assert total == Decimal("30.00")


def test_ajuste_sem_motivo_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, _ = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=autenticar("SGQ001"),
        json={"usuario_id": participante.id, "pontos": "10", "motivo": "x"},
    )

    assert resultado.status_code == 422


def test_ajuste_para_quem_nao_participa_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _ = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    estranho = criar_usuario(matricula="000999", nome="Não Inscrito")

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=autenticar("SGQ001"),
        json={
            "usuario_id": estranho.id,
            "pontos": "10",
            "motivo": "Tentativa indevida de lançamento.",
        },
    )

    assert resultado.status_code == 409


def test_qualquer_gestor_da_qualidade_avalia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Gestores administram todas as campanhas, inclusive a avaliação."""
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ002"),
        json={"nota": "100"},
    )

    assert resultado.status_code == 200, resultado.text


def test_outro_participante_nao_avalia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    criar_usuario(matricula="000999", nome="Outro Participante")

    resultado = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("000999"),
        json={"nota": "100"},
    )

    assert resultado.status_code == 403


# --------------------------------------------------------------------------
# Extrato do participante
# --------------------------------------------------------------------------
def test_extrato_separa_confirmado_de_pendente(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 14.6: pontos pendentes não entram no total confirmado."""
    campanha, _, _ = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, pontos="100.00"
    )

    corpo = client.get("/api/v1/jornada/pontuacao", headers=autenticar("000123")).json()

    assert corpo["pontos_confirmados"] == "0.00"
    assert corpo["itens_pendentes"] == 1
    assert corpo["pontos_possiveis_pendentes"] == "100.00"
    assert corpo["respostas"][0]["avaliacao_pendente"] is True


def test_extrato_mostra_os_pontos_perdidos_por_atraso(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=1
    )
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "100.00"},
    )

    corpo = client.get("/api/v1/jornada/pontuacao", headers=autenticar("000123")).json()

    assert corpo["pontos_confirmados"] == "50.00"
    assert corpo["pontos_perdidos_atraso"] == "50.00"
    assert corpo["itens_pendentes"] == 0
    assert corpo["respostas"][0]["pontos_perdidos"] == "50.00"
    assert corpo["respostas"][0]["fator_reducao"] == "0.500000"


def test_extrato_lista_os_lancamentos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, participante, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    cabecalho = autenticar("SGQ001")
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=cabecalho,
        json={"nota": "50"},
    )
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=cabecalho,
        json={
            "usuario_id": participante.id,
            "pontos": "5",
            "motivo": "Reconhecimento pela participação.",
        },
    )

    corpo = client.get("/api/v1/jornada/pontuacao", headers=autenticar("000123")).json()

    assert corpo["pontos_confirmados"] == "55.00"
    assert len(corpo["lancamentos"]) == 2


def test_gestao_lista_pontuacao_por_participante(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, resposta = preparar_descritiva(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    cabecalho = autenticar("SGQ001")
    client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta.id}/avaliar",
        headers=cabecalho,
        json={"nota": "70"},
    )

    lista = client.get(
        f"/api/v1/campanhas/{campanha.id}/pontuacao",
        headers=cabecalho,
        params={"busca": "Ana"},
    ).json()

    assert len(lista) == 1
    assert lista[0]["usuario"]["nome_completo"] == "Ana Souza"
    assert lista[0]["pontos_confirmados"] == "70.00"
    assert lista[0]["itens_pendentes"] == 0
