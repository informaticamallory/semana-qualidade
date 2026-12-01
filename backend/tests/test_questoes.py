"""Banco de questões: validação por tipo, versionamento e sigilo do gabarito."""

from __future__ import annotations

import io
import json
from decimal import Decimal

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import (
    PerfilUsuario,
    PoliticaAtraso,
    Questao,
    Resposta,
    StatusConteudo,
)

# Palavras que jamais podem aparecer no payload entregue ao participante.
MARCAS_DE_GABARITO = ("correta", "posicao_correta", "peso", "explicacao", "feedback")


def imagem_png(largura: int = 800, altura: int = 600) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), "slategray").save(buffer, format="PNG")
    return buffer.getvalue()


def base_questao(**ajustes) -> dict:
    corpo = {
        "tipo": "MULTIPLA_ESCOLHA",
        "titulo": "Qual revisão utilizar?",
        "enunciado": "Você encontrou três versões da instrução. Qual deve utilizar?",
        "pontuacao_maxima": "20.00",
        "alternativas": [
            {"texto": "Revisão 01", "correta": False},
            {"texto": "Revisão 02", "correta": False},
            {"texto": "Revisão 03 — vigente", "correta": True},
        ],
    }
    corpo.update(ajustes)
    return corpo


def criar_questao(
    client: TestClient, cabecalho: dict, campanha_id: int, estacao_id: int, **ajustes
) -> dict:
    corpo = base_questao(estacao_id=estacao_id, **ajustes)
    resposta = client.post(
        f"/api/v1/campanhas/{campanha_id}/questoes", headers=cabecalho, json=corpo
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def primeira_estacao(client: TestClient, cabecalho: dict, campanha_id: int) -> int:
    estacoes = client.get(
        f"/api/v1/campanhas/{campanha_id}/estacoes", headers=cabecalho
    ).json()
    return estacoes[0]["id"]


def registrar_resposta(db: Session, campanha_id: int, usuario_id: int, questao: dict) -> None:
    """Simula uma resposta já enviada, para exercitar o versionamento."""
    db.add(
        Resposta(
            campanha_id=campanha_id,
            usuario_id=usuario_id,
            questao_id=questao["id"],
            questao_versao=questao["versao"],
            conteudo={"alternativa_id": 1},
            enviado_em=agora_utc(),
            liberado_em=agora_utc(),
            politica_atraso=PoliticaAtraso.DIVISOR_DIAS_MAIS_UM,
            pontuacao_maxima=Decimal("20.00"),
        )
    )
    db.commit()


# --------------------------------------------------------------------------
# Criação e escopo
# --------------------------------------------------------------------------
def test_criar_questao_nasce_em_rascunho(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    assert questao["status"] == "RASCUNHO"
    assert questao["versao"] == 1
    assert questao["pronta"] is True
    assert questao["correcao_automatica"] is True


def test_gestor_cria_questao_em_campanha_criada_por_outro(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Gestores administram todas as campanhas, não só as que criaram."""
    dono = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(dono, estacoes=1)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=autenticar("SGQ002"),
        json=base_questao(),
    )

    assert resposta.status_code == 201, resposta.text


def test_colaborador_nao_acessa_o_banco_de_questoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes", headers=autenticar("000123")
    )

    assert resposta.status_code == 403


# --------------------------------------------------------------------------
# Validação por tipo
# --------------------------------------------------------------------------
def test_multipla_escolha_exige_exatamente_uma_correta(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    sem_correta = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        alternativas=[{"texto": "A", "correta": False}, {"texto": "B", "correta": False}],
    )
    assert sem_correta["pronta"] is False
    assert any("correta" in p["mensagem"] for p in sem_correta["problemas"])

    duas_corretas = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        alternativas=[{"texto": "A", "correta": True}, {"texto": "B", "correta": True}],
    )
    assert duas_corretas["pronta"] is False


def test_checkbox_aceita_varias_corretas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="CHECKBOX",
        alternativas=[
            {"texto": "Comunicar", "correta": True},
            {"texto": "Registrar", "correta": True},
            {"texto": "Esconder", "correta": False},
        ],
    )

    assert questao["pronta"] is True
    assert questao["config"]["pontuacao_parcial"] is True


def test_pesos_do_checkbox_precisam_somar_a_pontuacao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="CHECKBOX",
        pontuacao_maxima="30.00",
        alternativas=[
            {"texto": "Comunicar", "correta": True, "peso": "10.00"},
            {"texto": "Registrar", "correta": True, "peso": "5.00"},
            {"texto": "Esconder", "correta": False},
        ],
    )

    assert questao["pronta"] is False
    assert any("soma dos pesos" in p["mensagem"] for p in questao["problemas"])


def test_ordenar_etapas_exige_sequencia_completa(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    furada = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ORDENAR_ETAPAS",
        alternativas=[
            {"texto": "Primeiro", "posicao_correta": 1},
            {"texto": "Segundo", "posicao_correta": 3},
        ],
    )
    assert furada["pronta"] is False

    correta = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ORDENAR_ETAPAS",
        alternativas=[
            {"texto": "Primeiro", "posicao_correta": 1},
            {"texto": "Segundo", "posicao_correta": 2},
        ],
    )
    assert correta["pronta"] is True


def test_associacao_exige_par_para_cada_item(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    incompleta = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ASSOCIACAO",
        alternativas=[
            {"texto": "Produto sem identificação", "texto_par": "Identificar e segregar"},
            {"texto": "Registro incompleto"},
        ],
    )
    assert incompleta["pronta"] is False
    assert any("par" in p["mensagem"] for p in incompleta["problemas"])


def test_descritiva_nao_tem_correcao_automatica(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="DESCRITIVA",
        alternativas=None,
    )

    assert questao["correcao_automatica"] is False
    assert questao["pronta"] is True
    assert questao["config"]["min_caracteres"] == 50


def test_descritiva_com_minimo_maior_que_maximo(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="DESCRITIVA",
        alternativas=None,
        config={"min_caracteres": 500, "max_caracteres": 100},
    )

    assert questao["pronta"] is False


def test_encontre_erros_exige_imagem_e_pontos(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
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

    assert questao["pronta"] is False
    assert any("imagem" in p["mensagem"].lower() for p in questao["problemas"])

    envio = client.put(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/imagem",
        headers=cabecalho,
        files={"arquivo": ("desafio.png", imagem_png(), "image/png")},
    )

    assert envio.status_code == 200
    assert envio.json()["pronta"] is True
    assert envio.json()["imagem_url"].startswith("/api/v1/arquivos/questoes/")


def test_regiao_fora_da_imagem_e_recusada(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        json=base_questao(
            estacao_id=estacao_id,
            tipo="ENCONTRE_ERROS",
            alternativas=None,
            regioes=[{"x": "1.4", "y": "0.4", "rotulo": "Fora da imagem"}],
        ),
    )

    assert resposta.status_code == 422


# --------------------------------------------------------------------------
# Publicação
# --------------------------------------------------------------------------
def test_publicar_questao_incompleta_e_recusado(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        alternativas=[{"texto": "A", "correta": False}, {"texto": "B", "correta": False}],
    )

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/publicar", headers=cabecalho
    )

    assert resposta.status_code == 409


def test_questao_marcada_para_revisao_nao_publica(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Seção 32: gabarito técnico não validado fica retido."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        revisar_sgq=True,
        nota_revisao="Critério de aceitação a confirmar com a Qualidade.",
    )

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/publicar", headers=cabecalho
    )

    assert resposta.status_code == 409
    assert "revisão" in resposta.json()["detail"]


def test_publicar_questao_valida(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/publicar", headers=cabecalho
    )

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "PUBLICADA"
    assert resposta.json()["publicado_em"] is not None


# --------------------------------------------------------------------------
# Sigilo do gabarito
# --------------------------------------------------------------------------
def _conferir_sem_gabarito(payload: dict) -> None:
    bruto = json.dumps(payload, ensure_ascii=False).lower()
    for marca in MARCAS_DE_GABARITO:
        assert marca not in bruto, f"'{marca}' vazou na prévia: {bruto}"


def test_previa_de_multipla_escolha_nao_revela_a_correta(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    previa = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/previa", headers=cabecalho
    ).json()

    _conferir_sem_gabarito(previa)
    assert len(previa["alternativas"]) == 3
    assert all(set(item) == {"id", "ordem", "texto"} for item in previa["alternativas"])


def test_previa_de_ordenacao_embaralha_as_etapas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Sem embaralhar, a ordem cadastrada seria a própria resposta."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    etapas = [f"Etapa {numero}" for numero in range(1, 8)]
    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ORDENAR_ETAPAS",
        alternativas=[
            {"texto": texto, "posicao_correta": indice}
            for indice, texto in enumerate(etapas, start=1)
        ],
    )

    previa = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/previa", headers=cabecalho
    ).json()

    _conferir_sem_gabarito(previa)
    assert [item["texto"] for item in previa["alternativas"]] != etapas


def test_previa_de_associacao_nao_entrega_o_par(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """O id da coluna B é posição embaralhada, não o id da alternativa."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ASSOCIACAO",
        alternativas=[
            {"texto": f"Situação {n}", "texto_par": f"Ação {n}"} for n in range(1, 6)
        ],
    )

    previa = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/previa", headers=cabecalho
    ).json()

    _conferir_sem_gabarito(previa)
    assert len(previa["pares"]) == 5

    # Os dois lados usam espaços de identificação distintos: o id da coluna B
    # é uma posição rotulada, nunca o id da alternativa que a originou.
    ids_coluna_b = {item["id"] for item in previa["pares"]}
    assert ids_coluna_b == {"p0", "p1", "p2", "p3", "p4"}
    assert all(isinstance(item["id"], int) for item in previa["alternativas"])

    # A coluna B não pode sair na mesma sequência da coluna A.
    assert [item["texto"] for item in previa["pares"]] != [
        f"Ação {n}" for n in range(1, 6)
    ]


def test_previa_de_encontre_erros_nao_entrega_as_coordenadas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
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
            {"x": "0.31", "y": "0.42", "rotulo": "Documento desatualizado"},
            {"x": "0.77", "y": "0.18", "rotulo": "Etiqueta incorreta"},
        ],
    )

    previa = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/previa", headers=cabecalho
    ).json()

    bruto = json.dumps(previa, ensure_ascii=False)
    assert "regioes" not in previa
    assert "0.31" not in bruto and "0.77" not in bruto
    assert "Documento desatualizado" not in bruto
    # O participante sabe quantos procurar, não onde estão.
    assert previa["quantidade_erros"] == 2
    assert previa["grade_linhas"] == 6


