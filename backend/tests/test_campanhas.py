"""Gestão de campanhas: escopo por gestor, publicação e calendário."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import hoje_local
from app.models import (
    Campanha,
    CampanhaGestor,
    Inscricao,
    Passaporte,
    PerfilUsuario,
    StatusCampanha,
)


def _corpo_campanha(**ajustes) -> dict:
    inicio = hoje_local()
    corpo = {
        "nome": "Semana da Qualidade 2026",
        "data_inicio": inicio.isoformat(),
        "data_fim": (inicio + timedelta(days=5)).isoformat(),
        "tema": "Qualidade: impulsionando o desempenho",
        "hashtag": "#SDQ26",
    }
    corpo.update(ajustes)
    return corpo


# --------------------------------------------------------------------------
# Criação e escopo
# --------------------------------------------------------------------------
def test_criar_campanha_vincula_o_autor_como_responsavel(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    """Seção 3.2: quem cria a campanha já nasce responsável por ela."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    cabecalho = autenticar("SGQ001")

    resposta = client.post("/api/v1/campanhas", headers=cabecalho, json=_corpo_campanha())

    assert resposta.status_code == 201
    assert resposta.json()["status"] == "RASCUNHO"

    vinculo = (
        db.query(CampanhaGestor)
        .filter_by(campanha_id=resposta.json()["id"], usuario_id=gestor.id)
        .one()
    )
    assert vinculo.responsavel is True


def test_colaborador_nao_cria_campanha(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="000123")
    cabecalho = autenticar("000123")

    assert (
        client.post("/api/v1/campanhas", headers=cabecalho, json=_corpo_campanha()).status_code
        == 403
    )


def test_gestor_enxerga_todas_as_campanhas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """O gestor da qualidade administra todas as campanhas, não só as que criou."""
    primeiro = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    segundo = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    criar_campanha(primeiro, nome="Campanha do primeiro")
    criar_campanha(segundo, nome="Campanha do segundo")

    lista = client.get("/api/v1/campanhas", headers=autenticar("SGQ001")).json()

    assert lista["total"] == 2
    assert {item["nome"] for item in lista["itens"]} == {
        "Campanha do primeiro",
        "Campanha do segundo",
    }


def test_gestor_abre_e_altera_campanha_criada_por_outro(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(dono)
    cabecalho = autenticar("SGQ002")

    assert client.get(f"/api/v1/campanhas/{campanha.id}", headers=cabecalho).status_code == 200
    resposta = client.patch(
        f"/api/v1/campanhas/{campanha.id}", headers=cabecalho, json={"nome": "Renomeada"}
    )
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Renomeada"


def test_colaborador_nao_abre_nem_lista_campanhas_na_gestao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(dono)
    cabecalho = autenticar("000123")

    assert client.get("/api/v1/campanhas", headers=cabecalho).status_code == 403
    assert client.get(f"/api/v1/campanhas/{campanha.id}", headers=cabecalho).status_code == 403


def test_administrador_enxerga_todas_as_campanhas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_campanha(gestor, nome="Campanha do gestor")

    lista = client.get("/api/v1/campanhas", headers=autenticar("ADM001")).json()

    assert lista["total"] == 1


def test_periodo_invertido_e_recusado(client: TestClient, criar_usuario, autenticar) -> None:
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    inicio = hoje_local()

    resposta = client.post(
        "/api/v1/campanhas",
        headers=autenticar("SGQ001"),
        json=_corpo_campanha(
            data_inicio=inicio.isoformat(),
            data_fim=(inicio - timedelta(days=1)).isoformat(),
        ),
    )

    assert resposta.status_code == 422


# --------------------------------------------------------------------------
# Gestores vinculados
# --------------------------------------------------------------------------
def test_vincular_outro_gestor(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    outro = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(dono)
    cabecalho = autenticar("SGQ001")

    vinculo = client.post(
        f"/api/v1/campanhas/{campanha.id}/gestores",
        headers=cabecalho,
        json={"usuario_id": outro.id},
    )
    assert vinculo.status_code == 201

    # O vínculo indica responsáveis; ele aparece na lista de gestores.
    gestores = client.get(
        f"/api/v1/campanhas/{campanha.id}/gestores", headers=autenticar("SGQ002")
    ).json()
    assert {item["usuario"]["matricula"] for item in gestores} == {"SGQ001", "SGQ002"}


def test_colaborador_nao_pode_ser_gestor_de_campanha(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    colaborador = criar_usuario(matricula="000123")
    campanha = criar_campanha(dono)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/gestores",
        headers=autenticar("SGQ001"),
        json={"usuario_id": colaborador.id},
    )

    assert resposta.status_code == 409


def test_campanha_nao_pode_ficar_sem_gestor(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(dono)

    resposta = client.delete(
        f"/api/v1/campanhas/{campanha.id}/gestores/{dono.id}", headers=autenticar("SGQ001")
    )

    assert resposta.status_code == 409


# --------------------------------------------------------------------------
# Prontidão e publicação
# --------------------------------------------------------------------------
def test_campanha_sem_perguntas_nao_esta_pronta(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=2, com_questoes=False)

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/prontidao", headers=autenticar("SGQ001")
    ).json()

    assert prontidao["pronta"] is False
    assert any("não tem perguntas publicadas" in p["mensagem"] for p in prontidao["pendencias"])


def test_campanha_sem_estacoes_nao_esta_pronta(
    client: TestClient, criar_usuario, autenticar
) -> None:
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    cabecalho = autenticar("SGQ001")
    campanha = client.post("/api/v1/campanhas", headers=cabecalho, json=_corpo_campanha()).json()

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha['id']}/prontidao", headers=cabecalho
    ).json()

    assert prontidao["pronta"] is False
    assert any("nenhuma estação ativa" in p["mensagem"] for p in prontidao["pendencias"])


