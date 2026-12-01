"""Construtor de desafios: estações pela tela, teste sem gravar, busca e exclusão.

Complementa ``test_questoes``, que cobre os oito tipos e o versionamento.
"""

from __future__ import annotations

from datetime import UTC, datetime, time
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.armazenamento import caminho_absoluto
from app.core.tempo import FUSO_LOCAL
from app.models import (
    Alternativa,
    AtitudeEstacao,
    DesafioDiario,
    Estacao,
    LancamentoPonto,
    PerfilUsuario,
    Questao,
    Resposta,
)
from app.services import campanhas
from tests.test_questoes import (
    criar_questao,
    imagem_png,
    primeira_estacao,
    registrar_resposta,
)
from tests.test_respostas import (
    adicionar_questao,
    estacao_de,
    id_correta,
    id_errada,
    publicar,
)


def campanha_vazia(db: Session, criar_usuario, criar_campanha):
    """Campanha como a tela cria: sem nenhuma estação."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=0)
    assert db.query(Estacao).filter_by(campanha_id=campanha.id).count() == 0
    return campanha


# --------------------------------------------------------------------------
# Estações pela tela
# --------------------------------------------------------------------------
def test_cria_as_seis_estacoes_da_jornada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/padrao",
        headers=autenticar("SGQ001"),
        json={"horario": "07:30"},
    )

    assert resposta.status_code == 201, resposta.text
    estacoes = resposta.json()
    # Nomes do dossiê SDQ26 (seção 5).
    assert [item["nome"] for item in estacoes] == [
        "Olhar de Qualidade",
        "Jeito Certo de Fazer",
        "Caminhos da Decisão",
        "Contra o Relógio",
        "Fato ou Achismo?",
        "Melhoria em Cadeia",
    ]
    assert [item["atitude"] for item in estacoes] == [atitude.value for atitude in AtitudeEstacao]


def test_estacoes_padrao_seguem_o_diario_de_bordo(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Segunda 1; terça 2 e 3; quarta 4 e 5; quinta 6 (dossiê, seção 3).

    Cada estação no seu dia, no horário pedido, em São Paulo (seção 8.2).
    """
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)

    client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/padrao",
        headers=autenticar("SGQ001"),
        json={"horario": "07:30"},
    )

    desafios = (
        db.query(DesafioDiario)
        .filter_by(campanha_id=campanha.id)
        .order_by(DesafioDiario.dia)
        .all()
    )
    assert [item.dia for item in desafios] == [1, 2, 2, 3, 3, 4]
    for desafio in desafios:
        local = desafio.liberar_em.astimezone(FUSO_LOCAL)
        assert local.time() == time(7, 30)
        assert (local.date() - campanha.data_inicio).days == desafio.dia - 1


def test_estacoes_padrao_nao_duplicam(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)
    cabecalho = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}/estacoes/padrao"

    assert client.post(url, headers=cabecalho, json={}).status_code == 201
    segunda = client.post(url, headers=cabecalho, json={})

    assert segunda.status_code == 409
    assert db.query(Estacao).filter_by(campanha_id=campanha.id).count() == 6


def test_colaborador_nao_cria_estacoes(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)
    criar_usuario(matricula="000123")

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/padrao",
        headers=autenticar("000123"),
        json={},
    )

    assert resposta.status_code == 403


def test_gestor_cria_estacao_avulsa(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """A rota de estação avulsa já existia; a tela passa a usá-la."""
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes",
        headers=autenticar("SGQ001"),
        json={"nome": "Estação extra", "atitude": "PERCEBER"},
    )

    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["ordem"] == 1


def test_comando_de_servidor_usa_as_mesmas_estacoes(
    db: Session, criar_usuario, criar_campanha
) -> None:
    """Comando e tela partem da mesma definição: não há cópia para divergir."""
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)

    criadas = campanhas.criar_estacoes_padrao(db, campanha, time(8, 0))

    assert len(criadas) == len(campanhas.ESTACOES_PADRAO) == 6


# --------------------------------------------------------------------------
# Testar como colaborador
# --------------------------------------------------------------------------
def preparar_questao(client, criar_usuario, criar_campanha, autenticar, **ajustes):
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id, **ajustes)
    return campanha, questao, cabecalho


def test_testar_corrige_a_resposta_certa(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    certa = db.query(Alternativa).filter_by(questao_id=questao["id"], correta=True).one()

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": certa.id}},
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["correta"] is True
    assert Decimal(corpo["pontuacao_bruta"]) == Decimal("20.00")
    assert corpo["simulacao"] is True


def test_testar_corrige_a_resposta_errada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    errada = db.query(Alternativa).filter_by(questao_id=questao["id"], correta=False).first()

    corpo = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": errada.id}},
    ).json()

    assert corpo["correta"] is False
    assert Decimal(corpo["pontuacao_bruta"]) == Decimal("0.00")


