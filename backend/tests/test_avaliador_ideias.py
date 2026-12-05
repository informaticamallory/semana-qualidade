"""Avaliador de ideias: participante que também dá nota na Ideia que Vale.

Pedido do cliente (04/12/2026): a pessoa participa da jornada e do ranking e,
sem ser gestora, avalia as ideias. Regras combinadas: só a partir do dia
seguinte ao prazo das ideias, nunca a própria ideia, e escolher as melhores
continua com a gestão.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import hoje_local
from app.models import Campanha, LogAuditoria, PerfilUsuario, Sugestao, Usuario
from app.services import campanhas
from tests.test_sugestoes import enviar, preparar

AVALIADOR = "0456"


def cenario(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    autenticar,
    *,
    prazo_passou: bool = True,
    avaliador_envia: bool = False,
):
    """Campanha com uma ideia da Ana (0123) e um avaliador inscrito (0456).

    As ideias são enviadas antes de o prazo ser fechado; com ``prazo_passou``
    o prazo fica em ontem, senão em hoje (ainda aberto).
    """
    avaliador = criar_usuario(matricula=AVALIADOR, nome="João Pereira")
    campanha, participante, _ = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, dias_atraso=1
    )
    db.query(Usuario).filter_by(id=avaliador.id).update({"avalia_ideias": True})
    db.commit()

    ideia_ana = enviar(client, autenticar("0123")).json()["id"]
    ideia_avaliador = (
        enviar(client, autenticar(AVALIADOR)).json()["id"] if avaliador_envia else None
    )

    prazo = hoje_local() - timedelta(days=1) if prazo_passou else hoje_local()
    db.query(Campanha).filter_by(id=campanha.id).update({"sugestoes_ate": prazo})
    db.commit()
    return campanha, avaliador, ideia_ana, ideia_avaliador


def url(campanha: Campanha, sufixo: str = "") -> str:
    return f"/api/v1/campanhas/{campanha.id}/sugestoes{sufixo}"


def nota(valor: str = "80", **extras) -> dict:
    corpo = {"nota": valor, "justificativa": "Boa ideia.", "status": "AVALIADA", "destaque": False}
    corpo.update(extras)
    return corpo


# --------------------------------------------------------------------------
# Marcação pelo Superadmin
# --------------------------------------------------------------------------
def test_superadmin_liga_e_desliga_o_avaliador(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    pessoa = criar_usuario(matricula="0456", nome="João Pereira")
    admin = autenticar("ADM001")

    ligado = client.put(
        f"/api/v1/usuarios/{pessoa.id}/avaliador-ideias", headers=admin, json={"ativo": True}
    )
    desligado = client.put(
        f"/api/v1/usuarios/{pessoa.id}/avaliador-ideias", headers=admin, json={"ativo": False}
    )

    assert ligado.status_code == 200, ligado.text
    assert ligado.json()["avalia_ideias"] is True
    assert ligado.json()["perfil"] == "COLABORADOR"
    assert "AVALIAR_IDEIAS" in ligado.json()["permissoes"]
    assert "PARTICIPAR_JORNADA" in ligado.json()["permissoes"]
    assert desligado.json()["avalia_ideias"] is False
    assert "AVALIAR_IDEIAS" not in desligado.json()["permissoes"]
    acoes = [item.acao for item in db.query(LogAuditoria).order_by(LogAuditoria.id)]
    assert acoes[-2:] == ["AVALIADOR_IDEIAS_LIGADO", "AVALIADOR_IDEIAS_DESLIGADO"]


def test_so_o_superadmin_marca_e_so_participantes(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    pessoa = criar_usuario(matricula="0456")
    outro_gestor = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)

    pelo_gestor = client.put(
        f"/api/v1/usuarios/{pessoa.id}/avaliador-ideias",
        headers=autenticar("SGQ001"),
        json={"ativo": True},
    )
    num_gestor = client.put(
        f"/api/v1/usuarios/{outro_gestor.id}/avaliador-ideias",
        headers=autenticar("ADM001"),
        json={"ativo": True},
    )

    assert pelo_gestor.status_code == 403
    assert num_gestor.status_code == 409


def test_trocar_o_perfil_desliga_a_marcacao(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    pessoa = criar_usuario(matricula="0456")
    db.query(Usuario).filter_by(id=pessoa.id).update({"avalia_ideias": True})
    db.commit()
    admin = autenticar("ADM001")

    client.put(f"/api/v1/usuarios/{pessoa.id}/perfil", headers=admin, json={"perfil": "SGQ"})
    rebaixado = client.put(
        f"/api/v1/usuarios/{pessoa.id}/perfil", headers=admin, json={"perfil": "COLABORADOR"}
    )

    assert rebaixado.status_code == 200, rebaixado.text
    assert rebaixado.json()["avalia_ideias"] is False


def test_gestor_rebaixado_direto_para_avaliador(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    """Na tela "Avaliador de ideias" é um perfil: da gestão vai numa chamada só."""
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    gestor = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    admin = autenticar("ADM001")

    resposta = client.put(
        f"/api/v1/usuarios/{gestor.id}/perfil",
        headers=admin,
        json={"perfil": "COLABORADOR", "avalia_ideias": True},
    )

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["perfil"] == "COLABORADOR"
    assert resposta.json()["avalia_ideias"] is True
    assert "AVALIAR_IDEIAS" in resposta.json()["permissoes"]
    log = db.query(LogAuditoria).order_by(LogAuditoria.id.desc()).first()
    assert log.acao == "USUARIO_REBAIXADO"
    assert log.descricao.endswith("Gestor da Qualidade → Avaliador de ideias.")
    assert log.dados_novos["avalia_ideias"] is True


def test_gestao_nao_recebe_a_marcacao_pela_troca_de_perfil(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    pessoa = criar_usuario(matricula="0456")

    resposta = client.put(
        f"/api/v1/usuarios/{pessoa.id}/perfil",
        headers=autenticar("ADM001"),
        json={"perfil": "SGQ", "avalia_ideias": True},
    )

    assert resposta.status_code == 409
    db.refresh(pessoa)
    assert pessoa.perfil is PerfilUsuario.COLABORADOR


def test_lista_filtra_avaliadores(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    avaliador = criar_usuario(matricula="0456", nome="João Pereira")
    criar_usuario(matricula="0123", nome="Ana Souza")
    db.query(Usuario).filter_by(id=avaliador.id).update({"avalia_ideias": True})
    db.commit()
    admin = autenticar("ADM001")

    def matriculas(avalia: str) -> list[str]:
        resposta = client.get(
            "/api/v1/usuarios",
            headers=admin,
            params={"perfil": "COLABORADOR", "avalia_ideias": avalia},
        )
        return [item["matricula"] for item in resposta.json()["itens"]]

    assert matriculas("true") == ["0456"]
    assert matriculas("false") == ["0123"]


# --------------------------------------------------------------------------
# Quando abre
# --------------------------------------------------------------------------
def test_antes_do_fim_do_prazo_o_avaliador_nao_le_as_ideias(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Enquanto dá para enviar ideia, ele concorre e não lê as dos colegas."""
    campanha, _, ideia, _ = cenario(
        client, db, criar_usuario, criar_campanha, autenticar, prazo_passou=False
    )
    cabecalho = autenticar(AVALIADOR)

    situacao = client.get("/api/v1/jornada/sugestoes/avaliacao", headers=cabecalho).json()
    lista = client.get(url(campanha), headers=cabecalho)
    avaliar = client.post(url(campanha, f"/{ideia}/avaliar"), headers=cabecalho, json=nota())

    amanha = hoje_local() + timedelta(days=1)
    assert situacao == {
        "campanha_id": campanha.id,
        "campanha": campanha.nome,
        "aberta": False,
        "abre_em": amanha.isoformat(),
    }
    assert lista.status_code == 403
    assert f"abre em {amanha:%d/%m/%Y}" in lista.json()["detail"]
    assert avaliar.status_code == 403
    assert db.get(Sugestao, ideia).avaliado_em is None


