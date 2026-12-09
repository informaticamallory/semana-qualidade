"""Ranking, desempate, conquistas e homologação (seções 14, 15 e 16)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import (
    Campanha,
    Conquista,
    ConquistaUsuario,
    Estacao,
    LancamentoPonto,
    LogAuditoria,
    Notificacao,
    OrigemPonto,
    Passaporte,
    PerfilUsuario,
    ProgressoEstacao,
    RankingHomologado,
    Resposta,
    Setor,
    TipoQuestao,
)
from app.services import ranking as servico
from tests.test_respostas import (
    adicionar_questao,
    estacao_de,
    id_correta,
    id_errada,
    publicar,
)

_sequencia_referencia = 0


def lancar(
    db: Session,
    campanha_id: int,
    usuario_id: int,
    pontos: str,
    *,
    origem: OrigemPonto = OrigemPonto.QUESTAO,
    resposta_id: int | None = None,
    sugestao_id: int | None = None,
) -> None:
    """Lança pontos direto no ledger, para montar cenários de desempate.

    ``resposta_id`` e ``sugestao_id`` ficam vazios por padrão: a classificação
    por natureza usa ``origem``, e preencher vínculos com linhas inexistentes
    violaria a chave estrangeira. Só o lançamento de AJUSTE precisa apontar
    para o que está corrigindo.
    """
    global _sequencia_referencia
    _sequencia_referencia += 1

    db.add(
        LancamentoPonto(
            campanha_id=campanha_id,
            usuario_id=usuario_id,
            origem=origem,
            referencia_id=_sequencia_referencia,
            pontos=Decimal(pontos),
            descricao="Lançamento de teste",
            resposta_id=resposta_id,
            sugestao_id=sugestao_id,
            criado_em=agora_utc(),
        )
    )
    db.commit()


def concluir_passaporte(db: Session, campanha_id: int, usuario_id: int, quando) -> None:
    passaporte = (
        db.query(Passaporte).filter_by(campanha_id=campanha_id, usuario_id=usuario_id).one()
    )
    passaporte.concluido_em = quando
    db.commit()


def preparar(client: TestClient, db: Session, criar_usuario, criar_campanha, autenticar):
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True, hora_local=0)
    publicar(client, campanha.id, autenticar("SGQ001"))
    return campanha


# --------------------------------------------------------------------------
# Ordenação e desempate
# --------------------------------------------------------------------------
def test_ranking_ordena_por_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    primeiro = criar_usuario(matricula="0001", nome="Ana Souza")
    segundo = criar_usuario(matricula="0002", nome="Bruno Lima")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lancar(db, campanha.id, primeiro.id, "30.00")
    lancar(db, campanha.id, segundo.id, "80.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert corpo["itens"][0]["participante"]["nome_completo"] == "Bruno Lima"
    assert corpo["itens"][0]["posicao"] == 1
    assert corpo["itens"][1]["posicao"] == 2


def concluir_estacao(db: Session, campanha_id: int, usuario_id: int, estacao_id: int) -> None:
    db.add(
        ProgressoEstacao(
            campanha_id=campanha_id,
            usuario_id=usuario_id,
            estacao_id=estacao_id,
            iniciado_em=agora_utc(),
            concluido_em=agora_utc(),
        )
    )
    db.commit()


def test_desempate_por_estacoes_concluidas(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Dossiê SDQ26, critério 1 depois dos pontos: mais estações concluídas."""
    mais = criar_usuario(matricula="0001", nome="Duas Estações")
    menos = criar_usuario(matricula="0002", nome="Uma Estação")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0, com_questoes=True)
    publicar(client, campanha.id, autenticar("SGQ001"))
    primeira, segunda = estacao_de(db, campanha.id, 1), estacao_de(db, campanha.id, 2)

    lancar(db, campanha.id, menos.id, "50.00")
    lancar(db, campanha.id, mais.id, "50.00")
    concluir_estacao(db, campanha.id, menos.id, primeira.id)
    concluir_estacao(db, campanha.id, mais.id, primeira.id)
    concluir_estacao(db, campanha.id, mais.id, segunda.id)

    linhas = servico.calcular(db, db.get(Campanha, campanha.id))

    assert [linha.usuario.nome_completo for linha in linhas[:2]] == [
        "Duas Estações",
        "Uma Estação",
    ]
    assert [linha.posicao for linha in linhas[:2]] == [1, 2]
    assert linhas[0].estacoes_concluidas == 2