def test_liberacao_fora_do_periodo_e_apontada(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True)

    # Encolhe a campanha para um dia antes da liberação programada.
    alvo = db.get(Campanha, campanha.id)
    alvo.data_inicio = alvo.data_inicio - timedelta(days=10)
    alvo.data_fim = alvo.data_inicio + timedelta(days=1)
    db.commit()

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/prontidao", headers=autenticar("SGQ001")
    ).json()

    assert any("fora do período" in p["mensagem"] for p in prontidao["pendencias"])


def test_publicar_bloqueado_enquanto_houver_pendencias(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, com_questoes=False)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/publicar", headers=autenticar("SGQ001")
    )

    assert resposta.status_code == 409
    db.expire_all()
    assert db.get(Campanha, campanha.id).status is StatusCampanha.RASCUNHO


def test_publicar_inscreve_os_ativos_e_cria_passaportes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    criar_usuario(matricula="000123", nome="Ana Souza")
    criar_usuario(matricula="000124", nome="Bruno Lima")
    criar_usuario(matricula="000125", nome="Inativo", ativo=False)
    campanha = criar_campanha(gestor, com_questoes=True)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/publicar", headers=autenticar("SGQ001")
    )

    assert resposta.status_code == 200
    db.expire_all()
    assert db.get(Campanha, campanha.id).status is StatusCampanha.PUBLICADA

    # Só os 2 participantes ativos: gestor, Superadmin e o inativo ficam de fora.
    inscritos = {
        item.usuario.matricula
        for item in db.query(Inscricao).filter_by(campanha_id=campanha.id)
    }
    assert inscritos == {"000123", "000124"}
    assert db.query(Passaporte).filter_by(campanha_id=campanha.id).count() == 2


def test_sincronizar_inscricoes_nao_duplica_passaporte(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 26.2: um passaporte por colaborador por campanha."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, com_questoes=True)
    cabecalho = autenticar("SGQ001")

    client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=cabecalho)
    criar_usuario(matricula="000999", nome="Contratado Depois")

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/inscricoes/sincronizar", headers=cabecalho
    )

    assert resposta.status_code == 200
    db.expire_all()
    # Os dois participantes; o gestor não é inscrito.
    assert db.query(Passaporte).filter_by(campanha_id=campanha.id).count() == 2
    assert db.query(Inscricao).filter_by(campanha_id=campanha.id).count() == 2


def test_publicar_duas_vezes_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, com_questoes=True)
    cabecalho = autenticar("SGQ001")

    client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=cabecalho)
    segunda = client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=cabecalho)

    assert segunda.status_code == 409


