"""Painel, relatórios, exportações e elegibilidade (seções 18.1, 20 e 21)."""

from __future__ import annotations

import io
from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc, hoje_local
from app.models import (
    Campanha,
    Estacao,
    Passaporte,
    PerfilUsuario,
    StatusSugestao,
    TipoQuestao,
    Usuario,
)
from app.services import relatorios
from tests.test_respostas import (
    adicionar_questao,
    estacao_de,
    id_correta,
    id_errada,
    publicar,
)

TIPO_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Qualquer um destes termos numa planilha exportada é vazamento (seção 20.5).
SEGREDOS = (
    "senha",
    "senha_hash",
    "hash",
    "codigo_ativacao",
    "código de ativação",
    "token",
    "refresh",
)


# --------------------------------------------------------------------------
# Cenário comum
# --------------------------------------------------------------------------
def montar_cenario(
    client: TestClient,
    db: Session,
    criar_usuario,
    criar_campanha,
    criar_setor,
    criar_turno,
    autenticar,
):
    """Campanha publicada com pessoas em situações diferentes.

    Ana responde certo, Bruno responde errado e Carla nunca começa: assim os
    três estados da jornada aparecem em todos os relatórios. São duas estações
    e só a primeira está liberada, para que responder não conclua a jornada
    sozinho — a conclusão fica sob controle de cada teste.
    """
    producao = criar_setor("Produção")
    qualidade = criar_setor("Qualidade")
    turno = criar_turno("1o Turno")

    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    ana = criar_usuario(
        matricula="000101", nome="Ana Souza", setor_id=producao.id, turno_id=turno.id
    )
    bruno = criar_usuario(
        matricula="000102", nome="Bruno Lima", setor_id=qualidade.id, turno_id=turno.id
    )
    carla = criar_usuario(matricula="000103", nome="Carla Dias", setor_id=producao.id)

    campanha = criar_campanha(gestor, estacoes=2, hora_local=0)
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db, campanha.id, estacao.id, pontos="30.00", titulo="Pergunta objetiva"
    )
    adicionar_questao(
        db,
        campanha.id,
        estacao_de(db, campanha.id, ordem=2).id,
        titulo="Pergunta da estação bloqueada",
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    url = f"/api/v1/jornada/questoes/{questao.id}/responder"
    envio = client.post(
        url,
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
        headers=autenticar("000101"),
    )
    assert envio.status_code == 201, envio.text

    envio = client.post(
        url,
        json={"conteudo": {"alternativa_id": id_errada(db, questao.id)}},
        headers=autenticar("000102"),
    )
    assert envio.status_code == 201, envio.text

    return campanha, {"gestor": gestor, "ana": ana, "bruno": bruno, "carla": carla}


def concluir(db: Session, campanha: Campanha, usuario: Usuario, quando=None) -> None:
    passaporte = (
        db.query(Passaporte)
        .filter_by(campanha_id=campanha.id, usuario_id=usuario.id)
        .one()
    )
    passaporte.concluido_em = quando or agora_utc()
    db.commit()


def abas(conteudo: bytes) -> dict[str, list[list]]:
    planilha = load_workbook(io.BytesIO(conteudo), data_only=True)
    return {
        nome: [list(linha) for linha in planilha[nome].iter_rows(values_only=True)]
        for nome in planilha.sheetnames
    }


# --------------------------------------------------------------------------
# Painel (seção 18.1)
# --------------------------------------------------------------------------
def test_painel_conta_inscritos_iniciantes_e_concluintes(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/painel", headers=autenticar("SGQ001")
    ).json()

    # Três inscritos: o gestor não participa e não entra nos indicadores.
    assert corpo["total_inscritos"] == 3
    assert corpo["total_iniciaram"] == 2
    assert corpo["total_concluiram"] == 1
    assert corpo["percentual_conclusao"] == 33
    assert corpo["respostas_recebidas"] == 2
    assert corpo["ativos_hoje"] == 2
    assert corpo["desafios_liberados"] == 1
    assert corpo["desafios_futuros"] == 1
    assert Decimal(corpo["pontos_distribuidos"]) == Decimal("30.00")


def test_painel_agrupa_por_setor_e_turno(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/painel", headers=autenticar("SGQ001")
    ).json()

    setores = {item["nome"]: item for item in corpo["por_setor"]}
    assert setores["Produção"]["inscritos"] == 2
    assert setores["Produção"]["iniciaram"] == 1
    assert setores["Qualidade"]["inscritos"] == 1
    # Todos os participantes têm setor; o gestor, sem setor, não entra.
    assert "Sem setor" not in setores

    turnos = {item["nome"]: item for item in corpo["por_turno"]}
    assert turnos["1o Turno"]["inscritos"] == 2
    # Carla não tem turno; o grupo existe, mas é nomeado.
    assert turnos["Sem turno"]["inscritos"] == 1


def test_painel_recusa_colaborador(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/painel", headers=autenticar("000101")
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Participação (seção 20.1)
# --------------------------------------------------------------------------
def test_relatorio_de_participacao_classifica_as_tres_situacoes(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao",
        headers=autenticar("SGQ001"),
    ).json()

    por_matricula = {linha["matricula"]: linha for linha in linhas}
    assert por_matricula["000101"]["situacao"] == "CONCLUIDA"
    assert por_matricula["000102"]["situacao"] == "EM_ANDAMENTO"
    assert por_matricula["000103"]["situacao"] == "NAO_INICIADA"
    assert por_matricula["000103"]["iniciado_em"] is None
    assert por_matricula["000101"]["setor"] == "Produção"


def test_relatorio_de_participacao_aceita_filtros(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    cabecalho = autenticar("SGQ001")

    por_setor = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao",
        params={"setor_id": pessoas["ana"].setor_id},
        headers=cabecalho,
    ).json()
    assert {linha["matricula"] for linha in por_setor} == {"000101", "000103"}

    por_situacao = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao",
        params={"situacao": "NAO_INICIADA"},
        headers=cabecalho,
    ).json()
    assert {linha["matricula"] for linha in por_situacao} == {"000103"}

    # Cartão "Iniciaram" do painel: em andamento e concluídos juntos.
    iniciaram = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao",
        params={"situacao": "INICIOU"},
        headers=cabecalho,
    ).json()
    assert {linha["matricula"] for linha in iniciaram} == {"000101", "000102"}


