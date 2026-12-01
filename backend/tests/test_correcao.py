"""Motor de correção automática (seção 10)."""

from __future__ import annotations

from decimal import Decimal

from app.models.enums import FormaRegiao, TipoQuestao
from app.models.questao import Alternativa, Questao, RegiaoInterativa
from app.services.correcao import corrigir


def _questao(tipo: TipoQuestao, pontos: str = "100.00", **config) -> Questao:
    questao = Questao(
        campanha_id=1,
        tipo=tipo,
        titulo="Teste",
        enunciado="Enunciado",
        pontuacao_maxima=Decimal(pontos),
        config=config,
    )
    questao.alternativas = []
    questao.regioes = []
    return questao


def _alternativa(id_: int, texto: str, **ajustes) -> Alternativa:
    item = Alternativa(questao_id=1, ordem=id_, texto=texto, correta=False)
    item.id = id_
    for campo, valor in ajustes.items():
        setattr(item, campo, valor)
    return item


def _regiao(id_: int, x: str, y: str, **ajustes) -> RegiaoInterativa:
    regiao = RegiaoInterativa(
        questao_id=1,
        ordem=id_,
        forma=FormaRegiao.CIRCULO,
        x=Decimal(x),
        y=Decimal(y),
        raio=Decimal("0.05"),
        rotulo=f"Erro {id_}",
        pontos=Decimal("0.00"),
    )
    regiao.id = id_
    for campo, valor in ajustes.items():
        setattr(regiao, campo, valor)
    return regiao


# --------------------------------------------------------------------------
# Escolha única
# --------------------------------------------------------------------------
def test_multipla_escolha_certa_vale_tudo() -> None:
    questao = _questao(TipoQuestao.MULTIPLA_ESCOLHA, "20.00")
    questao.alternativas = [
        _alternativa(1, "Revisão 01"),
        _alternativa(2, "Revisão 03", correta=True),
    ]

    resultado = corrigir(questao, {"alternativa_id": 2})

    assert resultado.correta is True
    assert resultado.pontuacao_bruta == Decimal("20.00")


def test_multipla_escolha_errada_vale_zero() -> None:
    questao = _questao(TipoQuestao.MULTIPLA_ESCOLHA, "20.00")
    questao.alternativas = [
        _alternativa(1, "Revisão 01"),
        _alternativa(2, "Revisão 03", correta=True),
    ]

    resultado = corrigir(questao, {"alternativa_id": 1})

    assert resultado.correta is False
    assert resultado.pontuacao_bruta == Decimal("0.00")
    assert resultado.detalhe["alternativa_correta_id"] == 2


def test_decisao_situacional_guarda_a_justificativa_para_analise() -> None:
    questao = _questao(TipoQuestao.DECISAO_SITUACIONAL, "30.00")
    questao.alternativas = [_alternativa(1, "Liberar"), _alternativa(2, "Reter", correta=True)]

    resultado = corrigir(questao, {"alternativa_id": 2, "justificativa": "Falta registro."})

    assert resultado.correta is True
    assert resultado.pontuacao_bruta == Decimal("30.00")


# --------------------------------------------------------------------------
# Múltipla seleção
# --------------------------------------------------------------------------
def test_checkbox_exato_vale_tudo() -> None:
    questao = _questao(TipoQuestao.CHECKBOX, "30.00")
    questao.alternativas = [
        _alternativa(1, "Comunicar", correta=True),
        _alternativa(2, "Registrar", correta=True),
        _alternativa(3, "Esconder"),
    ]

    resultado = corrigir(questao, {"alternativas_ids": [1, 2]})

    assert resultado.correta is True
    assert resultado.pontuacao_bruta == Decimal("30.00")


def test_checkbox_parcial_vale_proporcional() -> None:
    questao = _questao(TipoQuestao.CHECKBOX, "30.00")
    questao.alternativas = [
        _alternativa(1, "Comunicar", correta=True),
        _alternativa(2, "Registrar", correta=True),
        _alternativa(3, "Esconder"),
    ]

    resultado = corrigir(questao, {"alternativas_ids": [1]})

    assert resultado.correta is False
    assert resultado.pontuacao_bruta == Decimal("15.00")


