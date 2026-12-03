"""Base do RH pela tela do Superadmin: conferir, importar e administrar."""

from __future__ import annotations

import io
from datetime import date, timedelta

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import BaseColaborador, LogAuditoria, PerfilUsuario
from tests.conftest import SENHA_PADRAO

URL = "/api/v1/base-rh"
CABECALHO = "RE;Nome completo;Área/Setor;Turno;Nascimento;CPF"


def csv(*linhas: str) -> bytes:
    return ("\n".join([CABECALHO, *linhas]) + "\n").encode("utf-8-sig")


def enviar(
    client: TestClient,
    cabecalho: dict,
    conteudo: bytes,
    *,
    acao: str = "importar",
    nome: str = "base.csv",
    criar: bool = True,
    completa: bool = False,
):
    return client.post(
        f"{URL}/{acao}",
        headers=cabecalho,
        files={"arquivo": (nome, conteudo)},
        data={
            "criar_faltantes": "true" if criar else "false",
            "desativar_ausentes": "true" if completa else "false",
        },
    )


def admin(criar_usuario, autenticar) -> dict:
    criar_usuario(matricula="ADM001", nome="Superadmin", perfil=PerfilUsuario.ADMIN)
    return autenticar("ADM001")


def identificar(client: TestClient, matricula: str, nascimento: str, cpf: str):
    return client.post(
        "/api/v1/auth/identificar",
        json={"matricula": matricula, "data_nascimento": nascimento, "cpf_inicio": cpf},
    )


