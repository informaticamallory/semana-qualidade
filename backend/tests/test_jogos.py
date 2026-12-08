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


def fora(conteudo: dict, codigo: str) -> tuple[float, float]:
    """Um ponto da cena longe de qualquer erro (com a tolerância)."""
    erros = next(c for c in conteudo["cenas"] if c["codigo"] == codigo)["erros"]
    tol = conteudo["tolerancia"]
    for y in range(5, conteudo["altura"], 10):
        for x in range(5, conteudo["largura"], 10):
            if not any(
                e["retangulo"][0] - tol <= x <= e["retangulo"][0] + e["retangulo"][2] + tol
                and e["retangulo"][1] - tol <= y <= e["retangulo"][1] + e["retangulo"][3] + tol
                for e in erros
            ):
                return float(x), float(y)
    raise AssertionError("cena sem ponto livre")


def jogar_cena(codigo: str, achar: list[int], errados: int):
    """Erra primeiro (para a partida não terminar antes), depois acha."""
    conteudo, estado = partida_perceber(codigo)
    for _ in range(errados):
        assert clicar(conteudo, estado, *fora(conteudo, codigo))["resultado"] == "errou"
    for indice in achar:
        assert clicar(conteudo, estado, *centro(conteudo, codigo, indice))["resultado"] == (
            "encontrou"
        )
    if estado["fim"] is None:
        cena.MOTOR.jogar(conteudo, estado, {"tipo": "finalizar"}, AGORA)
    return conteudo, estado


@pytest.mark.parametrize(
    ("codigo", "achar", "errados", "esperado"),
    [
        # Testes de aceite da especificação (nova pontuação, 03/12/2026).
        ("escritorio", [0, 1, 2, 3, 4, 5, 6], 0, "100.00"),
        ("escritorio", [0, 1, 2, 3, 4, 5, 6], 1, "98.00"),
        ("escritorio", [0, 1, 3, 4, 5, 6], 1, "79.30"),  # faltou o 3 (pasta pessoal)
        ("fabrica", [0, 1, 2, 3, 4, 5], 0, "75.00"),  # faltou o 7 (Política)
        ("fabrica", [0, 1, 2, 3, 4, 5, 6], 0, "100.00"),
        ("fabrica", [], 8, "0.00"),
        ("escritorio", [], 8, "0.00"),
    ],
)
def test_perceber_testes_de_aceite_da_especificacao(codigo, achar, errados, esperado) -> None:
    conteudo, estado = jogar_cena(codigo, achar, errados)
    pontos = cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False)
    assert pontos == Decimal(esperado)
    assert cena.MOTOR.visivel(conteudo, estado, AGORA)["pontos"] == esperado
    assert cena.MOTOR.detalhe(conteudo, estado)["pontos"] == esperado


def test_perceber_pesos_do_conteudo_somam_12_e_16() -> None:
    conteudo = ler("perceber")
    pesos = {c["codigo"]: [e["peso"] for e in c["erros"]] for c in conteudo["cenas"]}
    assert pesos == {"fabrica": [2, 2, 1, 1, 1, 2, 3], "escritorio": [2, 2, 3, 2, 3, 3, 1]}
    assert conteudo["desconto_clique_errado"] == 2


def test_perceber_pontos_nunca_ficam_negativos() -> None:
    # 1 fácil (1/12 × 100 = 8,3) e 7 cliques errados (−14): fica 0.
    conteudo, estado = jogar_cena("fabrica", [2], 7)
    assert estado["fim"] == "cliques_esgotados"
    assert cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal("0.00")


def test_perceber_sem_pesos_no_conteudo_cada_erro_vale_1() -> None:
    """Conteúdo antigo, sem ``peso``: o motor conta 1 por erro e desconto 2."""
    conteudo = ler("perceber")
    for c in conteudo["cenas"]:
        for e in c["erros"]:
            del e["peso"]
    del conteudo["desconto_clique_errado"]
    estado = cena.MOTOR.iniciar(conteudo, "s", AGORA)
    cena.MOTOR.jogar(conteudo, estado, {"tipo": "escolher_cena", "cena": "fabrica"}, AGORA)
    clicar(conteudo, estado, *fora(conteudo, "fabrica"))
    for indice in range(3):
        clicar(conteudo, estado, *centro(conteudo, "fabrica", indice))
    # 3/7 × 100 = 42,857 − 2 = 40,857 → 40,9
    assert cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=True) == Decimal("40.90")


def test_perceber_titulo_maximo_so_sem_clique_errado() -> None:
    conteudo, estado = jogar_cena("escritorio", list(range(7)), 0)
    assert cena.MOTOR.visivel(conteudo, estado, AGORA)["classificacao"]["titulo"] == (
        "Olhar de Qualidade!"
    )
    conteudo, estado = jogar_cena("escritorio", list(range(7)), 1)
    fim = cena.MOTOR.visivel(conteudo, estado, AGORA)
    assert fim["classificacao"]["titulo"] != "Olhar de Qualidade!"
    assert fim["cliques_errados"] == 1
    assert fim["desconto"] == 2


def test_perceber_detalhe_tem_os_campos_da_especificacao() -> None:
    conteudo, estado = jogar_cena("escritorio", [0, 1, 3, 4, 5, 6], 1)
    detalhe = cena.MOTOR.detalhe(conteudo, estado)
    assert detalhe == {
        "jogo": "CENA_COM_ERROS",
        "cena": "escritorio",
        "erros_encontrados": 6,
        "total_erros": 7,
        "erros_ids": [1, 2, 4, 5, 6, 7],
        "cliques_usados": 7,
        "cliques_errados": 1,
        "dificeis_encontrados": 2,
        "dificeis_total": 3,
        "pontos": "79.30",
        "motivo_fim": "finalizado_pelo_colaborador",
    }
    niveis = [e["nivel"] for e in cena.MOTOR.visivel(conteudo, estado, AGORA)["todos_erros"]]
    assert niveis == ["Médio", "Médio", "Difícil", "Médio", "Difícil", "Difícil", "Fácil"]


