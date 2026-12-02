"""Perfis de gestão não pontuam (regra de conflito de interesse).

Superadmin e Gestor da Qualidade são perfis exclusivamente administrativos:
não respondem, não enviam sugestões, não recebem ajustes nem medalhas. Isso
elimina na origem o risco de quem avalia pontuar a si mesmo.

Resta um caso legado: quem participou e depois foi promovido. As respostas e
sugestões que essa pessoa enviou como participante ficam gravadas, mas não
podem ser avaliadas nem gerar pontos enquanto ela tiver perfil de gestão.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.erros import SemPermissao
from app.models import (
    AtitudeEstacao,
    LancamentoPonto,
    PerfilUsuario,
    Resposta,
    Sugestao,
    TipoQuestao,
)
from app.services.avaliacao import garantir_que_nao_decide_sobre_si_mesmo
from tests.test_respostas import adicionar_questao, estacao_de, publicar

TEXTO_SUGESTAO = (
    "Padronizar a conferência de etiquetas na entrada do material, com uma lista "
    "de verificação simples afixada na bancada."
)
TEXTO_RESPOSTA = "Eu revisaria o registro antes de liberar o lote para o próximo setor."


def preparar(client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar):
    """Campanha publicada com uma estação de melhorias e uma pergunta aberta."""
    gestor = criar_usuario(matricula="SGQ001", nome="Gestor SGQ", perfil=PerfilUsuario.SGQ)
    admin = criar_usuario(matricula="ADM001", nome="Administração", perfil=PerfilUsuario.ADMIN)
    colaborador = criar_usuario(matricula="000123", nome="Ana Souza")

    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    estacao.atitude = AtitudeEstacao.MELHORAR
    db.commit()

    descritiva = adicionar_questao(
        db,
        campanha.id,
        estacao.id,
        tipo=TipoQuestao.DESCRITIVA,
        pontos="40.00",
        titulo="Conte um caso",
    )
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha, descritiva, {"gestor": gestor, "admin": admin, "colaborador": colaborador}


def enviar_sugestao(client: TestClient, cabecalho: dict):
    return client.post(
        "/api/v1/jornada/sugestoes",
        headers=cabecalho,
        json={"descricao": TEXTO_SUGESTAO, "beneficios": ["EVITAR_ERROS"]},
    )


def responder_descritiva(client: TestClient, questao_id: int, cabecalho: dict):
    return client.post(
        f"/api/v1/jornada/questoes/{questao_id}/responder",
        headers=cabecalho,
        json={"conteudo": {"texto": TEXTO_RESPOSTA}},
    )


def pontos_de(db: Session, campanha_id: int, usuario_id: int) -> Decimal:
    db.expire_all()
    return sum(
        (
            item.pontos
            for item in db.query(LancamentoPonto).filter_by(
                campanha_id=campanha_id, usuario_id=usuario_id
            )
        ),
        Decimal("0.00"),
    )


def promover(client: TestClient, autenticar, usuario_id: int, perfil: str = "SGQ") -> None:
    resposta = client.put(
        f"/api/v1/usuarios/{usuario_id}/perfil",
        headers=autenticar("ADM001"),
        json={"perfil": perfil},
    )
    assert resposta.status_code == 200, resposta.text


# --------------------------------------------------------------------------
# Gestão não participa
# --------------------------------------------------------------------------
@pytest.mark.parametrize("matricula", ["SGQ001", "ADM001"])
def test_gestao_nao_envia_sugestao_nem_responde(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar, matricula
) -> None:
    _, descritiva, _ = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar(matricula)

    assert enviar_sugestao(client, cabecalho).status_code == 403
    assert responder_descritiva(client, descritiva.id, cabecalho).status_code == 403
    assert db.query(Sugestao).count() == 0
    assert db.query(Resposta).count() == 0


@pytest.mark.parametrize(("autor", "alvo"), [("SGQ001", "gestor"), ("SGQ001", "admin"), ("ADM001", "admin")])
def test_ajuste_para_perfil_de_gestao_e_recusado(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar, autor, alvo
) -> None:
    """Nem para si mesmo, nem para outro perfil de gestão — positivo ou negativo."""
    campanha, _, pessoas = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    for pontos in ("50.00", "-5.00"):
        resposta = client.post(
            f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
            headers=autenticar(autor),
            json={
                "usuario_id": pessoas[alvo].id,
                "pontos": pontos,
                "motivo": "Correção de pontuação.",
            },
        )
        assert resposta.status_code == 409, resposta.text

    assert pontos_de(db, campanha.id, pessoas[alvo].id) == Decimal("0.00")


def test_gestor_avalia_os_participantes(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, pessoas = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao = enviar_sugestao(client, autenticar("000123"))
    assert sugestao.status_code == 201

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao.json()['id']}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "70.00", "status": "AVALIADA", "justificativa": "Viável."},
    )

    assert resposta.status_code == 200, resposta.text
    assert pontos_de(db, campanha.id, pessoas["colaborador"].id) == Decimal("70.00")


def test_gestor_lanca_ajuste_para_participante(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, pessoas = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=autenticar("SGQ001"),
        json={
            "usuario_id": pessoas["colaborador"].id,
            "pontos": "10.00",
            "motivo": "Correção de pontuação.",
        },
    )

    assert resposta.status_code == 200, resposta.text
    assert pontos_de(db, campanha.id, pessoas["colaborador"].id) == Decimal("10.00")


# --------------------------------------------------------------------------
# Participante promovido depois de participar
# --------------------------------------------------------------------------
def test_resposta_de_quem_foi_promovido_nao_e_avaliada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, descritiva, pessoas = preparar(
        client, db, criar_usuario, criar_campanha, autenticar
    )
    assert responder_descritiva(client, descritiva.id, autenticar("000123")).status_code == 201
    resposta_id = db.query(Resposta).filter_by(usuario_id=pessoas["colaborador"].id).one().id

    promover(client, autenticar, pessoas["colaborador"].id)

    # Some da fila de avaliação e da prontidão para homologar...
    fila = client.get(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/pendentes", headers=autenticar("SGQ001")
    ).json()
    assert fila == []

    # ...e, chamada diretamente, a avaliação é recusada sem gerar pontos.
    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "40.00", "feedback": "Ótimo."},
    )
    assert resposta.status_code == 409
    assert pontos_de(db, campanha.id, pessoas["colaborador"].id) == Decimal("0.00")


def test_sugestao_de_quem_foi_promovido_nao_e_avaliada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, pessoas = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    sugestao = enviar_sugestao(client, autenticar("000123"))
    assert sugestao.status_code == 201

    promover(client, autenticar, pessoas["colaborador"].id)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao.json()['id']}/avaliar",
        headers=autenticar("ADM001"),
        json={"nota": "90.00", "status": "SELECIONADA", "justificativa": "Boa ideia."},
    )

    # 404: a gestão só enxerga ideias de participantes (``sugestoes.obter``),
    # o mesmo filtro que esconde as ideias do gestor no modo colaborador. A
    # barreira de serviço (409) continua por baixo, em ``avaliar``.
    assert resposta.status_code == 404
    assert pontos_de(db, campanha.id, pessoas["colaborador"].id) == Decimal("0.00")


def test_barreira_de_causa_propria_continua_no_servico(criar_usuario) -> None:
    """Defesa extra: mesmo que um perfil de gestão chegasse a ter uma resposta."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)

    with pytest.raises(SemPermissao):
        garantir_que_nao_decide_sobre_si_mesmo(gestor, gestor.id, "avaliar esta resposta")
