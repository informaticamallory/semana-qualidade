"""Carga da base de colaboradores do RH (comando no servidor) e LGPD."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from app.cli import app as cli
from app.core.erros import Conflito
from app.core.seguranca import conferir_verificador
from app.models import BaseColaborador, LogAuditoria, Setor, TentativaIdentificacao, Turno
from app.services import base_rh

CABECALHO = "RE;Nome completo;Área/Setor;Turno;Nascimento;CPF"


def arquivo_csv(pasta: Path, *linhas: str, cabecalho: str = CABECALHO, codificacao="utf-8-sig"):
    caminho = pasta / "base.csv"
    caminho.write_bytes(("\n".join([cabecalho, *linhas]) + "\n").encode(codificacao))
    return caminho


# --------------------------------------------------------------------------
# Leitura do arquivo
# --------------------------------------------------------------------------
def test_le_ponto_e_virgula_com_bom_e_cabecalhos_do_rh(tmp_path: Path) -> None:
    caminho = arquivo_csv(tmp_path, "000777;Ana Souza;Produção;1º Turno;17/05/1990;123.456.789-01")

    [linha] = base_rh.ler_arquivo(caminho)

    assert linha["matricula"] == "000777"  # leitura crua; o "00" sai na validação
    assert linha["nome"] == "Ana Souza"
    assert linha["setor"] == "Produção"
    assert linha["data_nascimento"] == "17/05/1990"


def test_le_virgula_e_windows_1252(tmp_path: Path) -> None:
    caminho = arquivo_csv(
        tmp_path,
        "000777,Ana Souza,Produção,,1990-05-17,12345678901",
        cabecalho="matricula,nome,setor,turno,data_nascimento,cpf",
        codificacao="cp1252",
    )

    [linha] = base_rh.ler_arquivo(caminho)

    assert linha["setor"] == "Produção"
    assert linha["turno"] == ""


def test_coluna_faltando_e_recusada(tmp_path: Path) -> None:
    caminho = arquivo_csv(tmp_path, "000777;Ana", cabecalho="matricula;nome")

    with pytest.raises(Conflito) as erro:
        base_rh.ler_arquivo(caminho)

    assert "setor" in erro.value.detail


# --------------------------------------------------------------------------
# Carga
# --------------------------------------------------------------------------
def linha(**ajustes) -> dict[str, str]:
    base = {
        "matricula": "0777",
        "nome": "Ana Souza",
        "setor": "Produção",
        "turno": "1º Turno",
        "data_nascimento": "17/05/1990",
        "cpf": "123.456.789-01",
    }
    base.update(ajustes)
    return base


def test_carga_nao_guarda_data_nem_cpf(db: Session) -> None:
    base_rh.carregar(db, [linha()], criar_faltantes=True)
    db.commit()

    pessoa = db.query(BaseColaborador).one()
    valores = " ".join(str(valor) for valor in vars(pessoa).values())
    assert "1990" not in valores
    assert "17/05" not in valores
    assert "12345" not in valores
    assert "123.456" not in valores
    # O código de conferência confere com a data e o CPF certos, e só com eles.
    chave = "chave-de-teste-da-base-do-rh-0123456789abcdef"
    assert conferir_verificador(chave, "1990-05-17", "12345", pessoa.verificador_hash)
    assert not conferir_verificador(chave, "1990-05-18", "12345", pessoa.verificador_hash)


def test_linha_com_problema_impede_a_carga_inteira(db: Session) -> None:
    linhas = [
        linha(),
        linha(matricula="0778", data_nascimento="31/02/1990"),
        linha(matricula="0779", cpf="123"),
        linha(matricula="0777"),
    ]

    with pytest.raises(Conflito) as erro:
        base_rh.carregar(db, linhas, criar_faltantes=True)

    mensagem = erro.value.detail
    assert "linha 3 (matrícula 0778)" in mensagem
    assert "linha 4 (matrícula 0779)" in mensagem
    assert "repetida" in mensagem
    # A mensagem cita linha e matrícula, nunca a data ou o CPF.
    assert "1990" not in mensagem
    assert "123" not in mensagem.replace("0778", "").replace("0779", "")
    db.rollback()
    assert db.query(BaseColaborador).count() == 0


def test_setor_desconhecido_exige_criar_faltantes(db: Session) -> None:
    with pytest.raises(Conflito) as erro:
        base_rh.carregar(db, [linha(setor="Pintura")])
    assert "Pintura" in erro.value.detail
    db.rollback()

    resumo = base_rh.carregar(db, [linha(setor="Pintura")], criar_faltantes=True)
    db.commit()

    assert "setor Pintura" in resumo.criados
    assert db.query(Setor).filter_by(nome="Pintura").count() == 1
    assert db.query(Turno).filter_by(nome="1º Turno").count() == 1


def test_nome_de_setor_confere_sem_acento_e_sem_caixa(db: Session, criar_setor) -> None:
    criar_setor("Produção")

    base_rh.carregar(db, [linha(setor="PRODUCAO", turno="")])
    db.commit()

    assert db.query(BaseColaborador).one().setor.nome == "Produção"


def test_turno_com_sinal_de_grau_e_o_mesmo_do_ordinal(db: Session) -> None:
    """O RH escreve "1° Turno" (grau); o sistema tem "1º Turno" (ordinal)."""
    db.add(Turno(nome="1º Turno", ativo=True))
    db.commit()

    resumo = base_rh.carregar(db, [linha(turno="1° Turno")], criar_faltantes=True)
    db.commit()

    assert resumo.criados == ["setor Produção"]
    assert db.query(Turno).count() == 1
    assert db.query(BaseColaborador).one().turno.nome == "1º Turno"


def test_recarga_atualiza_e_desativa_ausentes(db: Session) -> None:
    base_rh.carregar(
        db, [linha(), linha(matricula="0888", nome="Bruno Lima")], criar_faltantes=True
    )
    db.commit()

    resumo = base_rh.carregar(
        db, [linha(nome="Ana Souza Lima")], criar_faltantes=True, desativar_ausentes=True
    )
    db.commit()

    assert (resumo.novos, resumo.atualizados, resumo.desativados) == (0, 1, 1)
    pessoas = {pessoa.matricula: pessoa for pessoa in db.query(BaseColaborador)}
    assert pessoas["0777"].nome_completo == "Ana Souza Lima"
    assert pessoas["0888"].ativo is False


def test_complemento_nao_desativa_ninguem(db: Session) -> None:
    base_rh.carregar(db, [linha()], criar_faltantes=True)
    db.commit()

    resumo = base_rh.carregar(db, [linha(matricula="0999", nome="Terceiro")])
    db.commit()

    assert resumo.desativados == 0
    assert db.query(BaseColaborador).filter_by(ativo=True).count() == 2


def test_limpar_apaga_base_e_tentativas(db: Session, client, na_base_rh) -> None:
    na_base_rh()
    client.post(
        "/api/v1/auth/identificar",
        json={"matricula": "0777", "data_nascimento": "2000-01-01", "cpf_inicio": "00000"},
    )

    total = base_rh.limpar(db)
    db.commit()

    assert total == 1
    assert db.query(BaseColaborador).count() == 0
    assert db.query(TentativaIdentificacao).count() == 0


# --------------------------------------------------------------------------
# Comandos no servidor
# --------------------------------------------------------------------------
def test_comando_simula_sem_gravar(tmp_path: Path, db: Session) -> None:
    caminho = arquivo_csv(tmp_path, "000777;Ana Souza;Produção;1º Turno;17/05/1990;12345678901")

    resultado = CliRunner().invoke(
        cli, ["carregar-base-rh", str(caminho), "--simular", "--criar-faltantes"]
    )

    assert resultado.exit_code == 0, resultado.output
    assert "Simulação" in resultado.output
    assert db.query(BaseColaborador).count() == 0


def test_comando_carrega_e_registra_na_auditoria(tmp_path: Path, db: Session) -> None:
    caminho = arquivo_csv(tmp_path, "000777;Ana Souza;Produção;1º Turno;17/05/1990;12345678901")

    resultado = CliRunner().invoke(cli, ["carregar-base-rh", str(caminho), "--criar-faltantes"])

    assert resultado.exit_code == 0, resultado.output
    assert "Novos: 1" in resultado.output
    assert "12345" not in resultado.output
    assert db.query(BaseColaborador).count() == 1
    registro = db.query(LogAuditoria).filter_by(acao="BASE_RH_CARREGADA").one()
    assert "1 novo" in registro.descricao


def test_comando_mostra_o_problema_e_nao_grava(tmp_path: Path, db: Session) -> None:
    caminho = arquivo_csv(tmp_path, "000777;Ana Souza;Pintura;1º Turno;17/05/1990;12345678901")

    resultado = CliRunner().invoke(cli, ["carregar-base-rh", str(caminho)])

    assert resultado.exit_code == 1
    assert "Pintura" in resultado.output
    assert db.query(BaseColaborador).count() == 0


def test_comando_limpar(db: Session, na_base_rh) -> None:
    na_base_rh()

    resultado = CliRunner().invoke(cli, ["limpar-base-rh", "--sim"])

    assert resultado.exit_code == 0, resultado.output
    db.expire_all()
    assert db.query(BaseColaborador).count() == 0
    assert db.query(LogAuditoria).filter_by(acao="BASE_RH_LIMPA").count() == 1
