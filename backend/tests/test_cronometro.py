"""Tempo por estação (07/12/2026): limite pela gestão, fim por tempo e desempate."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AtitudeEstacao, LogAuditoria, Partida, ProgressoEstacao, Resposta
from app.services import ranking
from app.services.conteudo_sdq26 import ler
from app.services.respostas import questoes_publicadas
from tests.test_partidas_jogo import comecar, estacao, jogar, preparar


def definir_tempo(client, campanha_id: int, estacao_id: int, cabecalho: dict, segundos):
    return client.put(
        f"/api/v1/campanhas/{campanha_id}/estacoes/{estacao_id}/tempo",
        headers=cabecalho,
        json={"segundos": segundos},
    )


def atrasar_relogio(db: Session, estacao_id: int, matricula_id: int, segundos: float) -> None:
    """Faz de conta que a partida começou ``segundos`` antes."""
    partida = db.query(Partida).filter_by(estacao_id=estacao_id, usuario_id=matricula_id).one()
    partida.cronometro_desde -= timedelta(seconds=segundos)
    partida.iniciada_em -= timedelta(seconds=segundos)
    db.commit()


def abrir(client, estacao_id: int, cabecalho: dict) -> dict:
    resposta = client.get(f"/api/v1/jornada/estacoes/{estacao_id}", headers=cabecalho)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def responder(client, questao, cabecalho: dict, certa: bool = True):
    alternativa = next(a for a in questao.alternativas if a.correta is certa)
    return client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": alternativa.id}},
    )


def test_gestao_define_o_tempo_e_participante_nao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    fazer = estacao(db, campanha, AtitudeEstacao.FAZER)
    gestao = autenticar("SGQ001")

    assert definir_tempo(client, campanha.id, fazer.id, autenticar("0123"), 60).status_code == 403
    assert definir_tempo(client, campanha.id, fazer.id, gestao, 5).status_code == 422
    # Sem o teto de 2 minutos: o gestor decide (8 min passa; 24 h + 1 s é erro).
    assert definir_tempo(client, campanha.id, fazer.id, gestao, 24 * 3600 + 1).status_code == 422
    oito_minutos = definir_tempo(client, campanha.id, fazer.id, gestao, 8 * 60)
    assert oito_minutos.status_code == 200, oito_minutos.text
    assert oito_minutos.json()["tempo_limite_segundos"] == 480
    db.query(LogAuditoria).filter_by(acao="TEMPO_DA_ESTACAO").delete()
    db.commit()

    resposta = definir_tempo(client, campanha.id, fazer.id, gestao, 90)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["tempo_limite_segundos"] == 90
    assert resposta.json()["tempo_travado"] is False
    log = db.query(LogAuditoria).filter_by(acao="TEMPO_DA_ESTACAO").one()
    assert log.dados_novos == {"tempo_limite_segundos": 90}

    # Começou uma partida: o tempo trava, para valer igual para todos.
    comecar(client, fazer.id, autenticar("0123"))
    travado = definir_tempo(client, campanha.id, fazer.id, gestao, 60)
    assert travado.status_code == 409
    assert "já tem partida" in travado.json()["detail"]
    lista = client.get(f"/api/v1/campanhas/{campanha.id}/estacoes", headers=gestao).json()
    assert next(e for e in lista if e["id"] == fazer.id)["tempo_travado"] is True


def test_perguntas_com_tempo_encerram_com_as_respondidas(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    fazer = estacao(db, campanha, AtitudeEstacao.FAZER)
    definir_tempo(client, campanha.id, fazer.id, autenticar("SGQ001"), 60)
    cabecalho = autenticar("0123")

    inicio = comecar(client, fazer.id, cabecalho).json()
    assert inicio["tempo_limite_segundos"] == 60
    assert 59 <= Decimal(inicio["tempo_restante"]) <= 60
    questoes = questoes_publicadas(db, fazer.id)
    assert responder(client, questoes[0], cabecalho).status_code == 201

    usuario_id = db.query(Partida).filter_by(estacao_id=fazer.id).one().usuario_id
    atrasar_relogio(db, fazer.id, usuario_id, 65)

    fora = responder(client, questoes[1], cabecalho)
    assert fora.status_code == 409
    assert "tempo" in fora.json()["detail"]

    tela = abrir(client, fazer.id, cabecalho)
    assert tela["partida"]["motivo_fim"] == "tempo_esgotado"
    assert tela["partida"]["tempo_esgotado"] is True
    assert tela["status"] == "CONCLUIDA"
    db.expire_all()
    assert db.query(Resposta).filter_by(estacao_id=fazer.id).count() == 1
    progresso = db.query(ProgressoEstacao).filter_by(estacao_id=fazer.id).one()
    assert progresso.concluido_em is not None


def test_jogo_com_tempo_vale_o_ultimo_progresso(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    definir_tempo(client, campanha.id, decidir.id, autenticar("SGQ001"), 30)
    cabecalho = autenticar("0123")
    comecar(client, decidir.id, cabecalho)

    partida = db.query(Partida).filter_by(estacao_id=decidir.id).one()
    # A melhor opção da 1ª cena (40 pontos), na posição em que a tela mostra.
    posicao = partida.estado["ordens"]["s1"].index(1)
    assert jogar(client, decidir.id, cabecalho, tipo="escolher", opcao=posicao).status_code == 200

    atrasar_relogio(db, decidir.id, partida.usuario_id, 40)
    fora = jogar(client, decidir.id, cabecalho, tipo="escolher", opcao=0)
    assert fora.status_code == 409

    tela = abrir(client, decidir.id, cabecalho)
    assert tela["partida"]["motivo_fim"] == "tempo_esgotado"
    db.expire_all()
    resposta = db.query(Resposta).filter_by(estacao_id=decidir.id).one()
    assert resposta.pontuacao_final == Decimal("40.00")
    assert resposta.detalhe_correcao["motivo_fim"] == "tempo_esgotado"
    partida = db.query(Partida).filter_by(estacao_id=decidir.id).one()
    assert partida.encerrada_em == partida.cronometro_desde + timedelta(seconds=30)


def test_sem_tempo_nada_muda(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    inicio = comecar(client, decidir.id, autenticar("0123")).json()

    assert inicio["tempo_limite_segundos"] is None
    assert inicio["tempo_restante"] is None
    assert db.query(Partida).one().cronometro_desde is None
    linhas = ranking.calcular(db, campanha)
    assert all(linha.tempo_segundos is None for linha in linhas)


def test_menos_tempo_desempata_quem_empatou_nos_pontos(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, "0123", "0456", "0789"
    )
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    fazer = estacao(db, campanha, AtitudeEstacao.FAZER)
    gestao = autenticar("SGQ001")
    definir_tempo(client, campanha.id, decidir.id, gestao, 120)
    definir_tempo(client, campanha.id, fazer.id, gestao, 60)
    conteudo = ler("decidir")

    def jogar_melhor(matricula: str, segundos_gastos: float) -> int:
        cabecalho = autenticar(matricula)
        comecar(client, decidir.id, cabecalho)
        partida = (
            db.query(Partida)
            .filter_by(estacao_id=decidir.id)
            .order_by(Partida.id.desc())
            .first()
        )
        usuario_id = partida.usuario_id
        atrasar_relogio(db, decidir.id, usuario_id, segundos_gastos)
        for cena in ("s1", "s2", "s3"):
            db.expire_all()
            estado = db.query(Partida).filter_by(
                estacao_id=decidir.id, usuario_id=usuario_id
            ).one().estado
            opcoes = conteudo["cenas"][cena]["opcoes"]
            melhor = max(range(len(opcoes)), key=lambda i: opcoes[i]["pontos"])
            jogo = jogar(
                client, decidir.id, cabecalho, tipo="escolher",
                opcao=estado["ordens"][cena].index(melhor),
            )
            assert jogo.status_code == 200, jogo.text
        return usuario_id

    lento = jogar_melhor("0123", 80)
    rapido = jogar_melhor("0456", 20)

    db.expire_all()
    linhas = {linha.usuario.id: linha for linha in ranking.calcular(db, campanha)}
    assert linhas[rapido].pontos_total == linhas[lento].pontos_total == Decimal("100.00")
    assert linhas[rapido].posicao == 1
    assert linhas[lento].posicao == 2
    # O Fazer (60 s) ninguém jogou: conta inteiro para os dois.
    assert Decimal("20") <= linhas[rapido].tempo_segundos - Decimal("60") < Decimal("25")
    assert Decimal("140") <= linhas[lento].tempo_segundos < Decimal("145")
    # Quem não jogou nada conta o tempo inteiro de todas as estações com tempo.
    parado = next(linha for linha in linhas.values() if linha.usuario.matricula == "0789")
    assert parado.tempo_segundos == Decimal("180.00")

    saida = client.get(f"/api/v1/campanhas/{campanha.id}/ranking", headers=gestao)
    assert saida.status_code == 200, saida.text
    primeiro = saida.json()["podio"][0]
    assert primeiro["participante"]["id"] == rapido
    assert Decimal(primeiro["tempo_segundos"]) == linhas[rapido].tempo_segundos


def test_melhoria_ideia_antes_do_jogo_nao_liga_o_relogio(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    from tests.test_partidas_jogo import IDEIA

    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    melhorar = estacao(db, campanha, AtitudeEstacao.MELHORAR)
    definir_tempo(client, campanha.id, melhorar.id, autenticar("SGQ001"), 60)
    cabecalho = autenticar("0123")

    ideia = client.post("/api/v1/jornada/sugestoes", headers=cabecalho, json=IDEIA)
    assert ideia.status_code == 201, ideia.text
    partida = db.query(Partida).filter_by(estacao_id=melhorar.id).one_or_none()
    if partida is not None:
        assert partida.cronometro_desde is None

    comecar(client, melhorar.id, cabecalho)
    db.expire_all()
    partida = db.query(Partida).filter_by(estacao_id=melhorar.id).one()
    assert partida.cronometro_desde is not None
    assert partida.tempo_limite_segundos == 60


def test_estacao_com_tempo_que_ainda_vai_abrir_fica_fora_da_soma(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Pedido de 08/12/2026: a estação de amanhã não soma tempo hoje."""
    from app.core.tempo import agora_utc
    from app.models import DesafioDiario
    from app.services import cronometro

    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    fazer = estacao(db, campanha, AtitudeEstacao.FAZER)
    gestao = autenticar("SGQ001")
    definir_tempo(client, campanha.id, decidir.id, gestao, 120)
    definir_tempo(client, campanha.id, fazer.id, gestao, 60)
    # O Fazer passa a abrir amanhã.
    desafio = db.query(DesafioDiario).filter_by(estacao_id=fazer.id).one()
    desafio.liberar_em = agora_utc() + timedelta(days=1)
    desafio.liberado_manualmente_em = None
    db.commit()

    linhas = ranking.calcular(db, campanha)
    assert cronometro.tempo_total_maximo(db, campanha.id) == Decimal("120.00")
    assert all(linha.tempo_segundos == Decimal("120.00") for linha in linhas)

    # Chegou o dia: aí sim entra, inteira para quem ainda não jogou.
    desafio.liberar_em = agora_utc() - timedelta(minutes=1)
    db.commit()
    assert cronometro.tempo_total_maximo(db, campanha.id) == Decimal("180.00")
    assert all(linha.tempo_segundos == Decimal("180.00") for linha in ranking.calcular(db, campanha))