# --------------------------------------------------------------------------
# Respostas (seção 20.2)
# --------------------------------------------------------------------------
def test_relatorio_de_respostas_calcula_sobre_respostas_validas(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/respostas",
        headers=autenticar("SGQ001"),
    ).json()

    linha = next(item for item in linhas if item["questao"] == "Pergunta objetiva")
    assert linha["total_respostas"] == 2
    # O percentual vem acompanhado da base considerada (seção 20.2).
    assert linha["respostas_consideradas"] == 2
    assert linha["acertos"] == 1
    assert linha["percentual_acerto"] == 50
    assert linha["dificuldade"] == "MEDIA"

    escolhas = {item["texto"]: item for item in linha["alternativas"]}
    assert escolhas["Certa"]["escolhas"] == 1
    assert escolhas["Errada"]["escolhas"] == 1
    assert escolhas["Certa"]["percentual"] == 50


def test_relatorio_de_respostas_sem_respostas_nao_inventa_percentual(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    estacao = estacao_de(db, campanha.id)
    adicionar_questao(db, campanha.id, estacao.id, titulo="Ninguém respondeu")

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/respostas",
        headers=autenticar("SGQ001"),
    ).json()

    linha = next(item for item in linhas if item["questao"] == "Ninguém respondeu")
    assert linha["respostas_consideradas"] == 0
    assert linha["percentual_acerto"] is None
    assert linha["dificuldade"] == "SEM_BASE"


def test_relatorio_nao_classifica_resposta_aberta(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """Texto livre nunca recebe certo ou errado automático (seções 10.2 e 20.2)."""
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    estacao = estacao_de(db, campanha.id)
    descritiva = adicionar_questao(
        db,
        campanha.id,
        estacao.id,
        tipo=TipoQuestao.DESCRITIVA,
        titulo="Conte um caso",
        pontos="40.00",
    )

    envio = client.post(
        f"/api/v1/jornada/questoes/{descritiva.id}/responder",
        json={"conteudo": {"texto": "Revisei o checklist antes de liberar o lote."}},
        headers=autenticar("000101"),
    )
    assert envio.status_code == 201, envio.text

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/respostas",
        headers=autenticar("SGQ001"),
    ).json()

    linha = next(item for item in linhas if item["questao"] == "Conte um caso")
    assert linha["correcao_automatica"] is False
    assert linha["percentual_acerto"] is None
    assert linha["acertos"] == 0
    # Ainda pendente de avaliação: não entra em nenhuma média.
    assert linha["respostas_consideradas"] == 0
    assert linha["textos"] == ["Revisei o checklist antes de liberar o lote."]