def test_desempate_por_notas_maximas(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Critério seguinte: mais estações com a pontuação máxima ("100")."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0001", nome="Acertou Tudo")
    errou = criar_usuario(matricula="0002", nome="Errou e Ganhou Ajuste")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    for matricula, alternativa in (
        ("0001", id_correta(db, questao.id)),
        ("0002", id_errada(db, questao.id)),
    ):
        envio = client.post(
            f"/api/v1/jornada/questoes/{questao.id}/responder",
            headers=autenticar(matricula),
            json={"conteudo": {"alternativa_id": alternativa}},
        )
        assert envio.status_code == 201, envio.text
    # Mesmo total e mesma estação concluída; só a nota da estação difere.
    lancar(db, campanha.id, errou.id, "20.00", origem=OrigemPonto.AJUSTE)

    linhas = servico.calcular(db, db.get(Campanha, campanha.id))

    assert linhas[0].pontos_total == linhas[1].pontos_total == Decimal("20.00")
    assert [linha.usuario.nome_completo for linha in linhas[:2]] == [
        "Acertou Tudo",
        "Errou e Ganhou Ajuste",
    ]
    assert [linha.notas_maximas for linha in linhas[:2]] == [1, 0]
    assert [linha.posicao for linha in linhas[:2]] == [1, 2]


