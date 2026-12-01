"""Motores das estações-jogo: as regras dos HTML aprovados, no servidor."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.erros import Conflito
from app.services.conteudo_sdq26 import ler
from app.services.jogos import cadeia, caminhos, cena, relogio

AGORA = datetime(2026, 12, 7, 11, 0, tzinfo=UTC)


# --------------------------------------------------------------------------
# Perceber · Olhar de Qualidade
# --------------------------------------------------------------------------
def centro(conteudo: dict, codigo: str, indice: int) -> tuple[float, float]:
    erro = next(c for c in conteudo["cenas"] if c["codigo"] == codigo)["erros"][indice]
    x, y, largura, altura = erro["retangulo"]
    return x + largura / 2, y + altura / 2


def partida_perceber(codigo: str = "fabrica"):
    conteudo = ler("perceber")
    estado = cena.MOTOR.iniciar(conteudo, "s", AGORA)
    cena.MOTOR.jogar(conteudo, estado, {"tipo": "escolher_cena", "cena": codigo}, AGORA)
    return conteudo, estado


def clicar(conteudo, estado, x, y):
    return cena.MOTOR.jogar(conteudo, estado, {"tipo": "clique", "x": x, "y": y}, AGORA)


def test_perceber_pontos_seguem_a_tabela_do_dossie() -> None:
    """0, 14, 29, 43, 57, 71, 86, 100 (achados ÷ 7 × 100, arredondado)."""
    conteudo, estado = partida_perceber()
    pontos = [cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False)]
    for indice in range(7):
        clicar(conteudo, estado, *centro(conteudo, "fabrica", indice))
        pontos.append(cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False))

    assert [int(valor) for valor in pontos] == [0, 14, 29, 43, 57, 71, 86, 100]
    assert estado["fim"] == "todos_encontrados"


def test_perceber_clique_fora_gasta_e_oito_erros_encerram() -> None:
    conteudo, estado = partida_perceber("escritorio")

    for _ in range(8):
        retorno = clicar(conteudo, estado, 740, 510)  # canto sem erro
        assert retorno["resultado"] == "errou"

    assert estado["fim"] == "cliques_esgotados"
    with pytest.raises(Conflito):
        clicar(conteudo, estado, 10, 10)


def test_perceber_repetir_um_erro_achado_nao_gasta_clique() -> None:
    conteudo, estado = partida_perceber()
    x, y = centro(conteudo, "fabrica", 0)
    clicar(conteudo, estado, x, y)
    erro = conteudo["cenas"][0]["erros"][0]["retangulo"]

    repetido = clicar(conteudo, estado, x, y)
    # Na faixa de tolerância também não gasta (no HTML original gastava).
    margem = clicar(conteudo, estado, erro[0] - 4, y)

    assert repetido["resultado"] == margem["resultado"] == "ja_encontrado"
    assert estado["cliques_usados"] == 1


def test_perceber_so_revela_as_areas_achadas_ate_o_fim() -> None:
    conteudo, estado = partida_perceber()
    clicar(conteudo, estado, *centro(conteudo, "fabrica", 2))

    durante = cena.MOTOR.visivel(conteudo, estado, AGORA)
    assert len(durante["achados"]) == 1
    assert "todos_erros" not in durante
    assert str(durante).count("retangulo") == 1

    cena.MOTOR.jogar(conteudo, estado, {"tipo": "finalizar"}, AGORA)
    fim = cena.MOTOR.visivel(conteudo, estado, AGORA)
    assert len(fim["todos_erros"]) == 7
    assert fim["classificacao"]["titulo"] == "Olhe de novo"


def test_perceber_clique_fora_da_cena_e_recusado() -> None:
    conteudo, estado = partida_perceber()
    with pytest.raises(Conflito):
        clicar(conteudo, estado, 900, 10)


# --------------------------------------------------------------------------
# Decidir · Caminhos da Decisão
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("primeira", "segunda", "pontos", "final"),
    [
        (0, 0, 30, "recover"),
        (0, 1, 0, "worst"),
        (1, 0, 100, "best"),
        (1, 1, 80, "mid"),
        (1, 2, 60, "shift"),
        (2, 0, 50, "recover"),
        (2, 1, 20, "worst"),
    ],
)
def test_decidir_os_sete_caminhos(primeira, segunda, pontos, final) -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)

    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "escolher", "opcao": primeira}, AGORA)
    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "escolher", "opcao": segunda}, AGORA)

    assert caminhos.MOTOR.terminou(estado)
    assert caminhos.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal(pontos)
    assert estado["final"] == final


def test_decidir_pistas_custam_prazo_e_acabam() -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)

    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "pista", "indice": 0}, AGORA)
    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "pista", "indice": 2}, AGORA)

    assert estado["medidores"]["pr"] == 54
    assert estado["fichas"] == 0
    with pytest.raises(Conflito):
        caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "pista", "indice": 1}, AGORA)
    assert caminhos.MOTOR.pontos(conteudo, estado, AGORA, abandonada=True) == 0


def test_decidir_nao_mostra_pontos_antes_de_escolher() -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)

    tela = caminhos.MOTOR.visivel(conteudo, estado, AGORA)

    assert "pontos" not in str(tela["cena"])
    assert "efeito" not in str(tela["cena"])
    assert all(pista["texto"] is None for pista in tela["cena"]["pistas"])


# --------------------------------------------------------------------------
# Melhorar · Por quê, por quê?
# --------------------------------------------------------------------------
def responder_niveis(conteudo, estado, erros_antes: list[int]) -> None:
    for nivel, erros in zip(conteudo["niveis"], erros_antes, strict=True):
        certa = next(i for i, opcao in enumerate(nivel["opcoes"]) if opcao.get("correta"))
        erradas = [i for i in range(len(nivel["opcoes"])) if i != certa]
        for indice in erradas[:erros]:
            retorno = cadeia.MOTOR.jogar(conteudo, estado, {"tipo": "causa", "opcao": indice}, AGORA)
            assert retorno["resultado"] == "errada"
            assert retorno["feedback"]
        cadeia.MOTOR.jogar(conteudo, estado, {"tipo": "causa", "opcao": certa}, AGORA)


@pytest.mark.parametrize(
    ("erros", "melhoria", "pontos"),
    [
        ([0, 0, 0], 2, 100),
        ([1, 0, 0], 2, 80),
        ([0, 0, 0], 1, 75),
        ([2, 1, 1], 0, 0),
    ],
)
def test_melhorar_so_pontua_o_que_acerta_de_primeira(erros, melhoria, pontos) -> None:
    conteudo = ler("melhorar")
    estado = cadeia.MOTOR.iniciar(conteudo, "s", AGORA)

    responder_niveis(conteudo, estado, erros)
    cadeia.MOTOR.jogar(conteudo, estado, {"tipo": "melhoria", "opcao": melhoria}, AGORA)

    assert cadeia.MOTOR.terminou(estado)
    assert cadeia.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal(pontos)


def test_melhorar_opcao_descartada_nao_volta() -> None:
    conteudo = ler("melhorar")
    estado = cadeia.MOTOR.iniciar(conteudo, "s", AGORA)
    cadeia.MOTOR.jogar(conteudo, estado, {"tipo": "causa", "opcao": 0}, AGORA)

    with pytest.raises(Conflito):
        cadeia.MOTOR.jogar(conteudo, estado, {"tipo": "causa", "opcao": 0}, AGORA)
    tela = cadeia.MOTOR.visivel(conteudo, estado, AGORA)
    assert tela["opcoes"][0]["descartada"] is True
    assert "correta" not in str(tela)


# --------------------------------------------------------------------------
# Agir · Contra o Relógio
# --------------------------------------------------------------------------
def jogar_carta(conteudo, estado, codigo: str, segundos: float):
    indice = next(i for i, carta in enumerate(conteudo["cartas"]) if carta["codigo"] == codigo)
    token = next(item["id"] for item in estado["ordem"] if item["indice"] == indice)
    return relogio.MOTOR.jogar(
        conteudo, estado, {"tipo": "carta", "carta": token}, AGORA + timedelta(seconds=segundos)
    )


SEQUENCIA = [
    ("conter", 5),
    ("comunicar", 8),
    ("segregar", 9),
    ("registrar", 10),
    ("causa", 12),
    ("corrigir", 15),
    ("verificar", 20),
]


def test_agir_itens_seguem_a_formula_do_relogio() -> None:
    """0,3t + 0,002t² até parar; 0,05/s depois; zero depois de corrigir."""
    conteudo = ler("agir")
    estado = relogio.MOTOR.iniciar(conteudo, "s", AGORA)

    for codigo, segundos in SEQUENCIA:
        jogar_carta(conteudo, estado, codigo, segundos)

    # 0,3·5 + 0,002·25 = 1,55; mais 0,05 · (15 − 5) = 0,5.
    assert estado["itens_final"] == pytest.approx(2.05)
    assert relogio.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal("98.00")


def test_agir_armadilha_e_fora_de_ordem_somam_itens() -> None:
    conteudo = ler("agir")
    estado = relogio.MOTOR.iniciar(conteudo, "s", AGORA)

    assert jogar_carta(conteudo, estado, "lote", 1)["resultado"] == "armadilha"
    assert jogar_carta(conteudo, estado, "causa", 2)["resultado"] == "fora_de_ordem"
    for codigo, segundos in SEQUENCIA:
        jogar_carta(conteudo, estado, codigo, segundos)

    assert estado["itens_final"] == pytest.approx(2.05 + 5 + 2)
    assert relogio.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal("91.00")
    with pytest.raises(Conflito):
        jogar_carta(conteudo, estado, "lote", 30)


def test_agir_partida_sem_fim_vale_zero() -> None:
    conteudo = ler("agir")
    estado = relogio.MOTOR.iniciar(conteudo, "s", AGORA)
    jogar_carta(conteudo, estado, "conter", 3)

    assert relogio.MOTOR.pontos(conteudo, estado, AGORA, abandonada=True) == Decimal("0.00")


def test_agir_codigo_da_carta_nao_revela_o_que_ela_e() -> None:
    conteudo = ler("agir")
    estado = relogio.MOTOR.iniciar(conteudo, "s", AGORA)

    tela = relogio.MOTOR.visivel(conteudo, estado, AGORA + timedelta(seconds=10))

    codigos = {carta["codigo"] for carta in conteudo["cartas"]}
    assert not any(carta["id"] in codigos for carta in tela["cartas"])
    assert "armadilha" not in str([carta for carta in tela["cartas"]]).replace(
        "'situacao': 'disponivel'", ""
    )
    assert tela["itens"] == pytest.approx(0.3 * 10 + 0.002 * 100)