# --------------------------------------------------------------------------
# Pontuação (seção 20.3)
# --------------------------------------------------------------------------
def test_relatorio_de_pontuacao_mostra_a_memoria_de_calculo(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """Seção 9.4: 30 pontos com dois dias de atraso rendem 10."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000101", nome="Ana Souza")

    campanha = criar_campanha(
        gestor,
        estacoes=1,
        hora_local=0,
        inicio=hoje_local() - timedelta(days=2),
    )
    estacao = estacao_de(db, campanha.id)
    questao = adicionar_questao(
        db, campanha.id, estacao.id, pontos="30.00", titulo="Pergunta atrasada"
    )
    publicar(client, campanha.id, autenticar("SGQ001"))

    envio = client.post(
        f"/api/v1/jornada/questoes/{questao.id}/responder",
        json={"conteudo": {"alternativa_id": id_correta(db, questao.id)}},
        headers=autenticar("000101"),
    )
    assert envio.status_code == 201, envio.text

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/pontuacao",
        headers=autenticar("SGQ001"),
    ).json()

    linha = next(item for item in linhas if item["matricula"] == "000101")
    assert linha["origem"] == "Desafio"
    assert linha["descricao"] == "Pergunta atrasada"
    assert Decimal(linha["pontuacao_original"]) == Decimal("30.00")
    assert linha["dias_atraso"] == 2
    assert Decimal(linha["fator_reducao"]).quantize(Decimal("0.0001")) == Decimal(
        "0.3333"
    )
    assert Decimal(linha["pontuacao_final"]) == Decimal("10.00")
    assert linha["posicao"] is not None


def test_relatorio_de_pontuacao_fecha_com_o_total(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """Somar as linhas de um participante dá o total dele.

    Um ajuste manual não altera o lançamento original: entra como linha nova.
    Se o relatório ignorasse essas linhas, a soma não bateria com o ranking.
    """
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    cabecalho = autenticar("SGQ001")

    ajuste = client.post(
        f"/api/v1/campanhas/{campanha.id}/pontuacao/ajuste",
        json={
            "usuario_id": pessoas["ana"].id,
            "pontos": "-5.00",
            "motivo": "Correção acordada com o setor.",
        },
        headers=cabecalho,
    )
    assert ajuste.status_code in (200, 201), ajuste.text

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/pontuacao", headers=cabecalho
    ).json()

    da_ana = [linha for linha in linhas if linha["matricula"] == "000101"]
    assert "Ajuste manual" in {linha["origem"] for linha in da_ana}

    soma = sum(Decimal(linha["pontuacao_final"]) for linha in da_ana)
    assert soma == Decimal(da_ana[0]["total_acumulado"])
    assert soma == Decimal("25.00")


# --------------------------------------------------------------------------
# Sugestões (seção 20.4)
# --------------------------------------------------------------------------
def test_relatorio_de_sugestoes_traz_autor_avaliador_e_calculo(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    cabecalho_gestor = autenticar("SGQ001")

    envio = client.post(
        "/api/v1/jornada/sugestoes",
        json={
            "descricao": "Revisar o checklist de liberação de lote a cada turno.",
            "beneficios": ["EVITAR_ERROS"],
        },
        headers=autenticar("000101"),
    )
    assert envio.status_code == 201, envio.text
    sugestao_id = envio.json()["id"]

    avaliacao = client.post(
        f"/api/v1/campanhas/{campanha.id}/sugestoes/{sugestao_id}/avaliar",
        json={
            "nota": "50.00",
            "status": "SELECIONADA",
            "destaque": True,
            "justificativa": "Aplicável de imediato.",
        },
        headers=cabecalho_gestor,
    )
    assert avaliacao.status_code == 200, avaliacao.text

    linhas = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/sugestoes",
        headers=cabecalho_gestor,
    ).json()

    linha = next(item for item in linhas if item["matricula"] == "000101")
    assert linha["status"] == "SELECIONADA"
    assert linha["destaque"] is True
    assert linha["avaliador"] is not None
    assert Decimal(linha["nota_original"]) == Decimal("50.00")
    assert linha["justificativa"] == "Aplicável de imediato."

    pendentes = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/sugestoes",
        params={"status": StatusSugestao.RECEBIDA.value},
        headers=cabecalho_gestor,
    ).json()
    assert pendentes == []


# --------------------------------------------------------------------------
# Exportações (seção 20.5)
# --------------------------------------------------------------------------
def test_exportacoes_nao_levam_senhas_nem_codigos(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """Varre toda célula de toda aba procurando qualquer segredo."""
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])
    cabecalho = autenticar("SGQ001")

    caminhos = [
        "relatorios/participacao.xlsx",
        "relatorios/respostas.xlsx",
        "relatorios/pontuacao.xlsx",
        "relatorios/sugestoes.xlsx",
        "premiacao/elegiveis.xlsx",
    ]

    for caminho in caminhos:
        resposta = client.get(
            f"/api/v1/campanhas/{campanha.id}/{caminho}", headers=cabecalho
        )
        assert resposta.status_code == 200, f"{caminho}: {resposta.text}"
        assert resposta.headers["content-type"] == TIPO_EXCEL
        assert "attachment" in resposta.headers["content-disposition"]

        for nome, linhas in abas(resposta.content).items():
            texto = " ".join(
                str(celula).lower()
                for linha in linhas
                for celula in linha
                if celula is not None
            )
            for segredo in SEGREDOS:
                assert segredo not in texto, f"{caminho} / {nome} contém '{segredo}'"


def test_exportacao_de_participacao_tem_uma_linha_por_inscrito(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/participacao.xlsx",
        headers=autenticar("SGQ001"),
    )

    planilha = abas(resposta.content)
    assert "Sobre" in planilha
    assert planilha["Sobre"][1][1] == campanha.nome

    linhas = planilha["Participação"]
    assert linhas[0][0] == "Nome"
    assert len(linhas) == 4  # cabeçalho + três participantes (o gestor não entra)
    assert {linha[1] for linha in linhas[1:]} == {
        "000101",
        "000102",
        "000103",
    }


def test_exportacao_recusa_colaborador(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/pontuacao.xlsx",
        headers=autenticar("000101"),
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Elegibilidade (seção 21)
# --------------------------------------------------------------------------
def test_elegivel_e_quem_concluiu_dentro_do_periodo(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/premiacao/elegiveis",
        headers=autenticar("SGQ001"),
    ).json()

    assert corpo["resumo"]["elegiveis"] == 1
    # Bruno e Carla; o gestor não concorre à premiação.
    assert corpo["resumo"]["nao_elegiveis"] == 2
    assert "SGQ001" not in {linha["matricula"] for linha in corpo["itens"]}

    por_matricula = {linha["matricula"]: linha for linha in corpo["itens"]}
    assert por_matricula["000101"]["elegivel"] is True
    assert por_matricula["000102"]["elegivel"] is False
    assert "não concluída" in por_matricula["000102"]["motivo"].lower()


def test_conclusao_fora_do_periodo_nao_e_elegivel(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"], agora_utc() + timedelta(days=30))

    linhas = relatorios.elegiveis(db, db.get(Campanha, campanha.id))

    ana = next(linha for linha in linhas if linha.matricula == "000101")
    assert ana.elegivel is False
    assert "fora do período" in ana.motivo


def test_elegibilidade_nao_exige_pontuacao_minima(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """Concluir basta; pontuação não entra no critério (seção 21)."""
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["carla"])

    linhas = relatorios.elegiveis(db, db.get(Campanha, campanha.id))

    carla = next(linha for linha in linhas if linha.matricula == "000103")
    assert carla.pontos == Decimal("0.00")
    assert carla.elegivel is True


def test_participante_consulta_a_propria_elegibilidade(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    corpo = client.get(
        "/api/v1/jornada/elegibilidade", headers=autenticar("000101")
    ).json()

    assert corpo["elegivel"] is True
    assert corpo["total_estacoes"] == 2
    assert corpo["concluido_em"] is not None

    pendente = client.get(
        "/api/v1/jornada/elegibilidade", headers=autenticar("000102")
    ).json()
    assert pendente["elegivel"] is False
    assert pendente["motivo"]


def test_lista_de_elegiveis_pode_ser_filtrada(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    corpo = client.get(
        f"/api/v1/campanhas/{campanha.id}/premiacao/elegiveis",
        params={"somente_elegiveis": "true"},
        headers=autenticar("SGQ001"),
    ).json()

    assert [linha["matricula"] for linha in corpo["itens"]] == ["000101"]
    # O resumo continua contando todos os participantes, mesmo com a lista filtrada.
    assert corpo["resumo"]["total"] == 3


def test_uma_participacao_elegivel_por_matricula(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    """A unicidade do passaporte garante uma linha por pessoa (seção 21)."""
    campanha, pessoas = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    concluir(db, campanha, pessoas["ana"])

    linhas = relatorios.elegiveis(db, db.get(Campanha, campanha.id))
    matriculas = [linha.matricula for linha in linhas]

    assert len(matriculas) == len(set(matriculas))


def test_total_de_estacoes_ignora_estacao_inativa(
    client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
) -> None:
    campanha, _ = montar_cenario(
        client, db, criar_usuario, criar_campanha, criar_setor, criar_turno, autenticar
    )
    db.add(
        Estacao(
            campanha_id=campanha.id,
            ordem=9,
            nome="Estação desativada",
            atitude=estacao_de(db, campanha.id).atitude,
            ativa=False,
        )
    )
    db.commit()

    linhas = relatorios.participacao(db, db.get(Campanha, campanha.id))

    assert {linha.total_estacoes for linha in linhas} == {2}