def test_previa_e_estavel_entre_chamadas(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """Recarregar a página não pode reembaralhar as opções."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ORDENAR_ETAPAS",
        alternativas=[
            {"texto": f"Etapa {n}", "posicao_correta": n} for n in range(1, 7)
        ],
    )

    url = f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/previa"
    primeira = client.get(url, headers=cabecalho).json()
    segunda = client.get(url, headers=cabecalho).json()

    assert primeira["alternativas"] == segunda["alternativas"]


def test_participantes_diferentes_recebem_ordens_diferentes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    outro = criar_usuario(matricula="SGQ002", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao_dict = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ORDENAR_ETAPAS",
        alternativas=[
            {"texto": f"Etapa {n}", "posicao_correta": n} for n in range(1, 9)
        ],
    )

    from app.services.questoes import para_participante

    questao = db.get(Questao, questao_dict["id"])
    uma = para_participante(questao, gestor.id)
    outra = para_participante(questao, outro.id)

    assert [a.texto for a in uma.alternativas] != [a.texto for a in outra.alternativas]


def test_gestor_enxerga_o_gabarito_na_propria_tela(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    """A separação é por endpoint: a tela do gestor precisa do gabarito."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    detalhe = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}", headers=cabecalho
    ).json()

    assert any(item["correta"] for item in detalhe["alternativas"])