def test_testar_nao_grava_nada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Nem resposta, nem ponto: o ranking não muda (seção 9 do pedido)."""
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    certa = db.query(Alternativa).filter_by(questao_id=questao["id"], correta=True).one()

    for _ in range(3):
        client.post(
            f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": certa.id}},
        )

    assert db.query(Resposta).count() == 0
    assert db.query(LancamentoPonto).count() == 0


def test_testar_funciona_em_rascunho(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Testar antes de publicar é o propósito do modo."""
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    assert questao["status"] == "RASCUNHO"
    certa = db.query(Alternativa).filter_by(questao_id=questao["id"], correta=True).one()

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": certa.id}},
    )

    assert resposta.status_code == 200


def test_testar_regioes_da_imagem(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Clicar dentro da região conta; fora dela, não."""
    campanha, questao, cabecalho = preparar_questao(
        client,
        criar_usuario,
        criar_campanha,
        autenticar,
        tipo="ENCONTRE_ERROS",
        pontuacao_maxima="70.00",
        alternativas=None,
        regioes=[
            {"x": "0.3", "y": "0.4", "rotulo": "Documento desatualizado"},
            {"x": "0.7", "y": "0.2", "rotulo": "Produto sem identificação"},
        ],
    )
    client.put(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/imagem",
        headers=cabecalho,
        files={"arquivo": ("desafio.png", imagem_png(), "image/png")},
    )
    url = f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar"

    um_acerto = client.post(
        url,
        headers=cabecalho,
        json={"conteudo": {"cliques": [{"x": 0.3, "y": 0.4}, {"x": 0.95, "y": 0.95}]}},
    ).json()
    dois_acertos = client.post(
        url,
        headers=cabecalho,
        json={"conteudo": {"cliques": [{"x": 0.3, "y": 0.4}, {"x": 0.7, "y": 0.2}]}},
    ).json()

    assert Decimal(um_acerto["pontuacao_bruta"]) == Decimal("35.00")
    assert Decimal(dois_acertos["pontuacao_bruta"]) == Decimal("70.00")
    assert dois_acertos["correta"] is True
    assert db.query(Resposta).count() == 0


def test_testar_descritiva_avisa_da_avaliacao_manual(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client,
        criar_usuario,
        criar_campanha,
        autenticar,
        tipo="DESCRITIVA",
        alternativas=None,
    )

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=cabecalho,
        json={
            "conteudo": {
                "texto": "Eu revisaria o registro do lote antes de liberar para o próximo setor."
            }
        },
    )
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()

    assert corpo["avaliacao_pendente"] is True
    assert "avaliação do gestor" in corpo["feedback"]


def test_testar_valida_o_conteudo(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """A mesma validação do envio real: o teste não aceita o que o real recusaria."""
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": 999999}},
    )

    assert resposta.status_code in (409, 422)


def test_colaborador_nao_usa_o_modo_de_teste(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """O teste devolve o gabarito; quem não é gestor não pode chamá-lo."""
    campanha, questao, _ = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    criar_usuario(matricula="000123")

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/testar",
        headers=autenticar("000123"),
        json={"conteudo": {"alternativa_id": 1}},
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Lista: busca e datas
# --------------------------------------------------------------------------
def test_busca_por_titulo_ou_enunciado(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar, titulo="Revisão vigente"
    )
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        titulo="Meta do indicador",
        enunciado="O resultado de 97,2% atingiu a meta?",
    )
    url = f"/api/v1/campanhas/{campanha.id}/questoes"

    por_titulo = client.get(url, headers=cabecalho, params={"busca": "vigente"}).json()
    por_enunciado = client.get(url, headers=cabecalho, params={"busca": "97,2"}).json()
    sem_caixa = client.get(url, headers=cabecalho, params={"busca": "META"}).json()

    assert [item["titulo"] for item in por_titulo] == ["Revisão vigente"]
    assert [item["titulo"] for item in por_enunciado] == ["Meta do indicador"]
    assert [item["titulo"] for item in sem_caixa] == ["Meta do indicador"]


def test_lista_traz_datas_de_criacao_e_alteracao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, _, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )

    item = client.get(f"/api/v1/campanhas/{campanha.id}/questoes", headers=cabecalho).json()[0]

    assert datetime.fromisoformat(item["criado_em"]).tzinfo is not None
    assert datetime.fromisoformat(item["atualizado_em"]) >= datetime.fromisoformat(
        item["criado_em"]
    )


def test_lista_mostra_rascunhos(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )

    itens = client.get(f"/api/v1/campanhas/{campanha.id}/questoes", headers=cabecalho).json()

    assert [(item["id"], item["status"]) for item in itens] == [(questao["id"], "RASCUNHO")]


# --------------------------------------------------------------------------
# Exclusão de pergunta não utilizada
# --------------------------------------------------------------------------
def test_exclui_pergunta_nunca_respondida(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )

    resposta = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}", headers=cabecalho
    )

    assert resposta.status_code == 200, resposta.text
    assert db.get(Questao, questao["id"]) is None
    assert db.query(Alternativa).filter_by(questao_id=questao["id"]).count() == 0


def test_excluir_remove_a_imagem_do_disco(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, cabecalho = preparar_questao(
        client,
        criar_usuario,
        criar_campanha,
        autenticar,
        tipo="ENCONTRE_ERROS",
        alternativas=None,
        regioes=[{"x": "0.3", "y": "0.4", "rotulo": "Erro"}],
    )
    client.put(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/imagem",
        headers=cabecalho,
        files={"arquivo": ("desafio.png", imagem_png(), "image/png")},
    )
    db.expire_all()
    arquivo = caminho_absoluto(db.get(Questao, questao["id"]).imagem_path)
    assert arquivo.is_file()

    client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}", headers=cabecalho
    )

    assert not arquivo.exists()


def test_pergunta_respondida_nao_e_excluida(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Apagar levaria junto o que os participantes responderam: só arquivar."""
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    participante = criar_usuario(matricula="000123")
    registrar_resposta(db, campanha.id, participante.id, questao)

    resposta = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}", headers=cabecalho
    )

    assert resposta.status_code == 409
    assert "Arquive" in resposta.json()["detail"]
    db.expire_all()
    assert db.get(Questao, questao["id"]) is not None


