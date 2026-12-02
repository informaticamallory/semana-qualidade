"""Cartão "Contas criadas" da Visão geral: adesão ao sistema, antes da inscrição.

Com a campanha em rascunho ninguém está inscrito ainda, mas a gestão precisa
acompanhar quem já fez o primeiro acesso e quem da base do RH ainda falta.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.models import PerfilUsuario
from tests.test_cadastro import criar_senha, identificar


def _primeiro_acesso(client: TestClient, matricula: str) -> None:
    """Cria a conta pelo fluxo real: conferência na base do RH e senha."""
    conferencia = identificar(client, matricula=matricula)
    assert conferencia.status_code == 200, conferencia.text
    criacao = criar_senha(client, conferencia.json()["ficha"])
    assert criacao.status_code in (200, 201), criacao.text


def test_rascunho_mostra_contas_criadas_e_quem_falta(
    client, db, criar_usuario, criar_campanha, na_base_rh, autenticar
):
    gestor = criar_usuario("SGQ1", "Gestora", PerfilUsuario.SGQ)
    criar_usuario("ADM1", "Admin", PerfilUsuario.ADMIN)
    campanha = criar_campanha(gestor)  # em rascunho: ninguém inscrito

    for matricula, nome in (("000101", "Ana"), ("000102", "Bruno"), ("000103", "Carla")):
        na_base_rh(matricula, nome)
    _primeiro_acesso(client, "000101")
    # Conta desativada não conta como adesão, nem volta para "sem conta".
    criar_usuario("000104", "Desativada", ativo=False)
    na_base_rh("000104", "Desativada")

    cabecalho = autenticar("SGQ1")
    painel = client.get(f"/api/v1/campanhas/{campanha.id}/painel", headers=cabecalho).json()
    assert painel["total_inscritos"] == 0
    assert painel["contas_criadas"] == 1  # só a Ana; gestão fica de fora
    assert painel["sem_conta"] == 2  # Bruno e Carla

    url = f"/api/v1/campanhas/{campanha.id}/relatorios/contas"
    com = client.get(url, headers=cabecalho).json()
    assert [(linha["matricula"], linha["setor"]) for linha in com] == [("000101", "Produção")]
    assert com[0]["criado_em"] is not None

    sem = client.get(url, params={"situacao": "SEM_CONTA"}, headers=cabecalho).json()
    assert [linha["nome_completo"] for linha in sem] == ["Bruno", "Carla"]
    assert all(linha["criado_em"] is None for linha in sem)
    # Nada de dado sensível na lista.
    assert not {"senha_hash", "verificador_hash", "cpf"} & set(sem[0])


def test_conta_criada_sai_da_lista_de_quem_falta(
    client, criar_usuario, criar_campanha, na_base_rh, autenticar
):
    gestor = criar_usuario("SGQ1", "Gestora", PerfilUsuario.SGQ)
    campanha = criar_campanha(gestor)
    na_base_rh("000201", "Diego")
    cabecalho = autenticar("SGQ1")
    url = f"/api/v1/campanhas/{campanha.id}/painel"

    antes = client.get(url, headers=cabecalho).json()
    assert (antes["contas_criadas"], antes["sem_conta"]) == (0, 1)

    _primeiro_acesso(client, "000201")
    depois = client.get(url, headers=cabecalho).json()
    assert (depois["contas_criadas"], depois["sem_conta"]) == (1, 0)


def test_lista_de_contas_e_so_da_gestao(client, criar_usuario, criar_campanha, autenticar):
    gestor = criar_usuario("SGQ1", "Gestora", PerfilUsuario.SGQ)
    criar_usuario("000301", "Colaborador")
    campanha = criar_campanha(gestor)

    resposta = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/contas", headers=autenticar("000301")
    )
    assert resposta.status_code == 403

    invalida = client.get(
        f"/api/v1/campanhas/{campanha.id}/relatorios/contas",
        params={"situacao": "TODOS"},
        headers=autenticar("SGQ1"),
    )
    assert invalida.status_code == 422
