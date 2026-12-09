"""Estações-jogo pela API: partida única, servidor decide, nada de gabarito na tela."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import (
    AtitudeEstacao,
    Campanha,
    Estacao,
    LancamentoPonto,
    Partida,
    PerfilUsuario,
    PoliticaAtraso,
    ProgressoEstacao,
    Questao,
    RankingHomologado,
    Resposta,
    TipoQuestao,
)
from app.services import conteudo_sdq26, ranking
from app.services.conteudo_sdq26 import ler
from tests.test_jogos import fora
from tests.test_ranking import lancar
from tests.test_respostas import publicar


def preparar(client, db, criar_usuario, criar_campanha, autenticar, *participantes: str):
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    for matricula in participantes or ("0123",):
        criar_usuario(matricula=matricula, nome=f"Participante {matricula}")
    campanha = criar_campanha(
        gestor, estacoes=6, hora_local=0, inicio=hoje_local() - timedelta(days=6)
    )
    campanha.politica_atraso = PoliticaAtraso.SEM_REDUCAO
    conteudo_sdq26.carregar_estacoes(db, campanha)
    db.commit()
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha


def estacao(db: Session, campanha: Campanha, atitude: AtitudeEstacao) -> Estacao:
    return db.query(Estacao).filter_by(campanha_id=campanha.id, atitude=atitude).one()


def comecar(client, estacao_id: int, cabecalho: dict):
    return client.post(f"/api/v1/jornada/estacoes/{estacao_id}/comecar", headers=cabecalho)


def jogar(client, estacao_id: int, cabecalho: dict, **acao):
    return client.post(
        f"/api/v1/jornada/estacoes/{estacao_id}/jogada", headers=cabecalho, json={"acao": acao}
    )


def centros(codigo: str) -> list[tuple[float, float]]:
    cena = next(c for c in ler("perceber")["cenas"] if c["codigo"] == codigo)
    return [
        (x + largura / 2, y + altura / 2) for x, y, largura, altura in
        (erro["retangulo"] for erro in cena["erros"])
    ]


def test_comecar_o_jogo_nao_revela_o_gabarito(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    perceber = estacao(db, campanha, AtitudeEstacao.PERCEBER)
    cabecalho = autenticar("0123")

    resposta = comecar(client, perceber.id, cabecalho)
    pagina = client.get(f"/api/v1/jornada/estacoes/{perceber.id}", headers=cabecalho)

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["jogo"]["etapa"] == "escolher_cena"
    for texto in (resposta.text, pagina.text):
        assert "retangulo" not in texto
        assert "Copo trincado" not in texto
    assert pagina.json()["itens"][0]["questao"]["tipo"] == "CENA_COM_ERROS"


def test_jogo_completo_grava_pontos_e_conclui_a_estacao(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    perceber = estacao(db, campanha, AtitudeEstacao.PERCEBER)
    cabecalho = autenticar("0123")
    comecar(client, perceber.id, cabecalho)
    jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena="fabrica")

    ultima = None
    for x, y in centros("fabrica"):
        ultima = jogar(client, perceber.id, cabecalho, tipo="clique", x=x, y=y)
        assert ultima.status_code == 200, ultima.text
        assert ultima.json()["retorno"]["resultado"] == "encontrou"

    corpo = ultima.json()
    assert corpo["encerrada"] is True
    assert Decimal(corpo["pontos"]) == Decimal("100")
    assert corpo["estacao_concluida"] is True
    assert corpo["jogo"]["etapa"] == "fim"

    resposta = db.query(Resposta).filter_by(estacao_id=perceber.id).one()
    assert resposta.pontuacao_final == Decimal("100.00")
    assert resposta.detalhe_correcao["erros_encontrados"] == 7
    assert db.query(LancamentoPonto).one().pontos == Decimal("100.00")
    assert db.query(Partida).one().motivo_fim == "concluida"

    depois = jogar(client, perceber.id, cabecalho, tipo="clique", x=10, y=10)
    assert depois.status_code == 409


def test_olhar_carimba_o_passaporte_ao_escolher_a_cena(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Só o passaporte: a estação em si continua em andamento até o fim do jogo."""
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    perceber = estacao(db, campanha, AtitudeEstacao.PERCEBER)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    cabecalho = autenticar("0123")

    def situacao(estacao_id: int) -> str:
        passaporte = client.get("/api/v1/jornada/passaporte", headers=cabecalho).json()
        ordem = db.get(Estacao, estacao_id).ordem
        return next(e for e in passaporte["estacoes"] if e["ordem"] == ordem)["status"]

    comecar(client, perceber.id, cabecalho)
    assert situacao(perceber.id) != "CONCLUIDA"  # abriu, mas não escolheu a cena

    jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena="escritorio")
    passaporte = client.get("/api/v1/jornada/passaporte", headers=cabecalho).json()
    assert situacao(perceber.id) == "CONCLUIDA"
    assert passaporte["estacoes_concluidas"] == 1
    imagem = client.get("/api/v1/jornada/passaporte/imagem", headers=cabecalho)
    assert imagem.status_code == 200

    # Outro jogo com "cena" no estado (Caminhos da Decisão) não ganha o carimbo.
    comecar(client, decidir.id, cabecalho)
    assert situacao(decidir.id) != "CONCLUIDA"

    # A estação em si só conclui no fim do jogo.
    progresso = db.query(ProgressoEstacao).filter_by(estacao_id=perceber.id).one()
    assert progresso.concluido_em is None
    pagina = client.get(f"/api/v1/jornada/estacoes/{perceber.id}", headers=cabecalho).json()
    assert pagina["partida"]["jogo"]["etapa"] == "jogando"


