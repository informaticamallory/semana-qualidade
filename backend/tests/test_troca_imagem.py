"""Trocar a imagem de "Encontre os erros" (seções 10.2 e 19.1).

Sem respostas, a imagem é trocada na própria pergunta. Com respostas, a troca
cria uma versão nova — como qualquer alteração estrutural —, porque os cliques
já enviados são coordenadas sobre a imagem antiga.

A versão nova nasce em rascunho e sem pontos marcados: as marcações antigas
pertencem a outra foto. A versão respondida continua no ar até a nova ser
publicada, para que ninguém percorra a estação sem essa pergunta.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.armazenamento import caminho_absoluto
from app.models import PerfilUsuario, Questao, RegiaoInterativa, Resposta
from tests.test_questoes import criar_questao, imagem_png, primeira_estacao, registrar_resposta


def preparar(client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar):
    """Pergunta de imagem publicada, com dois pontos marcados."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ENCONTRE_ERROS",
        pontuacao_maxima="70.00",
        alternativas=None,
        regioes=[
            {"x": "0.3", "y": "0.4", "rotulo": "Documento desatualizado"},
            {"x": "0.7", "y": "0.2", "rotulo": "Produto sem identificação"},
        ],
    )
    enviar_imagem(client, cabecalho, campanha.id, questao["id"])
    publicada = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/publicar", headers=cabecalho
    )
    assert publicada.status_code == 200, publicada.text
    return campanha, publicada.json(), cabecalho


def enviar_imagem(client, cabecalho, campanha_id, questao_id, dados: bytes | None = None):
    return client.put(
        f"/api/v1/campanhas/{campanha_id}/questoes/{questao_id}/imagem",
        headers=cabecalho,
        files={"arquivo": ("foto.png", dados or imagem_png(), "image/png")},
    )


def arquivo_de(db: Session, questao_id: int):
    db.expire_all()
    return caminho_absoluto(db.get(Questao, questao_id).imagem_path)


def responder(db: Session, criar_usuario, campanha, questao) -> None:
    participante = criar_usuario(matricula="000123")
    registrar_resposta(db, campanha.id, participante.id, questao)


# --------------------------------------------------------------------------
# Sem respostas: troca na própria pergunta
# --------------------------------------------------------------------------
def test_sem_respostas_troca_na_propria_pergunta(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    antigo = arquivo_de(db, questao["id"])

    resposta = enviar_imagem(client, cabecalho, campanha.id, questao["id"])

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["id"] == questao["id"]
    assert resposta.json()["versao"] == 1
    assert not antigo.exists()  # ninguém mais usava a imagem antiga


# --------------------------------------------------------------------------
# Com respostas: nova versão
# --------------------------------------------------------------------------
def test_com_respostas_a_troca_cria_nova_versao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)

    resposta = enviar_imagem(client, cabecalho, campanha.id, questao["id"])

    assert resposta.status_code == 200, resposta.text
    nova = resposta.json()
    assert nova["id"] != questao["id"]
    assert nova["versao"] == 2
    assert nova["status"] == "RASCUNHO"
    # As marcações antigas eram de outra foto: a versão nova começa sem pontos.
    assert nova["regioes"] == []
    assert nova["pronta"] is False


def test_versao_respondida_fica_intacta_e_no_ar(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)
    imagem_original = arquivo_de(db, questao["id"])

    enviar_imagem(client, cabecalho, campanha.id, questao["id"])

    db.expire_all()
    original = db.get(Questao, questao["id"])
    assert original.status.value == "PUBLICADA"
    assert caminho_absoluto(original.imagem_path) == imagem_original
    assert imagem_original.is_file()
    assert db.query(RegiaoInterativa).filter_by(questao_id=original.id).count() == 2
    assert db.query(Resposta).filter_by(questao_id=original.id).count() == 1


def test_imagem_nova_e_da_versao_nova(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)

    nova = enviar_imagem(client, cabecalho, campanha.id, questao["id"]).json()

    assert arquivo_de(db, nova["id"]) != arquivo_de(db, questao["id"])
    assert arquivo_de(db, nova["id"]).is_file()


def test_publicar_a_versao_nova_arquiva_a_anterior(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)
    nova = enviar_imagem(client, cabecalho, campanha.id, questao["id"]).json()

    marcada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{nova['id']}",
        headers=cabecalho,
        json={"regioes": [{"x": "0.5", "y": "0.5", "rotulo": "Item fora do lugar"}]},
    )
    assert marcada.status_code == 200, marcada.text
    publicada = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{nova['id']}/publicar", headers=cabecalho
    )

    assert publicada.status_code == 200, publicada.text
    db.expire_all()
    assert db.get(Questao, questao["id"]).status.value == "ARQUIVADA"
    assert db.get(Questao, nova["id"]).status.value == "PUBLICADA"


def test_versao_nova_sem_pontos_nao_publica(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """E, como não publica, a anterior segue no ar."""
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)
    nova = enviar_imagem(client, cabecalho, campanha.id, questao["id"]).json()

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{nova['id']}/publicar", headers=cabecalho
    )

    assert resposta.status_code == 409
    db.expire_all()
    assert db.get(Questao, questao["id"]).status.value == "PUBLICADA"


def test_arquivo_invalido_nao_deixa_versao_orfa(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    responder(db, criar_usuario, campanha, questao)

    resposta = enviar_imagem(client, cabecalho, campanha.id, questao["id"], dados=b"nao e imagem")

    assert resposta.status_code in (400, 409, 422)
    db.expire_all()
    assert db.query(Questao).count() == 1
    assert db.get(Questao, questao["id"]).status.value == "PUBLICADA"


# --------------------------------------------------------------------------
# Imagem compartilhada entre perguntas
# --------------------------------------------------------------------------
def test_trocar_imagem_da_copia_nao_apaga_a_do_original(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Duplicar compartilha o arquivo; trocar o da cópia não pode apagá-lo."""
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    imagem_original = arquivo_de(db, questao["id"])
    copia = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/duplicar", headers=cabecalho
    ).json()

    enviar_imagem(client, cabecalho, campanha.id, copia["id"])

    assert imagem_original.is_file()
    assert arquivo_de(db, questao["id"]) == imagem_original


def test_remover_imagem_da_copia_nao_apaga_a_do_original(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    imagem_original = arquivo_de(db, questao["id"])
    copia = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/duplicar", headers=cabecalho
    ).json()

    client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{copia['id']}/imagem", headers=cabecalho
    )

    assert imagem_original.is_file()


def test_excluir_a_copia_nao_apaga_a_imagem_do_original(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    imagem_original = arquivo_de(db, questao["id"])
    copia = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/duplicar", headers=cabecalho
    ).json()

    excluida = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{copia['id']}", headers=cabecalho
    )

    assert excluida.status_code == 200, excluida.text
    assert imagem_original.is_file()