def test_perceber_abandonada_vale_o_progresso_com_o_desconto() -> None:
    conteudo, estado = partida_perceber("fabrica")
    clicar(conteudo, estado, *fora(conteudo, "fabrica"))
    clicar(conteudo, estado, *centro(conteudo, "fabrica", 6))  # Política, difícil: 3/12
    assert estado["fim"] is None
    # 25 − 2 = 23
    assert cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=True) == Decimal("23.00")
    assert cena.MOTOR.detalhe(conteudo, estado)["cliques_errados"] == 1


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
    # E não custa ponto: só o copo trincado (médio, 2/12 × 100 = 16,7).
    assert cena.MOTOR.pontos(conteudo, estado, AGORA, abandonada=True) == Decimal("16.70")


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
def escolher_original(conteudo: dict, estado: dict, original: int) -> dict:
    """Escolhe pela opção do conteúdo: acha a posição em que a tela a mostra."""
    posicao = estado["ordens"][estado["cena"]].index(original)
    return caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "escolher", "opcao": posicao}, AGORA)


@pytest.mark.parametrize(
    ("escolhas", "pontos", "final"),
    [
        # Os 18 finais do HTML de 07/12/2026 (comentário "Finais possíveis").
        ([1, 0, 0], 100, "best"),
        ([1, 0, 1], 90, "mid"),
        ([3, 0, 0], 88, "mid"),  # caminho do "best", mas sem 100: vira "mid"
        ([1, 0, 2], 87, "mid"),
        ([1, 0, 3], 83, "mid"),
        ([3, 0, 1], 78, "mid"),
        ([3, 0, 2], 75, "mid"),
        ([3, 0, 3], 71, "mid"),
        ([1, 1], 64, "mid"),
        ([1, 2], 58, "mid"),
        ([3, 1], 52, "mid"),
        ([1, 3], 48, "mid"),
        ([3, 2], 46, "mid"),
        ([2, 0], 45, "recover"),
        ([3, 3], 36, "mid"),
        ([0, 0], 30, "recover"),
        ([2, 1], 15, "worst"),
        ([0, 1], 0, "worst"),
    ],
)
def test_decidir_os_dezoito_finais(escolhas, pontos, final) -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)

    for original in escolhas:
        assert not caminhos.MOTOR.terminou(estado)
        escolher_original(conteudo, estado, original)

    assert caminhos.MOTOR.terminou(estado)
    assert caminhos.MOTOR.pontos(conteudo, estado, AGORA, abandonada=False) == Decimal(pontos)
    assert estado["final"] == final
    detalhe = caminhos.MOTOR.detalhe(conteudo, estado)
    assert [passo["opcao"] for passo in detalhe["caminho"]] == escolhas


def test_decidir_ordem_sorteada_fixa_na_partida() -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "semente-a", AGORA)
    ordem = estado["ordens"]["s1"]
    textos = [o["texto"] for o in conteudo["cenas"]["s1"]["opcoes"]]

    tela = caminhos.MOTOR.visivel(conteudo, estado, AGORA)
    assert [o["texto"] for o in tela["cena"]["opcoes"]] == [textos[i] for i in ordem]
    # A mesma semente dá a mesma ordem (recarregar não muda nada).
    assert caminhos.MOTOR.iniciar(conteudo, "semente-a", AGORA)["ordens"] == estado["ordens"]
    # Sementes diferentes sorteiam ordens diferentes em alguma partida.
    assert any(
        caminhos.MOTOR.iniciar(conteudo, f"outra-{n}", AGORA)["ordens"]["s1"] != ordem
        for n in range(10)
    )

    # A posição clicada vale a opção que estava naquela posição.
    retorno = caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "escolher", "opcao": 0}, AGORA)
    assert retorno["texto"] == textos[ordem[0]]
    assert retorno["opcao"] == 0


def test_decidir_partida_antiga_sem_sorteio_usa_a_ordem_do_conteudo() -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)
    del estado["ordens"]

    retorno = caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "escolher", "opcao": 1}, AGORA)

    assert retorno["texto"] == conteudo["cenas"]["s1"]["opcoes"][1]["texto"]
    assert estado["cena"] == "s2"


def test_decidir_pistas_custam_prazo_e_acabam() -> None:
    conteudo = ler("decidir")
    estado = caminhos.MOTOR.iniciar(conteudo, "s", AGORA)
    assert len(conteudo["cenas"]["s1"]["pistas"]) == 4

    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "pista", "indice": 0}, AGORA)
    caminhos.MOTOR.jogar(conteudo, estado, {"tipo": "pista", "indice": 3}, AGORA)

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


def test_agir_versao_revisada_tem_7_cartas_de_etapa_e_14_armadilhas() -> None:
    """Versão revisada recebida em 08/12/2026: armadilhas passaram de 9 para 14."""
    conteudo = ler("agir")
    cartas = conteudo["cartas"]
    codigos = [carta["codigo"] for carta in cartas]

    assert len(codigos) == len(set(codigos)) == 21
    assert sum(1 for carta in cartas if carta.get("armadilha")) == 14
    assert [carta["etapa"] for carta in cartas if not carta.get("armadilha")] == [0, 1, 1, 1, 2, 3, 4]
    for especial in ("carta_que_contem", "carta_que_para", "carta_final"):
        assert conteudo[especial] in codigos
    assert all(carta["texto"] and carta["feedback"] for carta in cartas)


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