def test_olhar_pela_api_grava_o_desconto_e_os_dificeis(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    perceber = estacao(db, campanha, AtitudeEstacao.PERCEBER)
    cabecalho = autenticar("0123")
    comecar(client, perceber.id, cabecalho)
    jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena="escritorio")

    x_livre, y_livre = fora(ler("perceber"), "escritorio")
    errou = jogar(client, perceber.id, cabecalho, tipo="clique", x=x_livre, y=y_livre)
    assert errou.json()["retorno"]["resultado"] == "errou"
    for indice, (x, y) in enumerate(centros("escritorio")):
        if indice == 2:  # deixa passar a pasta pessoal (difícil)
            continue
        # "pontos" vindo do navegador é ignorado: quem calcula é o servidor.
        jogar(client, perceber.id, cabecalho, tipo="clique", x=x, y=y, pontos=100)
    fim = jogar(client, perceber.id, cabecalho, tipo="finalizar")

    assert Decimal(fim.json()["pontos"]) == Decimal("79.30")
    resposta = db.query(Resposta).filter_by(estacao_id=perceber.id).one()
    assert resposta.pontuacao_final == Decimal("79.30")
    detalhe = resposta.detalhe_correcao
    assert detalhe["cliques_errados"] == 1
    assert detalhe["dificeis_encontrados"] == 2
    assert detalhe["dificeis_total"] == 3
    assert detalhe["motivo_fim"] == "finalizado_pelo_colaborador"
    assert db.query(LancamentoPonto).one().pontos == Decimal("79.30")


def test_pergunta_jogo_nao_vai_pela_rota_de_resposta(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    questao = (
        db.query(Questao).filter_by(campanha_id=campanha.id, tipo=TipoQuestao.CENA_COM_ERROS).one()
    )

    resposta = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"pontos": 100}},
    )

    assert resposta.status_code == 409
    assert db.query(Resposta).count() == 0


def test_jogar_sem_comecar_e_gestao_jogando_sao_recusados(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)

    sem_comecar = jogar(client, decidir.id, autenticar("0123"), tipo="escolher", opcao=1)
    gestor = jogar(client, decidir.id, autenticar("SGQ001"), tipo="escolher", opcao=1)

    assert sem_comecar.status_code == 409
    assert gestor.status_code == 403