def test_checkbox_respeita_os_pesos_do_gestor() -> None:
    questao = _questao(TipoQuestao.CHECKBOX, "30.00")
    questao.alternativas = [
        _alternativa(1, "Comunicar", correta=True, peso=Decimal("20.00")),
        _alternativa(2, "Registrar", correta=True, peso=Decimal("10.00")),
        _alternativa(3, "Esconder"),
    ]

    resultado = corrigir(questao, {"alternativas_ids": [1]})

    assert resultado.pontuacao_bruta == Decimal("20.00")


def test_checkbox_sem_pontuacao_parcial_e_tudo_ou_nada() -> None:
    questao = _questao(TipoQuestao.CHECKBOX, "30.00", pontuacao_parcial=False)
    questao.alternativas = [
        _alternativa(1, "Comunicar", correta=True),
        _alternativa(2, "Registrar", correta=True),
    ]

    assert corrigir(questao, {"alternativas_ids": [1]}).pontuacao_bruta == Decimal("0.00")
    assert corrigir(questao, {"alternativas_ids": [1, 2]}).pontuacao_bruta == Decimal("30.00")


def test_checkbox_nunca_fica_negativo() -> None:
    """Seção 10.2: não existe pontuação negativa."""
    questao = _questao(TipoQuestao.CHECKBOX, "30.00", penaliza_incorreta=True)
    questao.alternativas = [
        _alternativa(1, "Comunicar", correta=True),
        _alternativa(2, "Errada A"),
        _alternativa(3, "Errada B"),
        _alternativa(4, "Errada C"),
    ]

    resultado = corrigir(questao, {"alternativas_ids": [2, 3, 4]})

    assert resultado.pontuacao_bruta == Decimal("0.00")


# --------------------------------------------------------------------------
# Ordenação
# --------------------------------------------------------------------------
def test_ordenacao_certa_vale_tudo() -> None:
    questao = _questao(TipoQuestao.ORDENAR_ETAPAS, "40.00")
    questao.alternativas = [
        _alternativa(1, "Primeira", posicao_correta=1),
        _alternativa(2, "Segunda", posicao_correta=2),
        _alternativa(3, "Terceira", posicao_correta=3),
        _alternativa(4, "Quarta", posicao_correta=4),
    ]

    resultado = corrigir(questao, {"ordem": [1, 2, 3, 4]})

    assert resultado.correta is True
    assert resultado.pontuacao_bruta == Decimal("40.00")


def test_ordenacao_parcial_conta_posicoes_certas() -> None:
    questao = _questao(TipoQuestao.ORDENAR_ETAPAS, "40.00")
    questao.alternativas = [
        _alternativa(1, "Primeira", posicao_correta=1),
        _alternativa(2, "Segunda", posicao_correta=2),
        _alternativa(3, "Terceira", posicao_correta=3),
        _alternativa(4, "Quarta", posicao_correta=4),
    ]

    # Duas primeiras no lugar, duas últimas trocadas.
    resultado = corrigir(questao, {"ordem": [1, 2, 4, 3]})

    assert resultado.correta is False
    assert resultado.pontuacao_bruta == Decimal("20.00")
    assert resultado.detalhe["posicoes_certas"] == 2


# --------------------------------------------------------------------------
# Associação
# --------------------------------------------------------------------------
def test_associacao_usa_o_mapa_da_permutacao() -> None:
    questao = _questao(TipoQuestao.ASSOCIACAO, "40.00")
    questao.alternativas = [
        _alternativa(1, "Produto sem identificação", texto_par="Identificar"),
        _alternativa(2, "Registro incompleto", texto_par="Completar o registro"),
    ]

    # Coluna B embaralhada: p0 corresponde à alternativa 2, p1 à alternativa 1.
    mapa = {"p0": 2, "p1": 1}

    tudo_certo = corrigir(
        questao,
        {"pares": [{"a": 2, "b": "p0"}, {"a": 1, "b": "p1"}]},
        mapa_pares=mapa,
    )
    assert tudo_certo.correta is True
    assert tudo_certo.pontuacao_bruta == Decimal("40.00")

    metade = corrigir(
        questao,
        {"pares": [{"a": 1, "b": "p0"}, {"a": 1, "b": "p1"}]},
        mapa_pares=mapa,
    )
    assert metade.pontuacao_bruta == Decimal("20.00")