def test_quem_concluiu_primeiro_nao_desempata(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """O dossiê proíbe o critério de tempo: penalizaria os turnos da fábrica."""
    cedo = criar_usuario(matricula="0001", nome="Concluiu Cedo")
    tarde = criar_usuario(matricula="0002", nome="Concluiu Tarde")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lancar(db, campanha.id, cedo.id, "50.00")
    lancar(db, campanha.id, tarde.id, "50.00")
    agora = agora_utc()
    concluir_passaporte(db, campanha.id, tarde.id, agora)
    concluir_passaporte(db, campanha.id, cedo.id, agora - timedelta(hours=5))

    linhas = servico.calcular(db, db.get(Campanha, campanha.id))
    posicoes = {linha.usuario.nome_completo: linha.posicao for linha in linhas}

    assert posicoes["Concluiu Cedo"] == posicoes["Concluiu Tarde"] == 1


def test_natureza_do_ponto_nao_desempata(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Ponto de pergunta e ponto de sugestão valem o mesmo no desempate."""
    objetiva = criar_usuario(matricula="0001", nome="Objetiva")
    sugestiva = criar_usuario(matricula="0002", nome="Sugestiva")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lancar(db, campanha.id, objetiva.id, "70.00")
    lancar(db, campanha.id, objetiva.id, "30.00", origem=OrigemPonto.SUGESTAO)
    lancar(db, campanha.id, sugestiva.id, "40.00")
    lancar(db, campanha.id, sugestiva.id, "60.00", origem=OrigemPonto.SUGESTAO)

    linhas = servico.calcular(db, db.get(Campanha, campanha.id))
    posicoes = {linha.usuario.nome_completo: linha.posicao for linha in linhas}

    assert posicoes["Objetiva"] == posicoes["Sugestiva"] == 1


def test_empate_total_divide_a_colocacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.1, critério 4: persistindo o empate, mesma colocação."""
    um = criar_usuario(matricula="0001", nome="Empatado Um")
    dois = criar_usuario(matricula="0002", nome="Empatado Dois")
    tres = criar_usuario(matricula="0003", nome="Terceiro")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lancar(db, campanha.id, um.id, "50.00")
    lancar(db, campanha.id, dois.id, "50.00")
    lancar(db, campanha.id, tres.id, "20.00")

    linhas = servico.calcular(db, db.get(Campanha, campanha.id))
    posicoes = {linha.usuario.nome_completo: linha.posicao for linha in linhas}

    assert posicoes["Empatado Um"] == posicoes["Empatado Dois"] == 1
    # A posição seguinte pula o número correspondente.
    assert posicoes["Terceiro"] == 3


def test_ajuste_herda_a_natureza_do_que_corrige(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Um ajuste sobre resposta conta como objetivo no desempate.

    Sem isso, revisar uma nota mudaria o critério de desempate do participante.
    """
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123", nome="Ajustado")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="40.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    resposta = db.query(Resposta).filter_by(usuario_id=participante.id).one()

    lancar(
        db,
        campanha.id,
        participante.id,
        "10.00",
        origem=OrigemPonto.AJUSTE,
        resposta_id=resposta.id,
    )

    linha = servico.calcular(db, db.get(Campanha, campanha.id))[0]

    assert linha.pontos_total == Decimal("50.00")
    assert linha.pontos_objetivos == Decimal("50.00")
    assert linha.pontos_sugestoes == Decimal("0.00")


def test_participante_sem_pontos_aparece_no_ranking(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 14.2: o usuário precisa ver a própria posição real."""
    criar_usuario(matricula="0001", nome="Ana Souza")
    criar_usuario(matricula="0002", nome="Sem Pontos")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0002")
    ).json()

    assert corpo["minha_colocacao"] is not None
    assert corpo["minha_colocacao"]["pontos"] == "0.00"


def test_distancia_para_a_posicao_superior(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 14.1: 'faltam N pontos para alcançar a posição acima'."""
    lider = criar_usuario(matricula="0001", nome="Líder")
    seguidor = criar_usuario(matricula="0002", nome="Seguidor")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    lancar(db, campanha.id, lider.id, "100.00")
    lancar(db, campanha.id, seguidor.id, "65.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0002")
    ).json()

    assert corpo["minha_colocacao"]["posicao"] == 2
    assert corpo["minha_colocacao"]["posicao_acima"] == 1
    assert corpo["minha_colocacao"]["pontos_para_subir"] == "35.00"


def test_lider_nao_tem_distancia_para_subir(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    lider = criar_usuario(matricula="0001", nome="Líder")
    criar_usuario(matricula="0002", nome="Seguidor")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, lider.id, "100.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert corpo["minha_colocacao"]["posicao"] == 1
    assert corpo["minha_colocacao"]["pontos_para_subir"] is None


def test_podio_traz_os_tres_primeiros(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    usuarios = [
        criar_usuario(matricula=f"000{n}", nome=f"Participante {n}") for n in range(1, 6)
    ]
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    for indice, usuario in enumerate(usuarios):
        lancar(db, campanha.id, usuario.id, f"{100 - indice * 10}.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert len(corpo["podio"]) == 3
    assert corpo["podio"][0]["posicao"] == 1
    assert corpo["podio"][0]["eu"] is True


def test_podio_so_tem_quem_tem_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Decisão de 04/12/2026: com todo mundo zerado e empatado em 1º, o pódio
    listaria todos. Quem tem zero fica fora do pódio, mas continua na
    classificação e no telão."""
    ana = criar_usuario(matricula="0001", nome="Ana Souza")
    criar_usuario(matricula="0002", nome="Bruno Lima")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    zerado = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()
    assert zerado["podio"] == []
    assert {linha["posicao"] for linha in zerado["itens"]} == {1}
    assert len(zerado["itens"]) == zerado["total_participantes"] >= 2

    lancar(db, campanha.id, ana.id, "10.00")
    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()
    assert [linha["participante"]["id"] for linha in corpo["podio"]] == [ana.id]

    telao = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("0001")
    ).json()
    assert [linha["participante"]["id"] for linha in telao["podio"]] == [ana.id]
    no_telao = [linha["participante"]["id"] for linha in telao["podio"] + telao["demais"]]
    assert len(no_telao) == telao["total_participantes"]


# --------------------------------------------------------------------------
# Privacidade
# --------------------------------------------------------------------------
def test_ranking_nao_expoe_matricula(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seções 14.2 e 16: dado de cadastro não entra no ranking."""
    criar_usuario(matricula="0001", nome="Ana Souza")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert "matricula" not in str(corpo)
    assert set(corpo["itens"][0]["participante"]) == {
        "id",
        "nome_completo",
        "foto_url",
        "setor",
        "turno",
    }


def test_quem_oculta_a_foto_aparece_sem_ela(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 5.1: opção de ocultar a foto do ranking público."""
    participante = criar_usuario(matricula="0001", nome="Ana Souza")
    participante.foto_path = "fotos/1/qualquer.webp"
    participante.ocultar_foto_ranking = True
    db.commit()
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert corpo["itens"][0]["participante"]["foto_url"] is None


def test_setor_some_quando_a_campanha_desabilita(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    setor = Setor(nome="Produção", ativo=True)
    db.add(setor)
    db.commit()
    criar_usuario(matricula="0001", nome="Ana Souza", setor_id=setor.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    db.query(Campanha).filter_by(id=campanha.id).update({"exibe_setor_no_ranking": False})
    db.commit()

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0001")
    ).json()

    assert corpo["itens"][0]["participante"]["setor"] is None


def test_quem_nao_participa_nao_ve_o_ranking(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="0999", nome="De Fora")

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0999")
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Rankings por setor e turno
# --------------------------------------------------------------------------
def test_ranking_por_setor_filtra(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    producao = Setor(nome="Produção", ativo=True)
    qualidade = Setor(nome="Qualidade", ativo=True)
    db.add_all([producao, qualidade])
    db.commit()

    um = criar_usuario(matricula="0001", nome="Da Produção", setor_id=producao.id)
    dois = criar_usuario(matricula="0002", nome="Da Qualidade", setor_id=qualidade.id)
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, um.id, "10.00")
    lancar(db, campanha.id, dois.id, "90.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking",
        headers=autenticar("0001"),
        params={"escopo": "setor"},
    ).json()

    assert corpo["total_participantes"] == 1
    assert corpo["itens"][0]["participante"]["nome_completo"] == "Da Produção"


def test_ranking_por_setor_desabilitado_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="0001", nome="Ana Souza")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    db.query(Campanha).filter_by(id=campanha.id).update({"ranking_por_setor": False})
    db.commit()

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking",
        headers=autenticar("0001"),
        params={"escopo": "setor"},
    )

    assert resposta.status_code == 409


# --------------------------------------------------------------------------
# Conquistas
# --------------------------------------------------------------------------
def test_publicar_campanha_semeia_o_catalogo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)

    catalogo = db.query(Conquista).filter_by(campanha_id=campanha.id).all()

    assert len(catalogo) == 10
    codigos = {item.codigo for item in catalogo}
    assert codigos >= {"PRIMEIRO_PASSO", "IDEIA_EM_DESTAQUE"}
    # Um carimbo por estação (dossiê SDQ26, seção 7).
    assert codigos >= {
        f"CARIMBO_{atitude}"
        for atitude in ("PERCEBER", "FAZER", "DECIDIR", "AGIR", "AVALIAR", "MELHORAR")
    }


def test_campanha_sdq26_fica_so_com_os_carimbos(
    criar_usuario, criar_campanha, db: Session
) -> None:
    from app.services import conquistas

    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)

    desativadas = conquistas.manter_so_carimbos(db, campanha)
    db.commit()

    ativas = {
        item.codigo
        for item in db.query(Conquista).filter_by(campanha_id=campanha.id, ativa=True)
    }
    assert desativadas == 4
    assert ativas == conquistas.CODIGOS_CARIMBOS