def test_decidir_pela_api_soma_o_caminho(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    decidir = estacao(db, campanha, AtitudeEstacao.DECIDIR)
    cabecalho = autenticar("0123")
    comecar(client, decidir.id, cabecalho)
    conteudo = ler("decidir")

    def melhor(cena: str):
        """Clica na posição em que a tela mostra a opção de mais pontos."""
        db.expire_all()
        estado = db.query(Partida).filter_by(estacao_id=decidir.id).one().estado
        opcoes = conteudo["cenas"][cena]["opcoes"]
        original = max(range(len(opcoes)), key=lambda i: opcoes[i]["pontos"])
        return jogar(
            client, decidir.id, cabecalho, tipo="escolher",
            opcao=estado["ordens"][cena].index(original),
        )

    primeira = melhor("s1")
    melhor("s2")
    terceira = melhor("s3")

    assert primeira.json()["retorno"]["consequencia"]
    assert terceira.json()["encerrada"] is True
    assert Decimal(terceira.json()["pontos"]) == Decimal("100")
    assert terceira.json()["jogo"]["final"]["titulo"] == "Decisão de Qualidade"


IDEIA = {
    "onde": "Expedição",
    "problema": "Etiquetas parecidas causam troca de material.",
    "descricao": "Usar cores diferentes nas etiquetas de cada material.",
    "beneficios": ["QUALIDADE"],
}


def jogar_melhorar_inteiro(client, estacao_id: int, cabecalho: dict):
    """As 8 decisões dos 2 casos sorteados, todas certas de primeira."""
    from tests.test_jogos import posicao_certa

    conteudo = ler("melhorar")
    tela = client.get(f"/api/v1/jornada/estacoes/{estacao_id}", headers=cabecalho).json()
    jogo = tela["partida"]["jogo"]
    resposta = None
    while jogo["etapa"] != "fim":
        if jogo["etapa"] == "caso_concluido":
            resposta = jogar(client, estacao_id, cabecalho, tipo="proximo")
        else:
            resposta = jogar(
                client, estacao_id, cabecalho, tipo="escolher", opcao=posicao_certa(conteudo, jogo)
            )
        assert resposta.status_code == 200, resposta.text
        jogo = resposta.json()["jogo"]
    return resposta


def test_ideia_que_vale_sozinha_nao_conclui_melhorar(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    melhorar = estacao(db, campanha, AtitudeEstacao.MELHORAR)
    cabecalho = autenticar("0123")

    ideia = client.post("/api/v1/jornada/sugestoes", headers=cabecalho, json=IDEIA)
    assert ideia.status_code == 201, ideia.text
    assert ideia.json()["onde"] == "Expedição"

    # A ideia abre a partida, mas não conclui nem conta como iniciada: o que
    # vale é o jogo (a ideia é opcional).
    progresso = db.query(ProgressoEstacao).filter_by(estacao_id=melhorar.id).one()
    assert progresso.concluido_em is None
    assert db.query(Partida).filter_by(estacao_id=melhorar.id).count() == 1
    usuario_id = progresso.usuario_id
    assert ranking.estacoes_concluidas(db, campanha.id).get(usuario_id, 0) == 0

    inicio = comecar(client, melhorar.id, cabecalho)
    assert inicio.json()["jogo"]["etapa"] == "porques"
    # Jogo começado: já conta no desempate, como as demais.
    assert ranking.estacoes_concluidas(db, campanha.id)[usuario_id] == 1

    fim = jogar_melhorar_inteiro(client, melhorar.id, cabecalho)

    assert Decimal(fim.json()["pontos"]) == Decimal("100")
    db.refresh(progresso)
    assert progresso.concluido_em is not None


def test_jogo_sozinho_conclui_melhorar_e_a_ideia_e_opcional(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """Decisão da Qualidade (04/12/2026): a Ideia que Vale não é obrigatória."""
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    melhorar = estacao(db, campanha, AtitudeEstacao.MELHORAR)
    cabecalho = autenticar("0123")

    comecar(client, melhorar.id, cabecalho)
    progresso = db.query(ProgressoEstacao).filter_by(estacao_id=melhorar.id).one()
    usuario_id = progresso.usuario_id
    # Começou o jogo, sem ideia: já conta como iniciada (desempate e brinde).
    assert ranking.estacoes_concluidas(db, campanha.id)[usuario_id] == 1

    fim = jogar_melhorar_inteiro(client, melhorar.id, cabecalho)
    assert fim.json()["encerrada"] is True
    assert fim.json()["estacao_concluida"] is True

    db.refresh(progresso)
    assert progresso.concluido_em is not None
    pagina = client.get(f"/api/v1/jornada/estacoes/{melhorar.id}", headers=cabecalho).json()
    assert pagina["progresso"]["questoes_respondidas"] == 1
    assert pagina["progresso"]["questoes_obrigatorias"] == 1
    assert pagina["exige_sugestao"] is True  # a tela continua mostrando a ideia

    # Quem quiser ainda manda a ideia, e ela vale nota.
    ideia = client.post("/api/v1/jornada/sugestoes", headers=cabecalho, json=IDEIA)
    assert ideia.status_code == 201, ideia.text
    assert ideia.json()["pontuavel"] is True
    db.refresh(progresso)
    assert progresso.concluido_em is not None
    assert ranking.estacoes_concluidas(db, campanha.id)[usuario_id] == 1


def test_homologacao_fecha_partida_abandonada_com_o_ultimo_progresso(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    perceber = estacao(db, campanha, AtitudeEstacao.PERCEBER)
    agir = estacao(db, campanha, AtitudeEstacao.AGIR)
    cabecalho = autenticar("0123")

    comecar(client, perceber.id, cabecalho)
    jogar(client, perceber.id, cabecalho, tipo="escolher_cena", cena="fabrica")
    for x, y in centros("fabrica")[:2]:
        jogar(client, perceber.id, cabecalho, tipo="clique", x=x, y=y)
    comecar(client, agir.id, cabecalho)  # fechou a página no meio do relógio

    gestao = autenticar("SGQ001")
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=gestao)
    homologacao = client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=gestao)

    assert homologacao.status_code == 200, homologacao.text
    db.expire_all()
    [linha] = db.query(RankingHomologado).filter_by(campanha_id=campanha.id).all()
    # Copo trincado e caixa reprovada, médios: 4 de 12 = 33,3; Contra o Relógio sem fim = 0.
    assert linha.pontos_total == Decimal("33.30")
    assert linha.estacoes_concluidas == 2
    motivos = {partida.motivo_fim for partida in db.query(Partida)}
    assert motivos == {"abandonada"}


def test_gestao_testa_o_jogo_sem_gravar_nada(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    questao = (
        db.query(Questao)
        .filter_by(campanha_id=campanha.id, tipo=TipoQuestao.CAMINHOS_DECISAO)
        .one()
    )
    url = f"/api/v1/campanhas/{campanha.id}/questoes/{questao.id}/testar-jogo"
    gestao = autenticar("SGQ001")

    def escolher(estado: dict, original: int) -> dict:
        posicao = estado["ordens"][estado["cena"]].index(original)
        acao = {"tipo": "escolher", "opcao": posicao}
        return client.post(url, headers=gestao, json={"estado": estado, "acao": acao}).json()

    inicio = client.post(url, headers=gestao, json={}).json()
    meio = escolher(inicio["estado"], 2)  # corrigir sem identificar (15) → auditoria
    fim = escolher(meio["estado"], 0)  # explicar com sinceridade (30)

    assert fim["terminou"] is True
    assert Decimal(fim["pontos"]) == Decimal("45")
    assert db.query(Partida).count() == 0
    assert db.query(Resposta).count() == 0
    assert client.post(url, headers=autenticar("0123"), json={}).status_code == 403


def test_desempate_por_itens_afetados_no_relogio(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    campanha = preparar(
        client, db, criar_usuario, criar_campanha, autenticar, "0123", "0124"
    )
    agir = estacao(db, campanha, AtitudeEstacao.AGIR)
    questao = db.query(Questao).filter_by(estacao_id=agir.id).one()
    agora = agora_utc()
    usuarios = {}
    for matricula, itens in (("0123", 12.4), ("0124", 3.75)):
        cabecalho = autenticar(matricula)
        comecar(client, agir.id, cabecalho)
        partida = db.query(Partida).order_by(Partida.id.desc()).first()
        usuarios[matricula] = partida.usuario_id
        db.add(
            Resposta(
                campanha_id=campanha.id,
                usuario_id=partida.usuario_id,
                questao_id=questao.id,
                estacao_id=agir.id,
                questao_versao=1,
                conteudo={},
                enviado_em=agora,
                liberado_em=agora,
                politica_atraso=PoliticaAtraso.SEM_REDUCAO,
                pontuacao_maxima=Decimal("100.00"),
                detalhe_correcao={"itens_afetados": itens},
            )
        )
        lancar(db, campanha.id, partida.usuario_id, "90.00")
    db.commit()

    linhas = ranking.calcular(db, db.get(Campanha, campanha.id))

    assert [linha.usuario.id for linha in linhas] == [usuarios["0124"], usuarios["0123"]]
    assert linhas[0].itens_afetados == Decimal("3.75")
    assert [linha.posicao for linha in linhas] == [1, 2]


def test_respostas_da_gestao_mostram_o_resultado_do_jogo(
    client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar
) -> None:
    """O jogo vira uma linha legível, e a campanha sem desconto não mostra atraso."""
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    melhorar = estacao(db, campanha, AtitudeEstacao.MELHORAR)
    cabecalho = autenticar("0123")
    comecar(client, melhorar.id, cabecalho)
    jogar_melhorar_inteiro(client, melhorar.id, cabecalho)
    usuario_id = db.query(ProgressoEstacao).filter_by(estacao_id=melhorar.id).one().usuario_id

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas",
        headers=autenticar("SGQ001"),
        params={"usuario_id": usuario_id},
    ).json()

    [linha] = corpo["itens"]
    assert linha["usuario_id"] == usuario_id
    detalhe_casos = " e ".join(
        db.query(Partida).filter_by(estacao_id=melhorar.id).one().estado["casos"]
    )
    assert linha["resumo"] == f"8 de 8 decisões de primeira · casos {detalhe_casos}"
    assert linha["dias_atraso"] == 0
    outra_pessoa = client.get(
        f"/api/v1/campanhas/{campanha.id}/respostas",
        headers=autenticar("SGQ001"),
        params={"usuario_id": usuario_id + 999},
    ).json()
    assert outra_pessoa["total"] == 0