def test_so_o_superadmin_acessa(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    criar_usuario(matricula="0123")
    arquivo = csv("000777;Ana Souza;Produção;1º Turno;17/05/1990;12345678901")

    for matricula in ("SGQ001", "0123"):
        cabecalho = autenticar(matricula)
        assert client.get(URL, headers=cabecalho).status_code == 403
        assert enviar(client, cabecalho, arquivo).status_code == 403
        assert enviar(client, cabecalho, arquivo, acao="conferir").status_code == 403
        apagar = client.post(f"{URL}/apagar", headers=cabecalho, json={"confirmacao": "APAGAR"})
        assert apagar.status_code == 403
    assert db.query(BaseColaborador).count() == 0


def test_conferir_mostra_o_resultado_sem_gravar(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    arquivo = csv(
        "000777;Ana Souza;Pintura;1º Turno;17/05/1990;123.456.789-01",
        "000778;Bruno Lima;Pintura;;01/02/1985;98765432100",
    )

    resposta = enviar(client, cabecalho, arquivo, acao="conferir")

    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {
        "gravado": False,
        "lidas": 2,
        "novos": 2,
        "atualizados": 0,
        "desativados": 0,
        "criados": ["setor Pintura", "turno 1º Turno"],
    }
    db.expire_all()
    assert db.query(BaseColaborador).count() == 0


def test_importar_grava_e_o_primeiro_acesso_confere(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    arquivo = csv("000777;Ana Souza;Produção;1º Turno;17/05/1990;123.456.789-01")

    resposta = enviar(client, cabecalho, arquivo)

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["gravado"] is True
    assert resposta.json()["novos"] == 1
    # LGPD: a resposta não devolve data nem CPF.
    assert "1990" not in resposta.text and "12345" not in resposta.text

    registro = db.query(LogAuditoria).filter_by(acao="BASE_RH_CARREGADA").one()
    assert "pela tela (complemento)" in registro.descricao
    assert "1990" not in registro.descricao and "12345" not in registro.descricao

    assert identificar(client, "0777", "1990-05-17", "12345").status_code == 200


def test_arquivo_com_erro_nao_grava_nada(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    arquivo = csv(
        "000777;Ana Souza;Produção;1º Turno;17/05/1990;12345678901",
        "000778;Bruno Lima;Produção;1º Turno;31/02/1985;98765432100",
    )

    for acao in ("conferir", "importar"):
        resposta = enviar(client, cabecalho, arquivo, acao=acao)
        assert resposta.status_code == 409
        detalhe = resposta.json()["detail"]
        assert "linha 3 (matrícula 0778)" in detalhe
        assert "1985" not in detalhe and "98765" not in detalhe

    db.expire_all()
    assert db.query(BaseColaborador).count() == 0


def test_setor_novo_so_com_autorizacao(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    arquivo = csv("000777;Ana Souza;Galpão Novo;;17/05/1990;12345678901")

    resposta = enviar(client, cabecalho, arquivo, criar=False)

    assert resposta.status_code == 409
    assert "Galpão Novo" in resposta.json()["detail"]
    assert db.query(BaseColaborador).count() == 0


def test_planilha_excel_com_data_e_cpf_numericos(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    """O Excel guarda data como data e CPF como número, sem o zero da frente."""
    cabecalho = admin(criar_usuario, autenticar)
    livro = Workbook()
    aba = livro.active
    aba.append(["Matrícula", "Nome", "Setor", "Turno", "Data de nascimento", "CPF"])
    aba.append(["0777", "Ana Souza", "Produção", "1º Turno", date(1990, 5, 17), 1234567890])
    aba.append([None, None, None, None, None, None])  # linha em branco no fim
    saida = io.BytesIO()
    livro.save(saida)

    resposta = enviar(client, cabecalho, saida.getvalue(), nome="base.xlsx")

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["lidas"] == 1
    # CPF 012.345.678-90 virou o número 1234567890; os 5 primeiros são 01234.
    assert identificar(client, "0777", "1990-05-17", "01234").status_code == 200


def test_carga_completa_desativa_quem_nao_veio(
    client: TestClient, criar_usuario, autenticar, db: Session
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    enviar(
        client,
        cabecalho,
        csv(
            "000777;Ana Souza;Produção;;17/05/1990;12345678901",
            "000778;Bruno Lima;Produção;;01/02/1985;98765432100",
        ),
    )
    so_ana = csv("000777;Ana Souza;Produção;;17/05/1990;12345678901")

    complemento = enviar(client, cabecalho, so_ana)
    previa = enviar(client, cabecalho, so_ana, acao="conferir", completa=True)
    completa = enviar(client, cabecalho, so_ana, completa=True)

    assert complemento.json()["desativados"] == 0
    assert previa.json()["desativados"] == 1
    assert completa.json()["desativados"] == 1
    db.expire_all()
    bruno = db.query(BaseColaborador).filter_by(matricula="0778").one()
    assert bruno.ativo is False
    assert "pela tela (completa)" in (
        db.query(LogAuditoria).filter_by(acao="BASE_RH_CARREGADA").order_by(LogAuditoria.id.desc())
        .first()
        .descricao
    )


def test_lista_filtra_e_mostra_quem_ja_criou_a_senha(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    na_base_rh("0778", "Bruno Lima")
    criar_usuario(matricula="0777", nome="Ana Souza")  # já tem senha

    tudo = client.get(URL, headers=cabecalho).json()
    pendentes = client.get(URL, headers=cabecalho, params={"conta": "pendente"}).json()
    busca = client.get(URL, headers=cabecalho, params={"busca": "brun"}).json()

    assert tudo["total"] == 2
    assert tudo["resumo"] == {"total": 2, "ativos": 2, "contas_criadas": 1}
    assert {item["matricula"]: item["conta_criada"] for item in tudo["itens"]} == {
        "0777": True,
        "0778": False,
    }
    assert [item["matricula"] for item in pendentes["itens"]] == ["0778"]
    assert [item["nome_completo"] for item in busca["itens"]] == ["Bruno Lima"]
    # Nada de data, CPF ou código de conferência na lista.
    assert "verificador" not in str(tudo) and "1990" not in str(tudo)


def test_desativar_reativar_e_liberar_tentativas(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()

    desativada = client.post(f"{URL}/{pessoa.id}/desativar", headers=cabecalho)
    assert desativada.status_code == 200 and desativada.json()["ativo"] is False
    assert identificar(client, "0777", "1990-05-17", "12345").status_code == 409
    assert client.post(f"{URL}/{pessoa.id}/desativar", headers=cabecalho).status_code == 409

    reativada = client.post(f"{URL}/{pessoa.id}/reativar", headers=cabecalho)
    assert reativada.json()["ativo"] is True

    db.expire_all()
    pessoa = db.get(BaseColaborador, pessoa.id)
    pessoa.tentativas = 5
    pessoa.bloqueado_ate = agora_utc() + timedelta(minutes=30)
    db.commit()
    bloqueados = client.get(URL, headers=cabecalho, params={"situacao": "bloqueados"}).json()
    assert [item["bloqueado"] for item in bloqueados["itens"]] == [True]

    liberada = client.post(f"{URL}/{pessoa.id}/liberar-tentativas", headers=cabecalho)
    assert liberada.status_code == 200 and liberada.json()["bloqueado"] is False

    acoes = {registro.acao for registro in db.query(LogAuditoria)}
    assert {
        "BASE_RH_DESATIVADO",
        "BASE_RH_REATIVADO",
        "BASE_RH_TENTATIVAS_LIBERADAS",
    } <= acoes


def test_apagar_exige_a_palavra_e_mantem_as_contas(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    criar_usuario(matricula="0777", nome="Ana Souza")

    errado = client.post(f"{URL}/apagar", headers=cabecalho, json={"confirmacao": "sim"})
    assert errado.status_code == 409
    assert db.query(BaseColaborador).count() == 1

    certo = client.post(f"{URL}/apagar", headers=cabecalho, json={"confirmacao": "apagar"})
    assert certo.json() == {"removidos": 1}
    db.expire_all()
    assert db.query(BaseColaborador).count() == 0
    assert db.query(LogAuditoria).filter_by(acao="BASE_RH_LIMPA").count() == 1
    # A conta já criada continua entrando.
    assert autenticar("0777")


# --------------------------------------------------------------------------
# Corrigir uma pessoa sem subir a planilha de novo
# --------------------------------------------------------------------------
def test_corrige_nome_setor_e_turno_da_base(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh, criar_setor
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()
    pintura = criar_setor("Pintura")

    resposta = client.patch(
        f"{URL}/{pessoa.id}",
        headers=cabecalho,
        json={"nome_completo": "  Ana   Souza Lima ", "setor_id": pintura.id, "turno_id": None},
    )

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["nome_completo"] == "Ana Souza Lima"
    assert (corpo["setor"], corpo["setor_id"]) == ("Pintura", pintura.id)
    assert (corpo["turno"], corpo["turno_id"]) == (None, None)
    registro = db.query(LogAuditoria).filter_by(acao="BASE_RH_EDITADO").one()
    assert registro.dados_novos["setor_id"] == pintura.id
    assert registro.dados_anteriores["nome_completo"] == "Ana Souza"
    # Continua conferindo com a data e o CPF de antes.
    assert identificar(client, "0777", "1990-05-17", "12345").status_code == 200


def test_refaz_a_conferencia_sem_guardar_data_nem_cpf(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()
    pessoa.tentativas = 3
    db.commit()

    resposta = client.patch(
        f"{URL}/{pessoa.id}",
        headers=cabecalho,
        json={"data_nascimento": "1991-02-03", "cpf_inicio": "98765"},
    )

    assert resposta.status_code == 200, resposta.text
    assert "1991" not in resposta.text and "98765" not in resposta.text
    assert identificar(client, "0777", "1990-05-17", "12345").status_code == 409
    assert identificar(client, "0777", "1991-02-03", "98765").status_code == 200
    registro = db.query(LogAuditoria).filter_by(acao="BASE_RH_EDITADO").one()
    assert registro.dados_novos == {"conferencia": "redefinida"}
    gravado = str(registro.dados_novos) + str(registro.dados_anteriores) + (registro.descricao or "")
    assert "1991" not in gravado and "98765" not in gravado


def test_correcao_invalida_e_recusada(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()
    url = f"{URL}/{pessoa.id}"

    # Data sem CPF (e vice-versa) não refaz a conferência pela metade.
    assert client.patch(url, headers=cabecalho, json={"data_nascimento": "1991-02-03"}).status_code == 422
    assert client.patch(url, headers=cabecalho, json={"cpf_inicio": "98765"}).status_code == 422
    # Matrícula só com letras e números.
    assert client.patch(url, headers=cabecalho, json={"matricula": "07-78"}).status_code == 422
    assert client.patch(url, headers=cabecalho, json={"setor_id": None}).status_code == 409
    assert client.patch(url, headers=cabecalho, json={"setor_id": 9999}).status_code == 404
    assert client.patch(url, headers=cabecalho, json={"nome_completo": "Ana Souza"}).status_code == 409
    assert client.patch(f"{URL}/9999", headers=cabecalho, json={"nome_completo": "X Y Z"}).status_code == 404
    assert db.query(LogAuditoria).filter_by(acao="BASE_RH_EDITADO").count() == 0


def test_so_o_superadmin_corrige_e_a_conta_nao_muda(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    conta = criar_usuario(matricula="0777", nome="Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()

    criar_usuario(matricula="SGQ001", perfil=PerfilUsuario.SGQ)
    gestor = autenticar("SGQ001")
    negado = client.patch(f"{URL}/{pessoa.id}", headers=gestor, json={"nome_completo": "Outra"})
    assert negado.status_code == 403

    feito = client.patch(f"{URL}/{pessoa.id}", headers=cabecalho, json={"nome_completo": "Ana S."})
    assert feito.status_code == 200
    assert feito.json()["conta_criada"] is True
    db.expire_all()
    # A base não sobrescreve a conta já criada.
    assert db.get(type(conta), conta.id).nome_completo == "Ana Souza"

def test_corrige_a_matricula_de_quem_nao_tem_conta(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()

    # Digitada com o "00" do crachá antigo, grava sem ele.
    resposta = client.patch(f"{URL}/{pessoa.id}", headers=cabecalho, json={"matricula": "005935"})

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["matricula"] == "5935"
    assert identificar(client, "5935", "1990-05-17", "12345").status_code == 200
    assert identificar(client, "0777", "1990-05-17", "12345").status_code == 409
    registro = db.query(LogAuditoria).filter_by(acao="BASE_RH_EDITADO").one()
    assert registro.dados_anteriores == {"matricula": "0777"}
    assert registro.dados_novos == {"matricula": "5935"}


def test_matricula_muda_junto_na_conta_de_quem_ja_se_cadastrou(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    """Base e conta se ligam pela matrícula: mudar só a base abriria uma segunda conta."""
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    conta = criar_usuario(matricula="0777", nome="Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="0777").one()

    resposta = client.patch(f"{URL}/{pessoa.id}", headers=cabecalho, json={"matricula": "5935"})

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["conta_criada"] is True
    db.expire_all()
    assert db.get(type(conta), conta.id).matricula == "5935"
    assert autenticar("5935")
    assert client.post(
        "/api/v1/auth/login", json={"matricula": "0777", "senha": SENHA_PADRAO}
    ).status_code == 401
    # Volta ao primeiro acesso com a matrícula nova: já tem conta, só pede a senha.
    assert identificar(client, "5935", "1990-05-17", "12345").json()["etapa"] == "INFORMAR_SENHA"
    registro = db.query(LogAuditoria).filter_by(acao="USUARIO_ATUALIZADO").one()
    assert (registro.entidade_id, registro.dados_novos) == (conta.id, {"matricula": "5935"})


def test_matricula_de_outra_pessoa_ou_de_superadmin_e_recusada(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("0777", "Ana Souza")
    na_base_rh("0888", "Bruno Lima")
    criar_usuario(matricula="0999", nome="Carla sem base")
    ana = db.query(BaseColaborador).filter_by(matricula="0777").one()
    url = f"{URL}/{ana.id}"

    assert client.patch(url, headers=cabecalho, json={"matricula": "0888"}).status_code == 409
    assert client.patch(url, headers=cabecalho, json={"matricula": "0999"}).status_code == 409

    na_base_rh("ADM001", "Superadmin")
    do_admin = db.query(BaseColaborador).filter_by(matricula="ADM001").one()
    negado = client.patch(f"{URL}/{do_admin.id}", headers=cabecalho, json={"matricula": "1234"})
    assert negado.status_code == 409
    db.expire_all()
    assert db.get(BaseColaborador, ana.id).matricula == "0777"
    assert db.query(LogAuditoria).filter_by(acao="BASE_RH_EDITADO").count() == 0