# --------------------------------------------------------------------------
# Versionamento
# --------------------------------------------------------------------------
def test_editar_sem_respostas_nao_cria_versao(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    editada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={"enunciado": "Enunciado revisado."},
    ).json()

    assert editada["id"] == questao["id"]
    assert editada["versao"] == 1


def test_alteracao_estrutural_com_respostas_cria_nova_versao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 19.1: quem já respondeu continua vinculado à versão que respondeu."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    registrar_resposta(db, campanha.id, participante.id, questao)

    editada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={"enunciado": "Enunciado completamente diferente."},
    ).json()

    assert editada["id"] != questao["id"]
    assert editada["versao"] == 2
    assert editada["questao_origem_id"] == questao["id"]

    db.expire_all()
    anterior = db.get(Questao, questao["id"])
    assert anterior.status is StatusConteudo.ARQUIVADA
    assert anterior.enunciado == questao["enunciado"]


def test_alteracao_de_gabarito_com_respostas_cria_nova_versao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Seção 15.9: o gestor não altera silenciosamente gabarito já respondido."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    registrar_resposta(db, campanha.id, participante.id, questao)

    editada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={
            "alternativas": [
                {"texto": "Revisão 01", "correta": True},
                {"texto": "Revisão 03 — vigente", "correta": False},
            ]
        },
    ).json()

    assert editada["versao"] == 2

    db.expire_all()
    anterior = db.get(Questao, questao["id"])
    gabarito_antigo = [item.texto for item in anterior.alternativas if item.correta]
    assert gabarito_antigo == ["Revisão 03 — vigente"]