# --------------------------------------------------------------------------
# Identificação de erros na imagem
# --------------------------------------------------------------------------
def test_erros_na_imagem_conta_cliques_dentro_das_regioes() -> None:
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "70.00")
    questao.regioes = [
        _regiao(1, "0.20", "0.30"),
        _regiao(2, "0.60", "0.40"),
    ]

    resultado = corrigir(
        questao, {"cliques": [{"x": 0.21, "y": 0.31}, {"x": 0.62, "y": 0.41}]}
    )

    assert resultado.correta is True
    assert resultado.pontuacao_bruta == Decimal("70.00")
    assert len(resultado.detalhe["encontrados"]) == 2


def test_erros_na_imagem_conta_cada_erro_uma_vez() -> None:
    """Seção 10.2: clicar duas vezes no mesmo erro não dobra a pontuação."""
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "70.00")
    questao.regioes = [_regiao(1, "0.20", "0.30"), _regiao(2, "0.60", "0.40")]

    resultado = corrigir(
        questao,
        {"cliques": [{"x": 0.20, "y": 0.30}, {"x": 0.21, "y": 0.29}]},
    )

    assert len(resultado.detalhe["encontrados"]) == 1
    assert resultado.detalhe["cliques_errados"] == 1
    assert resultado.pontuacao_bruta == Decimal("35.00")


def test_erros_na_imagem_fora_das_regioes_nao_pontua() -> None:
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "70.00")
    questao.regioes = [_regiao(1, "0.20", "0.30")]

    resultado = corrigir(questao, {"cliques": [{"x": 0.90, "y": 0.90}]})

    assert resultado.correta is False
    assert resultado.pontuacao_bruta == Decimal("0.00")
    assert resultado.detalhe["cliques_errados"] == 1
    assert len(resultado.detalhe["nao_encontrados"]) == 1


def test_erros_na_imagem_respeita_pontuacao_por_erro() -> None:
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "70.00")
    questao.regioes = [
        _regiao(1, "0.20", "0.30", pontos=Decimal("50.00")),
        _regiao(2, "0.60", "0.40", pontos=Decimal("20.00")),
    ]

    resultado = corrigir(questao, {"cliques": [{"x": 0.20, "y": 0.30}]})

    assert resultado.pontuacao_bruta == Decimal("50.00")


def test_regiao_retangular_usa_a_area_definida() -> None:
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "10.00")
    questao.regioes = [
        _regiao(
            1,
            "0.50",
            "0.50",
            forma=FormaRegiao.RETANGULO,
            raio=None,
            largura=Decimal("0.40"),
            altura=Decimal("0.10"),
        )
    ]

    dentro = corrigir(questao, {"cliques": [{"x": 0.68, "y": 0.52}]})
    fora = corrigir(questao, {"cliques": [{"x": 0.50, "y": 0.70}]})

    assert dentro.pontuacao_bruta == Decimal("10.00")
    assert fora.pontuacao_bruta == Decimal("0.00")


def test_explicacao_do_erro_acompanha_o_resultado() -> None:
    questao = _questao(TipoQuestao.ENCONTRE_ERROS, "10.00")
    questao.regioes = [
        _regiao(1, "0.20", "0.30", explicacao="Sempre confira a revisão vigente.")
    ]

    resultado = corrigir(questao, {"cliques": [{"x": 0.20, "y": 0.30}]})

    assert resultado.detalhe["encontrados"][0]["explicacao"] == (
        "Sempre confira a revisão vigente."
    )


# --------------------------------------------------------------------------
# Descritiva
# --------------------------------------------------------------------------
def test_descritiva_fica_pendente_sem_nota_automatica() -> None:
    """Seção 10.2: nenhuma nota automática para texto aberto."""
    questao = _questao(TipoQuestao.DESCRITIVA, "50.00")

    resultado = corrigir(questao, {"texto": "Proponho revisar o fluxo de recebimento."})

    assert resultado.avaliacao_pendente is True
    assert resultado.correta is None
    assert resultado.pontuacao_bruta == Decimal("0.00")
