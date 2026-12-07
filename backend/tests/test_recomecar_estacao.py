"""Recomeçar a estação de um participante (pedido de 07/12/2026).

Já aconteceu duas vezes de alguém clicar sem querer e perder a estação, que é
de partida única. Só o Superadmin pode devolver a estação, com motivo, e a
tentativa anterior fica inteira no Histórico Administrativo.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import AtitudeEstacao, Campanha, PerfilUsuario, Usuario
from app.models.campanha import DesafioDiario
from app.models.enums import TipoNotificacao
from app.models.gamificacao import ConquistaUsuario, Notificacao
from app.models.partida import Partida
from app.models.pontuacao import LancamentoPonto
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.usuario import LogAuditoria
from app.services.conteudo_sdq26 import ler
from tests.test_partidas import comecar, preparar
from tests.test_partidas_jogo import centros, jogar
from tests.test_partidas_jogo import comecar as comecar_jogo
from tests.test_partidas_jogo import estacao as estacao_jogo
from tests.test_partidas_jogo import preparar as preparar_jogos
from tests.test_respostas import estacao_de, id_correta


def cenario(client, criar_usuario, criar_campanha, autenticar, db):
    """Ana respondeu certo a única pergunta da estação 1; há um Superadmin."""
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha, [questao] = preparar(client, criar_usuario, criar_campanha, autenticar, db)
    ana = db.query(Usuario).filter_by(matricula="0123").one()
    estacao = estacao_de(db, campanha.id)
    envio = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    assert envio.status_code == 201, envio.text
    return campanha, questao, ana, estacao


def url(campanha: Campanha, usuario: Usuario, sufixo: str = "") -> str:
    return f"/api/v1/campanhas/{campanha.id}/participantes/{usuario.id}/estacoes{sufixo}"


def recomecar(client, campanha, usuario, estacao, cabecalho, motivo="Clicou sem querer."):
    return client.post(
        url(campanha, usuario, f"/{estacao.id}/recomecar"),
        headers=cabecalho,
        json={"motivo": motivo},
    )


def test_superadmin_recomeca_e_a_pessoa_joga_de_novo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, questao, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)
    assert db.query(LancamentoPonto).filter_by(usuario_id=ana.id).count() == 1
    # O aviso de medalha leva a Minha Gamificação (/conquistas dava 404).
    avisos_medalha = db.query(Notificacao).filter_by(
        usuario_id=ana.id, tipo=TipoNotificacao.MEDALHA_CONQUISTADA
    )
    assert avisos_medalha.count() > 0
    assert {item.link for item in avisos_medalha} == {"/gamificacao"}
    carimbos_antes = db.query(ConquistaUsuario).filter_by(usuario_id=ana.id).count()

    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"))

    assert resposta.status_code == 200, resposta.text
    db.expire_all()
    assert db.query(Resposta).filter_by(usuario_id=ana.id).count() == 0
    assert db.query(Partida).filter_by(usuario_id=ana.id).count() == 0
    assert db.query(ProgressoEstacao).filter_by(usuario_id=ana.id).count() == 0
    assert db.query(LancamentoPonto).filter_by(usuario_id=ana.id).count() == 0
    # As medalhas que dependiam da estação saem junto (voltam ao concluir).
    assert carimbos_antes > 0
    assert db.query(ConquistaUsuario).filter_by(usuario_id=ana.id).count() == 0

    # A tentativa anterior fica no Histórico Administrativo, com o motivo.
    log = db.query(LogAuditoria).filter_by(acao="ESTACAO_RECOMECADA").one()
    assert log.dados_novos == {"motivo": "Clicou sem querer."}
    assert log.dados_anteriores["participante"] == "0123"
    assert len(log.dados_anteriores["respostas"]) == 1
    assert log.dados_anteriores["partida"]["iniciada_em"]
    assert log.dados_anteriores["pontos_retirados"] != "0.00"
    # O gabarito do jogo (estado da partida) não vai para o histórico.
    assert "estado" not in log.dados_anteriores["partida"]

    # A pessoa recebe o aviso e joga de novo, do zero, valendo pontos.
    aviso = db.query(Notificacao).filter_by(usuario_id=ana.id).order_by(Notificacao.id.desc())
    assert aviso.first().link == f"/jornada/estacoes/{estacao.id}"
    cabecalho = autenticar("0123")
    tela = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).json()
    assert tela["partida"] is None
    assert comecar(client, estacao.id, cabecalho).status_code == 200
    de_novo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    assert de_novo.status_code == 201, de_novo.text
    assert db.query(LancamentoPonto).filter_by(usuario_id=ana.id).count() == 1
    db.expire_all()
    assert db.query(ConquistaUsuario).filter_by(usuario_id=ana.id).count() == carimbos_antes


def test_recomecar_partida_abandonada_sem_resposta(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """O caso real: começou, saiu, e a estação ficou perdida sem resposta."""
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db)
    ana = db.query(Usuario).filter_by(matricula="0123").one()
    estacao = estacao_de(db, campanha.id)
    comecar(client, estacao.id, autenticar("0123"))

    [linha] = client.get(url(campanha, ana), headers=autenticar("ADM001")).json()
    assert linha["iniciada_em"] is not None
    assert linha["respostas"] == 0
    assert linha["pode_recomecar"] is True

    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"))

    assert resposta.status_code == 200, resposta.text
    assert db.query(Partida).count() == 0


def test_lista_diz_quando_nao_ha_o_que_recomecar(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha, _ = preparar(client, criar_usuario, criar_campanha, autenticar, db)
    ana = db.query(Usuario).filter_by(matricula="0123").one()
    estacao = estacao_de(db, campanha.id)

    [linha] = client.get(url(campanha, ana), headers=autenticar("ADM001")).json()
    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"))

    assert linha["pode_recomecar"] is False
    assert "não começou" in linha["bloqueio"]
    assert resposta.status_code == 409


def test_participante_nao_recomeca(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)
    cabecalho = autenticar("0123")

    assert client.get(url(campanha, ana), headers=cabecalho).status_code == 403
    assert recomecar(client, campanha, ana, estacao, cabecalho).status_code == 403
    assert db.query(Resposta).count() == 1
    assert db.query(LogAuditoria).filter_by(acao="ESTACAO_RECOMECADA").count() == 0


def test_gestor_tambem_recomeca(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Pedido de 07/12/2026: o Gestor da Qualidade também recomeça."""
    campanha, _, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)
    gestor = autenticar("SGQ001")

    [linha] = client.get(url(campanha, ana), headers=gestor).json()
    resposta = recomecar(client, campanha, ana, estacao, gestor)

    assert linha["pode_recomecar"] is True
    assert resposta.status_code == 200, resposta.text
    assert db.query(Resposta).count() == 0
    log = db.query(LogAuditoria).filter_by(acao="ESTACAO_RECOMECADA").one()
    assert log.usuario_id == db.query(Usuario).filter_by(matricula="SGQ001").one().id


