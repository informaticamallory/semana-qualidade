"""Base do RH pela tela do Superadmin: conferir, importar e administrar."""

from __future__ import annotations

import io
from datetime import date, timedelta

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models import BaseColaborador, LogAuditoria, PerfilUsuario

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
    criar_usuario(matricula="000123")
    arquivo = csv("000777;Ana Souza;Produção;1º Turno;17/05/1990;12345678901")

    for matricula in ("SGQ001", "000123"):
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

    assert identificar(client, "000777", "1990-05-17", "12345").status_code == 200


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
        assert "linha 3 (matrícula 000778)" in detalhe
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
    aba.append(["000777", "Ana Souza", "Produção", "1º Turno", date(1990, 5, 17), 1234567890])
    aba.append([None, None, None, None, None, None])  # linha em branco no fim
    saida = io.BytesIO()
    livro.save(saida)

    resposta = enviar(client, cabecalho, saida.getvalue(), nome="base.xlsx")

    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["lidas"] == 1
    # CPF 012.345.678-90 virou o número 1234567890; os 5 primeiros são 01234.
    assert identificar(client, "000777", "1990-05-17", "01234").status_code == 200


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
    bruno = db.query(BaseColaborador).filter_by(matricula="000778").one()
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
    na_base_rh("000777", "Ana Souza")
    na_base_rh("000778", "Bruno Lima")
    criar_usuario(matricula="000777", nome="Ana Souza")  # já tem senha

    tudo = client.get(URL, headers=cabecalho).json()
    pendentes = client.get(URL, headers=cabecalho, params={"conta": "pendente"}).json()
    busca = client.get(URL, headers=cabecalho, params={"busca": "brun"}).json()

    assert tudo["total"] == 2
    assert tudo["resumo"] == {"total": 2, "ativos": 2, "contas_criadas": 1}
    assert {item["matricula"]: item["conta_criada"] for item in tudo["itens"]} == {
        "000777": True,
        "000778": False,
    }
    assert [item["matricula"] for item in pendentes["itens"]] == ["000778"]
    assert [item["nome_completo"] for item in busca["itens"]] == ["Bruno Lima"]
    # Nada de data, CPF ou código de conferência na lista.
    assert "verificador" not in str(tudo) and "1990" not in str(tudo)


def test_desativar_reativar_e_liberar_tentativas(
    client: TestClient, criar_usuario, autenticar, db: Session, na_base_rh
) -> None:
    cabecalho = admin(criar_usuario, autenticar)
    na_base_rh("000777", "Ana Souza")
    pessoa = db.query(BaseColaborador).filter_by(matricula="000777").one()

    desativada = client.post(f"{URL}/{pessoa.id}/desativar", headers=cabecalho)
    assert desativada.status_code == 200 and desativada.json()["ativo"] is False
    assert identificar(client, "000777", "1990-05-17", "12345").status_code == 409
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
    na_base_rh("000777", "Ana Souza")
    criar_usuario(matricula="000777", nome="Ana Souza")

    errado = client.post(f"{URL}/apagar", headers=cabecalho, json={"confirmacao": "sim"})
    assert errado.status_code == 409
    assert db.query(BaseColaborador).count() == 1

    certo = client.post(f"{URL}/apagar", headers=cabecalho, json={"confirmacao": "apagar"})
    assert certo.json() == {"removidos": 1}
    db.expire_all()
    assert db.query(BaseColaborador).count() == 0
    assert db.query(LogAuditoria).filter_by(acao="BASE_RH_LIMPA").count() == 1
    # A conta já criada continua entrando.
    assert autenticar("000777")