def test_primeira_resposta_concede_medalhas(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    db.expire_all()
    obtidas = (
        db.query(ConquistaUsuario)
        .join(Conquista, Conquista.id == ConquistaUsuario.conquista_id)
        .filter(ConquistaUsuario.usuario_id == participante.id)
        .all()
    )
    codigos = {item.conquista.codigo for item in obtidas}

    assert "PRIMEIRO_PASSO" in codigos
    assert "PARTICIPACAO_EM_DIA" in codigos


def test_medalha_nao_soma_pontos_por_padrao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 14.7: medalhas são reconhecimento visual."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    db.expire_all()
    assert db.query(LancamentoPonto).filter_by(origem=OrigemPonto.CONQUISTA).count() == 0


def test_conquista_nao_e_concedida_duas_vezes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    primeira = adicionar_questao(db, campanha.id, estacao.id, titulo="Uma")
    segunda = adicionar_questao(db, campanha.id, estacao.id, titulo="Outra")
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("0123")

    for questao in (primeira, segunda):
        client.post(
            f"/api/v1/jornada/questoes/{questao.id}/responder",
            headers=cabecalho,
            json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
        )

    db.expire_all()
    primeiro_passo = (
        db.query(ConquistaUsuario)
        .join(Conquista, Conquista.id == ConquistaUsuario.conquista_id)
        .filter(
            ConquistaUsuario.usuario_id == participante.id,
            Conquista.codigo == "PRIMEIRO_PASSO",
        )
        .count()
    )
    assert primeiro_passo == 1


def test_conquista_gera_notificacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    medalhas = (
        db.query(Notificacao)
        .filter_by(usuario_id=participante.id)
        .filter(Notificacao.tipo == "MEDALHA_CONQUISTADA")
        .count()
    )
    assert medalhas >= 1


def test_minha_gamificacao_reune_os_numeros(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123", nome="Ana Souza")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id, pontos="20.00")
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("0123")

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    corpo = client.get("/api/v1/jornada/gamificacao", headers=cabecalho).json()

    assert corpo["pontos_confirmados"] == "20.00"
    assert corpo["pontos_hoje"] == "20.00"
    assert corpo["estacoes_concluidas"] == 1
    assert corpo["medalhas"] >= 2
    assert corpo["total_medalhas"] == 10
    assert corpo["posicao"] == 1


# --------------------------------------------------------------------------
# Notificações
# --------------------------------------------------------------------------
def test_listar_e_marcar_notificacoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("0123")

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=cabecalho,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )

    antes = client.get("/api/v1/jornada/notificacoes", headers=cabecalho).json()
    assert antes["nao_lidas"] >= 1

    client.post("/api/v1/jornada/notificacoes/ler-todas", headers=cabecalho)

    depois = client.get("/api/v1/jornada/notificacoes", headers=cabecalho).json()
    assert depois["nao_lidas"] == 0


def test_nao_leio_notificacao_de_outro(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    alvo = criar_usuario(matricula="0123")
    criar_usuario(matricula="0124")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(db, campanha.id, estacao.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    )
    notificacao = db.query(Notificacao).filter_by(usuario_id=alvo.id).first()

    resposta = client.post(
        f"/api/v1/jornada/notificacoes/{notificacao.id}/ler", headers=autenticar("0124")
    )

    assert resposta.status_code == 404


# --------------------------------------------------------------------------
# Telão
# --------------------------------------------------------------------------
def test_telao_traz_podio_sem_dado_administrativo(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    participante = criar_usuario(matricula="0001", nome="Ana Souza")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, participante.id, "90.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("0001")
    ).json()

    assert corpo["campanha"] == campanha.nome
    assert len(corpo["podio"]) >= 1
    assert "matricula" not in str(corpo)
    assert "observacao" not in str(corpo)


def test_telao_publico_dispensa_vinculo_com_a_campanha(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 16: modo público explicitamente habilitado pelo SGQ."""
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    criar_usuario(matricula="0999", nome="De Fora")

    bloqueado = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("0999")
    )
    assert bloqueado.status_code == 403

    db.query(Campanha).filter_by(id=campanha.id).update({"telao_publico": True})
    db.commit()

    liberado = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking/telao", headers=autenticar("0999")
    )
    assert liberado.status_code == 200


# --------------------------------------------------------------------------
# Homologação
# --------------------------------------------------------------------------
def test_homologar_bloqueado_com_avaliacoes_pendentes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=1, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db, campanha.id, estacao.id, tipo=TipoQuestao.DESCRITIVA, config={"min_caracteres": 5}
    )
    publicar(client, campanha.id, autenticar("SGQ001"))
    cabecalho = autenticar("SGQ001")

    client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"texto": "Uma proposta de melhoria."}},
    )

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/homologacao", headers=cabecalho
    ).json()
    assert prontidao["pronta"] is False
    assert prontidao["respostas_pendentes"] == 1

    resposta = client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)
    assert resposta.status_code == 409


def test_homologar_congela_a_classificacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    participante = criar_usuario(matricula="0001", nome="Ana Souza")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        com_questoes=True,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=3),
    )
    cabecalho = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho)
    lancar(db, campanha.id, participante.id, "90.00")

    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)

    resultado = client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)

    assert resultado.status_code == 200
    assert resultado.json()["posicoes_congeladas"] >= 1

    db.expire_all()
    assert db.get(Campanha, campanha.id).homologada is True
    congelado = db.query(RankingHomologado).filter_by(campanha_id=campanha.id).all()
    assert any(item.pontos_total == Decimal("90.00") for item in congelado)


def _campanha_encerrada_com_empate(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
):
    ana = criar_usuario(matricula="0001", nome="Ana Souza")
    bruno = criar_usuario(matricula="0002", nome="Bruno Lima")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        com_questoes=True,
        inicio=hoje_local() - timedelta(days=3),
    )
    cabecalho = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho)
    lancar(db, campanha.id, ana.id, "50.00")
    lancar(db, campanha.id, bruno.id, "50.00")
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)
    return campanha, ana, bruno, cabecalho


def test_empate_no_podio_exige_o_sorteio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Dossiê, critério final: persistindo o empate, sorteio no encerramento."""
    campanha, ana, bruno, cabecalho = _campanha_encerrada_com_empate(
        client, criar_usuario, criar_campanha, autenticar, db
    )

    prontidao = client.get(
        f"/api/v1/campanhas/{campanha.id}/homologacao", headers=cabecalho
    ).json()
    assert prontidao["pronta"] is True
    [empate] = prontidao["empates_no_podio"]
    assert empate["posicao"] == 1
    assert {pessoa["id"] for pessoa in empate["participantes"]} == {ana.id, bruno.id}

    sem_sorteio = client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)
    assert sem_sorteio.status_code == 409
    assert "sorteio" in sem_sorteio.json()["detail"]

    com_sorteio = client.post(
        f"/api/v1/campanhas/{campanha.id}/homologar",
        headers=cabecalho,
        json={"sorteios": [{"posicao": 1, "ordem": [bruno.id, ana.id]}]},
    )
    assert com_sorteio.status_code == 200, com_sorteio.text

    db.expire_all()
    congelado = {
        item.usuario_id: item
        for item in db.query(RankingHomologado).filter_by(campanha_id=campanha.id)
    }
    assert congelado[bruno.id].posicao == 1
    assert congelado[ana.id].posicao == 2
    assert congelado[bruno.id].desempate_por_sorteio is True

    registro = (
        db.query(LogAuditoria)
        .filter_by(acao="RANKING_HOMOLOGADO", entidade_id=campanha.id)
        .one()
    )
    assert registro.dados_novos == {"sorteios": [{"posicao": 1, "ordem": [bruno.id, ana.id]}]}

    final = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking-homologado", headers=cabecalho
    ).json()
    assert [linha["posicao"] for linha in final[:2]] == [1, 2]
    assert final[0]["desempate_por_sorteio"] is True


def test_sorteio_que_nao_bate_com_o_empate_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    campanha, ana, _, cabecalho = _campanha_encerrada_com_empate(
        client, criar_usuario, criar_campanha, autenticar, db
    )
    estranho = criar_usuario(matricula="0003", nome="Fora do Empate")

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/homologar",
        headers=cabecalho,
        json={"sorteios": [{"posicao": 1, "ordem": [ana.id, estranho.id]}]},
    )

    assert resposta.status_code == 409
    db.expire_all()
    assert db.get(Campanha, campanha.id).homologada is False