def test_depois_do_prazo_o_avaliador_da_a_nota(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, avaliador, ideia, _ = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar(AVALIADOR)

    situacao = client.get("/api/v1/jornada/sugestoes/avaliacao", headers=cabecalho).json()
    lista = client.get(url(campanha), headers=cabecalho)
    resumo = client.get(url(campanha, "/resumo"), headers=cabecalho)
    resultado = client.post(url(campanha, f"/{ideia}/avaliar"), headers=cabecalho, json=nota())

    assert situacao["aberta"] is True
    assert lista.status_code == 200
    assert [item["id"] for item in lista.json()] == [ideia]
    assert resumo.status_code == 200
    assert resultado.status_code == 200, resultado.text
    assert resultado.json()["nota_original"] == "80.00"
    detalhe = client.get(url(campanha, f"/{ideia}"), headers=autenticar("SGQ001")).json()
    assert detalhe["avaliacao_vigente"]["avaliador"]["id"] == avaliador.id


# --------------------------------------------------------------------------
# O que ele não faz
# --------------------------------------------------------------------------
def test_avaliador_nao_avalia_a_propria_ideia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, _, propria = cenario(
        client, db, criar_usuario, criar_campanha, autenticar, avaliador_envia=True
    )

    resposta = client.post(
        url(campanha, f"/{propria}/avaliar"), headers=autenticar(AVALIADOR), json=nota()
    )

    assert resposta.status_code == 403
    assert db.get(Sugestao, propria).avaliado_em is None
    # A gestão avalia a ideia dele normalmente.
    pela_gestao = client.post(
        url(campanha, f"/{propria}/avaliar"), headers=autenticar("SGQ001"), json=nota()
    )
    assert pela_gestao.status_code == 200, pela_gestao.text


def test_avaliador_nao_escolhe_as_melhores_nem_muda_a_situacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ideia, _ = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar(AVALIADOR)

    com_destaque = client.post(
        url(campanha, f"/{ideia}/avaliar"),
        headers=cabecalho,
        json=nota(status="SELECIONADA", destaque=True),
    )
    escolher = client.post(url(campanha, f"/{ideia}/destaque"), headers=cabecalho)
    situacao = client.patch(
        url(campanha, f"/{ideia}/status"), headers=cabecalho, json={"status": "IMPLEMENTADA"}
    )

    assert com_destaque.status_code == 200, com_destaque.text
    sugestao = db.get(Sugestao, ideia)
    db.refresh(sugestao)
    assert sugestao.destaque is False
    assert sugestao.status.value == "AVALIADA"
    assert escolher.status_code == 403
    assert situacao.status_code == 403


def test_avaliador_nao_ve_a_observacao_interna_e_nao_a_apaga(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ideia, _ = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    gestor = autenticar("SGQ001")
    client.post(
        url(campanha, f"/{ideia}/avaliar"),
        headers=gestor,
        json=nota("70", observacao_interna="Conferir custo com a manutenção."),
    )
    cabecalho = autenticar(AVALIADOR)

    vista = client.get(url(campanha), headers=cabecalho).json()[0]
    historico = client.get(url(campanha, f"/{ideia}/historico"), headers=cabecalho).json()
    revisao = client.post(
        url(campanha, f"/{ideia}/avaliar"),
        headers=cabecalho,
        json=nota("90", observacao_interna="", motivo_revisao="Reli com a equipe."),
    )

    assert vista["avaliacao_vigente"]["observacao_interna"] is None
    assert all(item["observacao_interna"] is None for item in historico)
    assert revisao.status_code == 200, revisao.text
    pela_gestao = client.get(url(campanha, f"/{ideia}"), headers=gestor).json()
    assert pela_gestao["nota_original"] == "90.00"
    assert (
        pela_gestao["avaliacao_vigente"]["observacao_interna"]
        == "Conferir custo com a manutenção."
    )


def test_participante_sem_marcacao_nao_avalia(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, _, ideia, _ = cenario(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("0123")

    assert client.get("/api/v1/jornada/sugestoes/avaliacao", headers=cabecalho).status_code == 403
    assert client.get(url(campanha), headers=cabecalho).status_code == 403
    avaliar = client.post(url(campanha, f"/{ideia}/avaliar"), headers=cabecalho, json=nota())
    assert avaliar.status_code == 403


def test_avaliador_continua_participante(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """A marcação não tira ninguém da jornada, do ranking nem da premiação."""
    campanha, avaliador, _, _ = cenario(client, db, criar_usuario, criar_campanha, autenticar)

    ids = set(db.scalars(campanhas.ids_participantes(campanha.id)))
    pontuacao = client.get("/api/v1/jornada/pontuacao", headers=autenticar(AVALIADOR))

    assert avaliador.id in ids
    assert pontuacao.status_code == 200
