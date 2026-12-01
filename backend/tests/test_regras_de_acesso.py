"""Os 20 testes obrigatórios de perfis, permissões e campanhas.

Cada teste corresponde a um item da lista "TESTES OBRIGATÓRIOS" do documento
de ajustes (Superadmin, Gestor da Qualidade e Participante). Todos passam pela
API, como o navegador faria: a verificação de permissão é a do servidor.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import FUSO_LOCAL, agora_utc, hoje_local
from app.models import (
    Campanha,
    ConquistaUsuario,
    Inscricao,
    LancamentoPonto,
    LogAuditoria,
    Passaporte,
    PerfilUsuario,
    Questao,
    Resposta,
    TipoQuestao,
    Usuario,
)
from tests.conftest import NASCIMENTO_TESTE
from tests.test_questoes import base_questao
from tests.test_respostas import adicionar_questao, estacao_de, id_correta, publicar

SENHA_NOVA = "NovaSenha2026"


# --------------------------------------------------------------------------
# Cenário
# --------------------------------------------------------------------------
@pytest.fixture
def cenario(client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar):
    """Superadmin, gestor, dois participantes e uma campanha publicada.

    Duas estações: a 1 liberada (com uma objetiva e uma descritiva) e a 2
    para o futuro, de modo que responder a 1 não conclui a jornada.
    """
    criar_usuario(matricula="ADM001", nome="Superadmin", perfil=PerfilUsuario.ADMIN)
    gestor = criar_usuario(matricula="SGQ001", nome="Gestora Qualidade", perfil=PerfilUsuario.SGQ)
    ana = criar_usuario(matricula="000101", nome="Ana Souza")
    bruno = criar_usuario(matricula="000102", nome="Bruno Lima")

    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    objetiva = adicionar_questao(
        db, campanha.id, estacao_de(db, campanha.id).id, pontos="30.00", titulo="Objetiva"
    )
    descritiva = adicionar_questao(
        db,
        campanha.id,
        estacao_de(db, campanha.id).id,
        tipo=TipoQuestao.DESCRITIVA,
        pontos="40.00",
        titulo="Descritiva",
    )
    adicionar_questao(
        db, campanha.id, estacao_de(db, campanha.id, ordem=2).id, titulo="Estação 2"
    )
    publicar(client, campanha.id, autenticar("SGQ001"))
    return {
        "campanha": campanha,
        "objetiva": objetiva,
        "descritiva": descritiva,
        "gestor": gestor,
        "ana": ana,
        "bruno": bruno,
    }


def responder_objetiva(client: TestClient, db: Session, questao: Questao, cabecalho: dict):
    return client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )


def ranking(client: TestClient, campanha_id: int, cabecalho: dict) -> dict:
    resposta = client.get(f"/api/v1/campanhas/{campanha_id}/ranking", headers=cabecalho)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


# --------------------------------------------------------------------------
# 1 a 5 — Perfis
# --------------------------------------------------------------------------
def test_01_novo_cadastro_recebe_perfil_participante(
    client: TestClient, db: Session, na_base_rh, cenario
) -> None:
    na_base_rh("000103", "Carla Dias")
    ficha = client.post(
        "/api/v1/auth/identificar",
        json={"matricula": "000103", "data_nascimento": NASCIMENTO_TESTE, "cpf_inicio": "12345"},
    ).json()["ficha"]
    # A segunda tela reenvia a data e o CPF; a senha passa a ser o início do CPF.
    turno = client.get("/api/v1/auth/opcoes-cadastro").json()["turnos"][0]["id"]
    corpo = {
        "ficha": ficha,
        "data_nascimento": NASCIMENTO_TESTE,
        "cpf_inicio": "12345",
        "turno_id": turno,
    }

    # Tentativa de escolher o perfil no cadastro: recusada, nada é criado.
    com_perfil = client.post("/api/v1/auth/cadastrar", json={**corpo, "perfil": "ADMIN"})
    assert com_perfil.status_code == 422

    resposta = client.post("/api/v1/auth/cadastrar", json=corpo)

    assert resposta.status_code == 201, resposta.text
    usuario = resposta.json()["usuario"]
    assert usuario["perfil"] == "COLABORADOR"
    assert usuario["participa"] is True
    assert "ADMINISTRAR_USUARIOS" not in usuario["permissoes"]
    # E já entra na campanha publicada.
    assert (
        db.query(Inscricao)
        .filter_by(campanha_id=cenario["campanha"].id, usuario_id=usuario["id"], ativa=True)
        .count()
        == 1
    )


def test_02_participante_nao_altera_o_proprio_perfil(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    cabecalho = autenticar("000101")
    ana = cenario["ana"]

    # Pela edição do próprio perfil: o campo não existe e é ignorado.
    assert (
        client.patch("/api/v1/perfil", headers=cabecalho, json={"perfil": "ADMIN"}).status_code
        == 200
    )
    # Pela rota administrativa: recusado.
    assert (
        client.put(
            f"/api/v1/usuarios/{ana.id}/perfil", headers=cabecalho, json={"perfil": "ADMIN"}
        ).status_code
        == 403
    )

    db.expire_all()
    assert db.get(Usuario, ana.id).perfil is PerfilUsuario.COLABORADOR


def test_03_superadmin_promove_participante_a_gestor(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    ana = cenario["ana"]

    resposta = client.put(
        f"/api/v1/usuarios/{ana.id}/perfil", headers=autenticar("ADM001"), json={"perfil": "SGQ"}
    )

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["perfil"] == "SGQ"
    # Passa a administrar campanhas...
    assert client.get("/api/v1/campanhas", headers=autenticar("000101")).status_code == 200
    # ...e deixa de participar.
    db.expire_all()
    inscricao = db.query(Inscricao).filter_by(usuario_id=ana.id).one()
    assert inscricao.ativa is False


def test_04_superadmin_retira_permissoes_administrativas(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    gestor = cenario["gestor"]
    cabecalho_gestor = autenticar("SGQ001")
    assert client.get("/api/v1/campanhas", headers=cabecalho_gestor).status_code == 200

    resposta = client.put(
        f"/api/v1/usuarios/{gestor.id}/perfil",
        headers=autenticar("ADM001"),
        json={"perfil": "COLABORADOR"},
    )

    assert resposta.status_code == 200, resposta.text
    assert "GERIR_CAMPANHAS" not in resposta.json()["permissoes"]
    # O mesmo token perde o acesso na hora: o perfil é lido do banco.
    assert client.get("/api/v1/campanhas", headers=cabecalho_gestor).status_code == 403
    # E passa a participar da campanha publicada.
    assert client.get("/api/v1/jornada/minha", headers=cabecalho_gestor).status_code == 200
    assert db.query(LogAuditoria).filter_by(acao="USUARIO_REBAIXADO").count() == 1


def test_05_gestor_nao_administra_usuarios(
    client: TestClient, autenticar, cenario
) -> None:
    cabecalho = autenticar("SGQ001")
    ana = cenario["ana"]

    assert client.get("/api/v1/usuarios", headers=cabecalho).status_code == 403
    assert (
        client.put(
            f"/api/v1/usuarios/{ana.id}/perfil", headers=cabecalho, json={"perfil": "SGQ"}
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/usuarios/{ana.id}/bloquear", headers=cabecalho).status_code == 403
    assert (
        client.post(
            "/api/v1/usuarios",
            headers=cabecalho,
            json={"matricula": "000999", "nome_completo": "Conta Nova"},
        ).status_code
        in (403, 405)
    )


# --------------------------------------------------------------------------
# 6 a 11 — Administração das campanhas
# --------------------------------------------------------------------------
def test_06_gestor_cria_campanha(client: TestClient, autenticar, cenario) -> None:
    inicio = hoje_local()
    resposta = client.post(
        "/api/v1/campanhas",
        headers=autenticar("SGQ001"),
        json={
            "nome": "Semana da Qualidade 2027",
            "data_inicio": inicio.isoformat(),
            "data_fim": (inicio + timedelta(days=5)).isoformat(),
            "posicoes_podio": 5,
        },
    )

    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["status"] == "RASCUNHO"
    assert resposta.json()["posicoes_podio"] == 5


def test_07_gestor_edita_e_exclui_campanha(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    cabecalho = autenticar("SGQ001")
    inicio = hoje_local() + timedelta(days=30)
    nova = client.post(
        "/api/v1/campanhas",
        headers=cabecalho,
        json={
            "nome": "Campanha de teste",
            "data_inicio": inicio.isoformat(),
            "data_fim": (inicio + timedelta(days=5)).isoformat(),
        },
    ).json()

    editada = client.patch(
        f"/api/v1/campanhas/{nova['id']}", headers=cabecalho, json={"nome": "Campanha editada"}
    )
    assert editada.status_code == 200
    assert editada.json()["nome"] == "Campanha editada"

    # Confirmação errada: nada acontece.
    errada = client.delete(
        f"/api/v1/campanhas/{nova['id']}", headers=cabecalho, params={"confirmacao": "outra"}
    )
    assert errada.status_code == 409

    excluida = client.delete(
        f"/api/v1/campanhas/{nova['id']}",
        headers=cabecalho,
        params={"confirmacao": "Campanha editada"},
    )
    assert excluida.status_code == 200, excluida.text
    db.expire_all()
    assert db.get(Campanha, nova["id"]) is None

    log = db.query(LogAuditoria).filter_by(acao="CAMPANHA_EXCLUIDA").one()
    assert log.usuario_id == cenario["gestor"].id
    assert log.dados_anteriores["nome"] == "Campanha editada"


def test_07b_campanha_com_participacao_nao_e_excluida_e_pode_ser_arquivada(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    cabecalho = autenticar("SGQ001")
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000101")).status_code == 201

    # Publicada: não exclui.
    publicada = client.delete(
        f"/api/v1/campanhas/{campanha.id}", headers=cabecalho, params={"confirmacao": campanha.nome}
    )
    assert publicada.status_code == 409

    # Encerrada, mas com participação: também não exclui...
    assert client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho).status_code == 200
    conferencia = client.get(f"/api/v1/campanhas/{campanha.id}/exclusao", headers=cabecalho).json()
    assert conferencia["pode_excluir"] is False
    assert conferencia["participacao"]["respostas"] == 1
    com_dados = client.delete(
        f"/api/v1/campanhas/{campanha.id}", headers=cabecalho, params={"confirmacao": campanha.nome}
    )
    assert com_dados.status_code == 409
    assert "Arquive" in com_dados.json()["detail"]

    # ...e o caminho seguro é arquivar, sem perder nada.
    assert client.post(f"/api/v1/campanhas/{campanha.id}/arquivar", headers=cabecalho).status_code == 200
    db.expire_all()
    assert db.get(Campanha, campanha.id).status.value == "ARQUIVADA"
    assert db.query(Resposta).filter_by(campanha_id=campanha.id).count() == 1
    assert db.query(LancamentoPonto).filter_by(campanha_id=campanha.id).count() >= 1


def test_08_gestor_cria_edita_e_exclui_perguntas(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    cabecalho = autenticar("SGQ001")
    estacao = estacao_de(db, campanha.id, ordem=2)

    criada = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        json=base_questao(estacao_id=estacao.id),
    )
    assert criada.status_code == 201, criada.text
    questao_id = criada.json()["id"]

    editada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao_id}",
        headers=cabecalho,
        json={"titulo": "Título revisado"},
    )
    assert editada.status_code == 200, editada.text
    assert editada.json()["titulo"] == "Título revisado"

    excluida = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao_id}", headers=cabecalho
    )
    assert excluida.status_code == 200, excluida.text
    assert db.get(Questao, questao_id) is None


def test_09_gestor_programa_e_antecipa_a_liberacao(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    cabecalho = autenticar("SGQ001")
    estacao = estacao_de(db, campanha.id, ordem=2)
    liberar = datetime.combine(hoje_local() + timedelta(days=1), datetime.min.time()).replace(
        hour=7
    )

    programada = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao.id}/desafio",
        headers=cabecalho,
        json={"dia": 2, "liberar_em": liberar.isoformat(), "pontuacao_maxima": "50.00"},
    )
    assert programada.status_code == 200, programada.text
    assert programada.json()["estado"]["situacao"] == "BLOQUEADO"

    antecipada = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao.id}/liberar", headers=cabecalho
    )
    assert antecipada.status_code == 200, antecipada.text
    assert antecipada.json()["estado"]["situacao"] == "DISPONIVEL"
    assert {"CALENDARIO_DEFINIDO", "DESAFIO_LIBERADO_MANUALMENTE"} <= {
        log.acao for log in db.query(LogAuditoria)
    }


def test_10_gestor_define_o_periodo_de_disponibilidade(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    cabecalho = autenticar("SGQ001")
    estacao = estacao_de(db, campanha.id, ordem=1)
    agora = datetime.now(FUSO_LOCAL).replace(tzinfo=None, microsecond=0)

    # Encerramento antes da liberação: recusado.
    invertido = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao.id}/desafio",
        headers=cabecalho,
        json={
            "dia": 1,
            "liberar_em": (agora - timedelta(hours=1)).isoformat(),
            "encerrar_em": (agora - timedelta(hours=2)).isoformat(),
        },
    )
    assert invertido.status_code == 422

    # Janela que já fechou: a estação fica encerrada e não aceita resposta.
    janela = client.put(
        f"/api/v1/campanhas/{campanha.id}/estacoes/{estacao.id}/desafio",
        headers=cabecalho,
        json={
            "dia": 1,
            "liberar_em": (agora - timedelta(hours=3)).isoformat(),
            "encerrar_em": (agora - timedelta(hours=1)).isoformat(),
        },
    )
    assert janela.status_code == 200, janela.text
    assert janela.json()["estado"]["situacao"] == "ENCERRADO"
    assert janela.json()["estado"]["aceita_resposta"] is False

    fora_do_prazo = responder_objetiva(client, db, cenario["objetiva"], autenticar("000101"))
    assert fora_do_prazo.status_code == 409


def test_11_gestor_avalia_respostas(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    envio = client.post(
        f"/api/v1/jornada/questoes/{cenario['descritiva'].id}/responder",
        headers=autenticar("000101"),
        json={"conteudo": {"texto": "Eu conferiria o registro antes de liberar o lote."}},
    )
    assert envio.status_code == 201, envio.text
    resposta_id = db.query(Resposta).filter_by(usuario_id=cenario["ana"].id).one().id

    avaliacao = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/respostas/{resposta_id}/avaliar",
        headers=autenticar("SGQ001"),
        json={"nota": "35.00", "feedback": "Boa análise."},
    )

    assert avaliacao.status_code == 200, avaliacao.text
    pontos = sum(
        item.pontos
        for item in db.query(LancamentoPonto).filter_by(usuario_id=cenario["ana"].id)
    )
    assert pontos == Decimal("35.00")
    assert db.query(LogAuditoria).filter_by(campanha_id=campanha.id).filter(
        LogAuditoria.acao.like("%AVALIA%")
    ).count() >= 1


# --------------------------------------------------------------------------
# 12 a 15 — Gestor fora do ranking, acompanhando
# --------------------------------------------------------------------------
def test_12_gestor_nao_aparece_no_ranking(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    """Nem quem já tinha pontos e foi promovido aparece."""
    campanha = cenario["campanha"]
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000101")).status_code == 201
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000102")).status_code == 201

    # Ana, que já pontuou, vira gestora.
    client.put(
        f"/api/v1/usuarios/{cenario['ana'].id}/perfil",
        headers=autenticar("ADM001"),
        json={"perfil": "SGQ"},
    )

    corpo = ranking(client, campanha.id, autenticar("SGQ001"))
    matriculas_no_ranking = {item["participante"]["id"] for item in corpo["itens"]}
    assert matriculas_no_ranking == {cenario["bruno"].id}
    assert corpo["total_participantes"] == 1
    assert corpo["minha_colocacao"] is None

    # O telão segue a mesma regra.
    telao = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("SGQ001")
    ).json()
    assert {item["participante"]["id"] for item in telao["podio"] + telao["demais"]} == {
        cenario["bruno"].id
    }

    # Os pontos antigos ficam gravados, só não contam.
    assert db.query(LancamentoPonto).filter_by(usuario_id=cenario["ana"].id).count() == 1


def test_13_gestor_nao_responde_desafios(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    cabecalho = autenticar("SGQ001")
    estacao = estacao_de(db, cenario["campanha"].id)

    assert client.get("/api/v1/jornada/minha", headers=cabecalho).status_code == 403
    assert client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=cabecalho).status_code == 403
    assert responder_objetiva(client, db, cenario["objetiva"], cabecalho).status_code == 403
    assert (
        client.put(
            f"/api/v1/jornada/questoes/{cenario['objetiva'].id}/rascunho",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": 1}},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/jornada/gamificacao", headers=cabecalho).status_code == 403
    assert db.query(Resposta).count() == 0
    assert db.query(ConquistaUsuario).filter_by(usuario_id=cenario["gestor"].id).count() == 0
    assert db.query(Inscricao).filter_by(usuario_id=cenario["gestor"].id).count() == 0


def test_14_gestor_acompanha_todas_as_jornadas(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000101")).status_code == 201

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/acompanhamento", headers=autenticar("SGQ001")
    ).json()

    assert corpo["total_inscritos"] == 2
    assert corpo["total_iniciaram"] == 1
    primeira, segunda = corpo["estacoes"]
    assert primeira["situacao"] == "DISPONIVEL"
    assert primeira["participantes_que_responderam"] == 1
    assert primeira["respostas_recebidas"] == 1
    assert segunda["situacao"] == "BLOQUEADO"
    # Só leitura: nenhum conteúdo de pergunta nem gabarito vem junto.
    assert "itens" not in primeira and "alternativas" not in primeira

    # E as respostas de todos os participantes.
    recebidas = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas", headers=autenticar("SGQ001")
    )
    assert recebidas.status_code == 200
    assert recebidas.json()["total"] == 1

    # Participante não usa a visão da gestão.
    assert (
        client.get(
            f"/api/v1/campanhas/{campanha.id}/acompanhamento", headers=autenticar("000101")
        ).status_code
        == 403
    )


def test_15_gestor_configura_o_podio(
    client: TestClient, db: Session, criar_usuario, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    for indice in range(3, 8):
        criar_usuario(matricula=f"00010{indice}", nome=f"Participante {indice}")
    client.post(
        f"/api/v1/campanhas/{campanha.id}/inscricoes/sincronizar", headers=autenticar("SGQ001")
    )
    # Pontuações diferentes para seis pessoas: 6 colocações distintas.
    for posicao, matricula in enumerate(
        ["000101", "000102", "000103", "000104", "000105", "000106"]
    ):
        usuario = db.query(Usuario).filter_by(matricula=matricula).one()
        client.post(
            f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
            headers=autenticar("SGQ001"),
            json={"usuario_id": usuario.id, "pontos": str(100 - posicao * 10), "motivo": "Teste."},
        )

    padrao = ranking(client, campanha.id, autenticar("ADM001"))
    assert padrao["posicoes_podio"] == 3
    assert [item["posicao"] for item in padrao["podio"]] == [1, 2, 3]

    configurado = client.patch(
        f"/api/v1/campanhas/{campanha.id}", headers=autenticar("SGQ001"), json={"posicoes_podio": 5}
    )
    assert configurado.status_code == 200, configurado.text

    corpo = ranking(client, campanha.id, autenticar("ADM001"))
    assert corpo["posicoes_podio"] == 5
    assert [item["posicao"] for item in corpo["podio"]] == [1, 2, 3, 4, 5]

    telao = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("SGQ001")
    ).json()
    assert telao["posicoes_podio"] == 5
    assert len(telao["podio"]) == 5
    assert all(item["posicao"] > 5 for item in telao["demais"])

    # Fora dos limites: recusado.
    assert (
        client.patch(
            f"/api/v1/campanhas/{campanha.id}",
            headers=autenticar("SGQ001"),
            json={"posicoes_podio": 0},
        ).status_code
        == 422
    )


# --------------------------------------------------------------------------
# 16 a 18 — Indicadores e navegação
# --------------------------------------------------------------------------
def test_16_indicadores_apresentam_os_numeros_corretos(
    client: TestClient, db: Session, criar_usuario, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    criar_usuario(matricula="000103", nome="Carla Dias")
    client.post(
        f"/api/v1/campanhas/{campanha.id}/inscricoes/sincronizar", headers=autenticar("SGQ001")
    )

    # Ana responde e conclui; Bruno só abre a estação (não conta como início);
    # Carla não faz nada. Superadmin e gestor não entram em nenhum número.
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000101")).status_code == 201
    estacao = estacao_de(db, campanha.id)
    aberta = client.get(f"/api/v1/jornada/estacoes/{estacao.id}", headers=autenticar("000102"))
    assert aberta.status_code == 200

    passaporte = db.query(Passaporte).filter_by(usuario_id=cenario["ana"].id).one()
    passaporte.concluido_em = agora_utc()
    db.commit()

    painel = client.get(
        f"/api/v1/campanhas/{campanha.id}/painel", headers=autenticar("SGQ001")
    ).json()

    assert painel["total_inscritos"] == 3
    assert painel["total_iniciaram"] == 1
    assert painel["total_concluiram"] == 1


def test_17_cards_consultam_os_participantes(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    campanha = cenario["campanha"]
    assert responder_objetiva(client, db, cenario["objetiva"], autenticar("000101")).status_code == 201
    url = f"/api/v1/campanhas/{campanha.id}/relatorios/participacao"
    cabecalho = autenticar("SGQ001")

    inscritos = client.get(url, headers=cabecalho).json()
    iniciaram = client.get(url, headers=cabecalho, params={"situacao": "INICIOU"}).json()
    concluiram = client.get(url, headers=cabecalho, params={"situacao": "CONCLUIDA"}).json()

    assert {linha["matricula"] for linha in inscritos} == {"000101", "000102"}
    assert {linha["matricula"] for linha in iniciaram} == {"000101"}
    assert concluiram == []


def test_18_importacao_nao_existe_mais(client: TestClient, autenticar, cenario) -> None:
    cabecalho = autenticar("ADM001")

    assert client.get("/api/v1/usuarios/importar/modelo", headers=cabecalho).status_code in (404, 405)
    assert (
        client.post(
            "/api/v1/usuarios/importar/previa",
            headers=cabecalho,
            files={"arquivo": ("lista.csv", b"matricula;nome_completo\n1;Ana", "text/csv")},
        ).status_code
        in (404, 405)
    )


# --------------------------------------------------------------------------
# 19 e 20 — Participante e matriz de permissões
# --------------------------------------------------------------------------
def test_19_colaborador_continua_participando_normalmente(
    client: TestClient, db: Session, autenticar, cenario
) -> None:
    cabecalho = autenticar("000101")

    jornada = client.get("/api/v1/jornada/minha", headers=cabecalho)
    assert jornada.status_code == 200
    assert jornada.json()["campanha"]["id"] == cenario["campanha"].id

    envio = responder_objetiva(client, db, cenario["objetiva"], cabecalho)
    assert envio.status_code == 201, envio.text
    assert Decimal(envio.json()["pontos_totais"]) == Decimal("30.00")

    corpo = ranking(client, cenario["campanha"].id, cabecalho)
    assert corpo["minha_colocacao"]["posicao"] == 1
    assert corpo["podio"][0]["participante"]["id"] == cenario["ana"].id

    assert client.get("/api/v1/jornada/gamificacao", headers=cabecalho).status_code == 200
    assert client.get("/api/v1/jornada/passaporte", headers=cabecalho).status_code == 200
    # Medalha de primeiro desafio.
    assert db.query(ConquistaUsuario).filter_by(usuario_id=cenario["ana"].id).count() >= 1


ROTAS_DE_GESTAO = [
    ("GET", "/api/v1/campanhas"),
    ("GET", "/api/v1/campanhas/{c}"),
    ("PATCH", "/api/v1/campanhas/{c}"),
    ("POST", "/api/v1/campanhas/{c}/arquivar"),
    ("DELETE", "/api/v1/campanhas/{c}?confirmacao=x"),
    ("GET", "/api/v1/campanhas/{c}/painel"),
    ("GET", "/api/v1/campanhas/{c}/acompanhamento"),
    ("GET", "/api/v1/campanhas/{c}/relatorios/participacao"),
    ("GET", "/api/v1/campanhas/{c}/questoes"),
    ("GET", "/api/v1/campanhas/{c}/respostas"),
    ("GET", "/api/v1/campanhas/{c}/pontuacao/pendentes"),
]

ROTAS_DE_SUPERADMIN = [
    ("GET", "/api/v1/usuarios"),
    ("GET", "/api/v1/usuarios/perfis"),
    ("PUT", "/api/v1/usuarios/{u}/perfil"),
    ("POST", "/api/v1/usuarios/{u}/bloquear"),
    ("POST", "/api/v1/usuarios/{u}/desbloquear"),
    ("POST", "/api/v1/usuarios/{u}/codigo-ativacao"),
    ("GET", "/api/v1/auditoria"),
    ("POST", "/api/v1/setores"),
]

ROTAS_DE_PARTICIPANTE = [
    ("GET", "/api/v1/jornada/minha"),
    ("GET", "/api/v1/jornada/pontuacao"),
    ("GET", "/api/v1/jornada/passaporte"),
    ("GET", "/api/v1/jornada/gamificacao"),
    ("POST", "/api/v1/jornada/sugestoes"),
]


def _chamar(client: TestClient, metodo: str, rota: str, cabecalho: dict | None, ids: dict):
    url = rota.format(**ids)
    corpo: dict = {}
    if url.endswith("/perfil"):
        corpo = {"perfil": "SGQ"}
    elif url.endswith("/setores"):
        corpo = {"nome": "Setor X"}
    return client.request(
        metodo, url, headers=cabecalho or {}, json=corpo if metodo != "GET" else None
    )


def test_20_apis_respeitam_todas_as_permissoes(
    client: TestClient, autenticar, cenario
) -> None:
    ids = {"c": cenario["campanha"].id, "u": cenario["bruno"].id}
    participante = autenticar("000101")
    gestor = autenticar("SGQ001")

    falhas: list[str] = []

    def esperar(rotas, cabecalho, codigos, quem):
        for metodo, rota in rotas:
            resposta = _chamar(client, metodo, rota, cabecalho, ids)
            if resposta.status_code not in codigos:
                falhas.append(f"{quem} {metodo} {rota} -> {resposta.status_code}")

    # Sem sessão: nada administrativo nem pessoal.
    esperar(ROTAS_DE_GESTAO + ROTAS_DE_SUPERADMIN + ROTAS_DE_PARTICIPANTE, None, {401}, "anônimo")
    # Participante: fora da gestão e da administração.
    esperar(ROTAS_DE_GESTAO + ROTAS_DE_SUPERADMIN, participante, {403}, "participante")
    # Gestor: fora da administração de usuários e das rotas de participação.
    esperar(ROTAS_DE_SUPERADMIN + ROTAS_DE_PARTICIPANTE, gestor, {403}, "gestor")

    assert falhas == []

    # E o gestor alcança as rotas de gestão (o DELETE recusa pela confirmação,
    # e o arquivar pela campanha publicada — ambos por regra, não por permissão).
    for metodo, rota in ROTAS_DE_GESTAO:
        codigo = _chamar(client, metodo, rota, gestor, ids).status_code
        assert codigo not in (401, 403), f"gestor {metodo} {rota} -> {codigo}"