def test_versao_nova_nao_e_excluida(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """A versão 2 sem respostas ainda faz parte do histórico da pergunta."""
    campanha, questao, cabecalho = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    participante = criar_usuario(matricula="000123")
    registrar_resposta(db, campanha.id, participante.id, questao)

    nova = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={"enunciado": "Enunciado reescrito, com outra pergunta."},
    ).json()
    assert nova["versao"] == 2

    resposta = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{nova['id']}", headers=cabecalho
    )

    assert resposta.status_code == 409


def test_colaborador_nao_exclui_pergunta(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha, questao, _ = preparar_questao(
        client, criar_usuario, criar_campanha, autenticar
    )
    criar_usuario(matricula="000123")

    resposta = client.delete(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=autenticar("000123"),
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Respostas recebidas
# --------------------------------------------------------------------------
def responder_de_verdade(client, db, criar_usuario, criar_campanha, autenticar):
    """Campanha publicada com duas respostas reais: uma certa e uma errada."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000101", nome="Ana Souza")
    criar_usuario(matricula="000102", nome="Bruno Lima")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    questao = adicionar_questao(
        db, campanha.id, estacao_de(db, campanha.id).id, titulo="Qual revisão?"
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    url = f"/api/v1/jornada/questoes/{questao.id}/responder"
    for matricula, alternativa in (
        ("000101", id_correta(db, questao.id)),
        ("000102", id_errada(db, questao.id)),
    ):
        envio = client.post(
            url,
            headers=autenticar(matricula),
            json={"conteudo": {"alternativa_id": alternativa}},
        )
        assert envio.status_code == 201, envio.text
    return campanha


def test_respostas_recebidas_lista_cada_resposta(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = responder_de_verdade(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas", headers=autenticar("SGQ001")
    ).json()

    assert corpo["total"] == 2
    por_nome = {item["nome_completo"]: item for item in corpo["itens"]}
    assert por_nome["Ana Souza"]["correta"] is True
    assert por_nome["Ana Souza"]["resumo"] == "Certa"
    assert por_nome["Bruno Lima"]["correta"] is False
    assert por_nome["Bruno Lima"]["resumo"] == "Errada"


def test_respostas_recebidas_filtram_por_situacao_e_nome(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = responder_de_verdade(client, db, criar_usuario, criar_campanha, autenticar)
    cabecalho = autenticar("SGQ001")
    url = f"/api/v1/campanhas/{campanha.id}/respostas"

    erradas = client.get(url, headers=cabecalho, params={"situacao": "INCORRETA"}).json()
    da_ana = client.get(url, headers=cabecalho, params={"busca": "ana"}).json()
    pela_matricula = client.get(url, headers=cabecalho, params={"busca": "000102"}).json()

    assert [item["nome_completo"] for item in erradas["itens"]] == ["Bruno Lima"]
    assert [item["nome_completo"] for item in da_ana["itens"]] == ["Ana Souza"]
    assert [item["nome_completo"] for item in pela_matricula["itens"]] == ["Bruno Lima"]


def test_respostas_recebidas_sao_paginadas(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = responder_de_verdade(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas",
        headers=autenticar("SGQ001"),
        params={"tamanho": 1, "pagina": 2},
    ).json()

    assert corpo["total"] == 2
    assert len(corpo["itens"]) == 1


def test_colaborador_nao_ve_respostas_recebidas(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = responder_de_verdade(client, db, criar_usuario, criar_campanha, autenticar)

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas", headers=autenticar("000101")
    )

    assert resposta.status_code == 403


def test_hora_padrao_das_estacoes_e_oito_da_manha(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = campanha_vazia(db, criar_usuario, criar_campanha)

    client.post(
        f"/api/v1/campanhas/{campanha.id}/estacoes/padrao",
        headers=autenticar("SGQ001"),
        json={},
    )

    primeiro = db.query(DesafioDiario).filter_by(campanha_id=campanha.id, dia=1).one()
    assert primeiro.liberar_em.astimezone(FUSO_LOCAL).time() == time(8, 0)
    # Gravado em UTC (seção 2): 8h em São Paulo são 11h UTC.
    assert primeiro.liberar_em.astimezone(UTC).time() == time(11, 0)