def test_alteracao_cosmetica_com_respostas_nao_cria_versao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Corrigir um feedback não muda o que foi perguntado."""
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    registrar_resposta(db, campanha.id, participante.id, questao)

    editada = client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={"feedback_correto": "Isso mesmo: sempre confira a revisão vigente."},
    ).json()

    assert editada["id"] == questao["id"]
    assert editada["versao"] == 1


def test_historico_de_versoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    registrar_resposta(db, campanha.id, participante.id, questao)
    client.patch(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}",
        headers=cabecalho,
        json={"enunciado": "Outro enunciado."},
    )

    historico = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/versoes", headers=cabecalho
    ).json()

    assert [item["versao"] for item in historico] == [1, 2]
    assert historico[0]["total_respostas"] == 1
    assert historico[1]["total_respostas"] == 0


def test_trocar_imagem_com_respostas_cria_nova_versao(
    client: TestClient, criar_usuario, criar_campanha, autenticar, db: Session
) -> None:
    """Antes a troca era recusada e não havia como prosseguir pela tela.

    Agora segue a regra das demais alterações estruturais: versão nova, e a
    respondida intacta. Os detalhes estão em ``test_troca_imagem``.
    """
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    participante = criar_usuario(matricula="000123")
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    questao = criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacao_id,
        tipo="ENCONTRE_ERROS",
        alternativas=None,
        regioes=[{"x": "0.3", "y": "0.4", "rotulo": "Ponto"}],
    )
    registrar_resposta(db, campanha.id, participante.id, questao)

    resposta = client.put(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/imagem",
        headers=cabecalho,
        files={"arquivo": ("nova.png", imagem_png(), "image/png")},
    )

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["id"] != questao["id"]
    assert resposta.json()["versao"] == 2


# --------------------------------------------------------------------------
# Organização do banco
# --------------------------------------------------------------------------
def test_duplicar_cria_copia_independente(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)
    client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/publicar", headers=cabecalho
    )

    copia = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/duplicar", headers=cabecalho
    ).json()

    assert copia["id"] != questao["id"]
    assert copia["status"] == "RASCUNHO"
    assert copia["versao"] == 1
    assert copia["questao_origem_id"] is None
    assert "cópia" in copia["titulo"]
    assert len(copia["alternativas"]) == 3


def test_arquivar_tira_da_listagem(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)
    questao = criar_questao(client, cabecalho, campanha.id, estacao_id)

    client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/{questao['id']}/arquivar", headers=cabecalho
    )

    visiveis = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes", headers=cabecalho
    ).json()
    todas = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        params={"incluir_arquivadas": True},
    ).json()

    assert visiveis == []
    assert len(todas) == 1


def test_reordenar_define_a_sequencia(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    primeira = criar_questao(client, cabecalho, campanha.id, estacao_id, titulo="Primeira")
    segunda = criar_questao(client, cabecalho, campanha.id, estacao_id, titulo="Segunda")

    reordenada = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes/reordenar",
        headers=cabecalho,
        json={"questoes_ids": [segunda["id"], primeira["id"]]},
    ).json()

    assert [item["titulo"] for item in reordenada] == ["Segunda", "Primeira"]
    assert [item["ordem"] for item in reordenada] == [1, 2]


def test_filtrar_por_estacao_e_tipo(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=2)
    cabecalho = autenticar("SGQ001")
    estacoes = client.get(
        f"/api/v1/campanhas/{campanha.id}/estacoes", headers=cabecalho
    ).json()

    criar_questao(client, cabecalho, campanha.id, estacoes[0]["id"])
    criar_questao(
        client,
        cabecalho,
        campanha.id,
        estacoes[1]["id"],
        tipo="DESCRITIVA",
        alternativas=None,
    )

    por_estacao = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        params={"estacao_id": estacoes[1]["id"]},
    ).json()
    por_tipo = client.get(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        params={"tipo": "MULTIPLA_ESCOLHA"},
    ).json()

    assert len(por_estacao) == 1
    assert por_estacao[0]["tipo"] == "DESCRITIVA"
    assert len(por_tipo) == 1


def test_campanha_encerrada_nao_aceita_novas_questoes(
    client: TestClient, criar_usuario, criar_campanha, autenticar
) -> None:
    gestor = criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor, estacoes=1, com_questoes=True)
    cabecalho = autenticar("SGQ001")
    estacao_id = primeira_estacao(client, cabecalho, campanha.id)

    client.post(f"/api/v1/campanhas/{campanha.id}/publicar", headers=cabecalho)
    client.post(f"/api/v1/campanhas/{campanha.id}/encerrar", headers=cabecalho)

    resposta = client.post(
        f"/api/v1/campanhas/{campanha.id}/questoes",
        headers=cabecalho,
        json=base_questao(estacao_id=estacao_id),
    )

    assert resposta.status_code == 409