def test_exige_motivo(client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session) -> None:
    campanha, _, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)

    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"), motivo="  ")

    assert resposta.status_code == 422
    assert db.query(Resposta).count() == 1


def test_nao_recomeca_depois_da_homologacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)
    db.query(Campanha).filter_by(id=campanha.id).update({"homologada_em": agora_utc()})
    db.commit()

    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"))

    assert resposta.status_code == 409
    assert "homologado" in resposta.json()["detail"]
    assert db.query(Resposta).count() == 1


def test_nao_recomeca_estacao_com_prazo_encerrado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Sem prazo a pessoa não jogaria de novo: apagar só tiraria os pontos."""
    campanha, _, ana, estacao = cenario(client, criar_usuario, criar_campanha, autenticar, db)
    db.query(DesafioDiario).filter_by(estacao_id=estacao.id).update(
        {"encerrar_em": agora_utc() - timedelta(minutes=1)}
    )
    db.commit()

    [linha] = client.get(url(campanha, ana), headers=autenticar("ADM001")).json()
    resposta = recomecar(client, campanha, ana, estacao, autenticar("ADM001"))

    assert linha["pode_recomecar"] is False
    assert "prazo" in linha["bloqueio"]
    assert resposta.status_code == 409
    assert db.query(Resposta).count() == 1


def test_estacao_de_outra_campanha_nao_e_encontrada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ana, _ = cenario(client, criar_usuario, criar_campanha, autenticar, db)

    resposta = client.post(
        url(campanha, ana, "/999999/recomecar"),
        headers=autenticar("ADM001"),
        json={"motivo": "Clicou sem querer."},
    )

    assert resposta.status_code == 404


# --------------------------------------------------------------------------
# Olhar de Qualidade: recomeçar oferece a outra cena (pedido de 07/12/2026)
# --------------------------------------------------------------------------
def cenas_da_tela(resposta) -> dict[str, bool]:
    return {cena["codigo"]: cena["bloqueada"] for cena in resposta.json()["jogo"]["cenas"]}


def test_olhar_recomecado_oferece_so_a_outra_cena(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha = preparar_jogos(client, db, criar_usuario, criar_campanha, autenticar)
    ana = db.query(Usuario).filter_by(matricula="0123").one()
    perceber = estacao_jogo(db, campanha, AtitudeEstacao.PERCEBER)
    fabrica, outra = [cena["codigo"] for cena in ler("perceber")["cenas"]]
    cabecalho = autenticar("0123")
    admin = autenticar("ADM001")

    primeira = comecar_jogo(client, perceber.id, cabecalho)
    assert cenas_da_tela(primeira) == {fabrica: False, outra: False}
    jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena=fabrica)
    x, y = centros(fabrica)[0]
    jogar(client, perceber.id, cabecalho, tipo="clique", x=x, y=y)

    assert recomecar(client, campanha, ana, perceber, admin).status_code == 200

    # A cena jogada fica bloqueada: na tela e no servidor.
    nova = comecar_jogo(client, perceber.id, cabecalho)
    assert cenas_da_tela(nova) == {fabrica: True, outra: False}
    recusada = jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena=fabrica)
    assert recusada.status_code == 409
    assert "outra" in recusada.json()["detail"]
    aceita = jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena=outra)
    assert aceita.status_code == 200, aceita.text

    # Recomeçou de novo, depois de jogar as duas: fica bloqueada só a última.
    assert recomecar(client, campanha, ana, perceber, admin).status_code == 200
    terceira = comecar_jogo(client, perceber.id, cabecalho)
    assert cenas_da_tela(terceira) == {fabrica: False, outra: True}


def test_olhar_recomecado_sem_cena_escolhida_libera_as_duas(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha = preparar_jogos(client, db, criar_usuario, criar_campanha, autenticar)
    ana = db.query(Usuario).filter_by(matricula="0123").one()
    perceber = estacao_jogo(db, campanha, AtitudeEstacao.PERCEBER)
    cabecalho = autenticar("0123")
    comecar_jogo(client, perceber.id, cabecalho)

    assert recomecar(client, campanha, ana, perceber, autenticar("ADM001")).status_code == 200

    nova = comecar_jogo(client, perceber.id, cabecalho)
    assert not any(cenas_da_tela(nova).values())