def test_tempo_so_para_a_gestao_e_no_relatorio(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Pedido de 08/12/2026: o participante não vê o tempo; gestão e relatório veem."""
    from app.models import Usuario

    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    gestao = autenticar("SGQ001")
    definir_tempo(client, campanha.id, decidir.id, gestao, 120)
    url = f"/api/v1/campanhas/{campanha.id}/ranking"

    def tempos(cabecalho: dict) -> list:
        saida = client.get(url, headers=cabecalho)
        assert saida.status_code == 200, saida.text
        corpo = saida.json()
        return [linha["tempo_segundos"] for linha in corpo["podio"] + corpo["itens"]]

    assert tempos(gestao) and all(Decimal(t) == Decimal("120") for t in tempos(gestao))
    assert tempos(autenticar("0123")) and all(t is None for t in tempos(autenticar("0123")))
    telao = client.get(f"{url}/telao", headers=gestao).json()
    assert all(linha["tempo_segundos"] is None for linha in telao["podio"] + telao["demais"])

    # Gestor da Qualidade no modo colaborador (cabeçalho da sessão) vê como o
    # participante.
    assert db.query(Usuario).filter_by(matricula="SGQ001").one().pode_modo_colaborador
    no_modo = {**gestao, "X-Modo-Jornada": "colaborador"}
    assert tempos(no_modo) and all(t is None for t in tempos(no_modo))

    relatorio = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao", headers=gestao
    )
    assert relatorio.status_code == 200, relatorio.text
    assert relatorio.json()
    assert all(Decimal(linha["tempo_segundos"]) == Decimal("120") for linha in relatorio.json())

    planilha = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao.xlsx", headers=gestao
    )
    assert planilha.status_code == 200, planilha.text
    from io import BytesIO

    from openpyxl import load_workbook

    folha = load_workbook(BytesIO(planilha.content))["Participação"]
    cabecalhos = [celula.value for celula in folha[1]]
    coluna = cabecalhos.index("Tempo nas estações com tempo (segundos)")
    assert folha.cell(row=2, column=coluna + 1).value == 120