def test_encerrar_preserva_o_historico_mas_bloqueia_edicao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, com_questoes=True)
    cabecalho = autenticar("SGQ001")

    client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=cabecalho)
    assert (
        client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho).status_code
        == 200
    )

    # Continua consultável...
    assert client.get(f"/api/v1/campanhas/{campanha.id}", headers=cabecalho).status_code == 200
    # ...mas não editável.
    alteracao = client.patch(
        f"/api/v1/campanhas/{campanha.id}", headers=cabecalho, json={"nome": "Outro nome"}
    )
    assert alteracao.status_code == 409


# --------------------------------------------------------------------------
# Estações e calendário
# --------------------------------------------------------------------------
def test_definir_calendario_da_estacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")

    estacoes = client.get(f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho).json()
    estacao_id = estacoes[0]["id"]
    amanha = hoje_local() + timedelta(days=1)

    resposta = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}/desafio",
        headers=cabecalho,
        json={
            "dia": 1,
            "liberar_em": f"{amanha.isoformat()}T08:00:00",
            "pontuacao_maxima": "150.00",
            "mensagem_apresentacao": "Vamos começar.",
        },
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["desafio"]["pontuacao_maxima"] == "150.00"
    assert corpo["estado"]["situacao"] == "BLOQUEADO"


def test_encerramento_antes_da_liberacao_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho
    ).json()[0]["id"]

    hoje = hoje_local()
    resposta = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}/desafio",
        headers=cabecalho,
        json={
            "dia": 1,
            "liberar_em": f"{hoje.isoformat()}T10:00:00",
            "encerrar_em": f"{hoje.isoformat()}T09:00:00",
        },
    )

    assert resposta.status_code == 422


def test_liberar_manualmente_abre_o_desafio(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(
        gestor, estacoes=1, inicio=hoje_local() + timedelta(days=3)
    )
    cabecalho = autenticar("SGQ001")
    estacoes = client.get(f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho).json()

    assert estacoes[0]["estado"]["situacao"] == "BLOQUEADO"

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacoes[0]['id']}/liberar",
        headers=cabecalho,
    )

    assert resposta.status_code == 200
    assert resposta.json()["estado"]["situacao"] == "DISPONIVEL"


def test_liberar_desafio_ja_aberto_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    cabecalho = autenticar("SGQ001")
    estacao_id = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho
    ).json()[0]["id"]

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}/liberar", headers=cabecalho
    )

    assert resposta.status_code == 409


def test_calendario_registra_auditoria(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 19.1: mudanças de calendário afetam participantes e são auditadas."""
    from app.models import LogAuditoria

    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho
    ).json()[0]["id"]

    client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}/desafio",
        headers=cabecalho,
        json={"dia": 1, "liberar_em": f"{(hoje_local() + timedelta(days=2)).isoformat()}T09:00:00"},
    )

    log = db.query(LogAuditoria).filter_by(acao="CALENDARIO_DEFINIDO").one()
    assert log.campanha_id == campanha.id
    assert log.dados_anteriores is not None  # havia calendário antes
    assert log.dados_novos["liberar_em"]


def test_datas_saem_da_api_com_fuso_explicito(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Sem o offset, o navegador leria o instante como horário local.

    O PostgreSQL devolve datetimes com fuso e o SQLite não; a serialização
    precisa ser igual nos dois.
    """
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)

    estacao = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=autenticar("SGQ001")
    ).json()[0]

    for valor in (estacao["desafio"]["liberar_em"], estacao["estado"]["liberado_em"]):
        assert valor.endswith("Z") or valor.endswith("+00:00"), valor


def test_horario_informado_e_interpretado_em_sao_paulo(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """08:00 digitado pelo gestor é 08:00 em São Paulo, não em UTC."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho
    ).json()[0]["id"]

    dia = date(2026, 5, 11)
    resposta = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao_id}/desafio",
        headers=cabecalho,
        json={"dia": 1, "liberar_em": f"{dia.isoformat()}T08:00:00"},
    )

    # 08:00 em São Paulo (UTC-3) equivale a 11:00 UTC.
    assert resposta.json()["desafio"]["liberar_em"].startswith("2026-05-11T11:00")