def test_empate_sem_pontos_nao_pede_sorteio(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Dividir a colocação com zero ponto não decide prêmio."""
    criar_usuario(matricula="0001", nome="Ana Souza")
    criar_usuario(matricula="0002", nome="Bruno Lima")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        com_questoes=True,
        inicio=hoje_local() - timedelta(days=3),
    )
    cabecalho = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)

    resposta = client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)

    assert resposta.status_code == 200, resposta.text


def test_homologado_bloqueia_ajuste_de_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.2: depois da homologação a pontuação não muda."""
    participante = criar_usuario(matricula="0001", nome="Ana Souza")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        com_questoes=True,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=3),
    )
    cabecalho = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        headers=cabecalho,
        json={
            "usuario_id": participante.id,
            "pontos": "10",
            "motivo": "Tentativa depois da homologação.",
        },
    )

    assert resposta.status_code == 409


def test_somente_admin_reabre_o_ranking(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    criar_usuario(matricula="0001", nome="Ana Souza")
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="ADM001", perfil=PerfilUsuario.ADMIN)
    campanha = criar_campanha(
        gestor,
        estacoes=1,
        com_questoes=True,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=3),
    )
    cabecalho = autenticar("SGQ001")
    publicar(client, campanha.id, cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/homologar", headers=cabecalho)

    pelo_gestor = client.post(
        f"/api/v1/campanhas/{campanha.id}/reabrir-ranking", headers=cabecalho
    )
    pelo_admin = client.post(
        f"/api/v1/campanhas/{campanha.id}/reabrir-ranking", headers=autenticar("ADM001")
    )

    assert pelo_gestor.status_code == 403
    assert pelo_admin.status_code == 200

    db.expire_all()
    assert db.get(Campanha, campanha.id).homologada is False


def test_fotografia_vira_posicao_anterior(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 14.2: indicador de evolução de posição."""
    um = criar_usuario(matricula="0001", nome="Primeiro")
    dois = criar_usuario(matricula="0002", nome="Segundo")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    lancar(db, campanha.id, um.id, "100.00")
    lancar(db, campanha.id, dois.id, "10.00")

    client.post(
        f"/api/v1/campanhas/{campanha.id}/ranking/fotografar", headers=autenticar("SGQ001")
    )

    # O segundo ultrapassa.
    lancar(db, campanha.id, dois.id, "200.00")

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/ranking", headers=autenticar("0002")
    ).json()
    linha = next(item for item in corpo["itens"] if item["eu"])

    assert linha["posicao"] == 1
    assert linha["posicao_anterior"] == 2
    assert linha["variacao"] == 1


def test_estacoes_ativas_contam_no_passaporte(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Estação desativada não trava a conclusão da jornada."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    primeira = estacao_de(db, campanha.id, 1)
    segunda = estacao_de(db, campanha.id, 2)
    questao = adicionar_questao(db, campanha.id, primeira.id)
    adicionar_questao(db, campanha.id, segunda.id)
    publicar(client, campanha.id, autenticar("SGQ001"))

    db.query(Estacao).filter_by(id=segunda.id).update({"ativa": False})
    db.commit()

    corpo = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        headers=autenticar("0123"),
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
    ).json()

    assert corpo["jornada_concluida"] is True


def test_ranking_ao_vivo_nao_segura_conexao_do_banco(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Com a tela aberta, nenhuma conexão fica presa (travou a migração 0022)."""
    from app.db.session import engine

    criar_usuario(matricula="0001", nome="Ana Souza")
    campanha = preparar(client, db, criar_usuario, criar_campanha, autenticar)
    db.close()
    url = f"/api/v1/campanhas/{campanha.id}/ranking/stream"

    with client.stream("GET", url, headers=autenticar("0001")) as resposta:
        primeiro_evento = next(
            linha for linha in resposta.iter_lines() if linha.startswith("data:")
        )
        presas = engine.pool.checkedout()

    assert "assinatura" in primeiro_evento
    assert presas == 0
