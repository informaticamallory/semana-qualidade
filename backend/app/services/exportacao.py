"""Exportação dos relatórios da gestão em Excel (seção 20.5).

Regra inegociável: **nenhuma planilha carrega segredo**. Senhas, hashes,
códigos de ativação e tokens de sessão não têm coluna aqui, e a montagem de
cada aba parte das linhas já calculadas em ``relatorios``, que também não os
expõem. Um teste varre todas as abas geradas procurando esses termos.
"""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.tempo import agora_utc, para_local
from app.models.campanha import Campanha
from app.models.enums import StatusSugestao, TipoQuestao
from app.services import relatorios
from app.services.relatorios import (
    LinhaElegivel,
    LinhaParticipacao,
    LinhaPontuacao,
    LinhaRespostas,
    LinhaSugestao,
)
from app.services.sugestoes import ROTULO_BENEFICIO

CABECALHO_FUNDO = PatternFill("solid", fgColor="192744")
CABECALHO_FONTE = Font(color="FFFFFF", bold=True)

SITUACOES = {
    "NAO_INICIADA": "Não iniciada",
    "EM_ANDAMENTO": "Em andamento",
    "CONCLUIDA": "Concluída",
}

DIFICULDADES = {
    "FACIL": "Fácil",
    "MEDIA": "Média",
    "DIFICIL": "Difícil",
    "SEM_BASE": "Sem base para classificar",
}

# A planilha é lida por pessoas: nenhuma célula sai com o código do enum.
TIPOS_QUESTAO = {
    TipoQuestao.MULTIPLA_ESCOLHA: "Múltipla escolha",
    TipoQuestao.VERDADEIRO_FALSO: "Verdadeiro ou falso",
    TipoQuestao.CHECKBOX: "Múltipla seleção",
    TipoQuestao.DESCRITIVA: "Resposta descritiva",
    TipoQuestao.ENCONTRE_ERROS: "Encontre os erros na imagem",
    TipoQuestao.ORDENAR_ETAPAS: "Ordenar etapas",
    TipoQuestao.ASSOCIACAO: "Associação de colunas",
    TipoQuestao.DECISAO_SITUACIONAL: "Decisão situacional",
}

STATUS_SUGESTAO = {
    StatusSugestao.RECEBIDA: "Recebida",
    StatusSugestao.EM_ANALISE: "Em análise",
    StatusSugestao.AVALIADA: "Avaliada",
    StatusSugestao.SELECIONADA: "Selecionada entre as melhores",
    StatusSugestao.NAO_SELECIONADA: "Não selecionada",
    StatusSugestao.APROVADA: "Aprovada",
    StatusSugestao.IMPLEMENTADA: "Implementada",
}


def _texto_data(valor: datetime | None) -> str:
    """Data e hora em horário local, como texto.

    Texto, e não ``datetime``: o Excel reescreveria o fuso conforme a máquina
    de quem abre o arquivo, e o relatório deixaria de bater com a tela.
    """
    return para_local(valor).strftime("%d/%m/%Y %H:%M") if valor else ""


def _numero(valor: Decimal | None) -> float | str:
    return float(valor) if valor is not None else ""


def _montar(planilha: Workbook, titulo: str, colunas: list[str]) -> Worksheet:
    aba = planilha.create_sheet(titulo[:31])
    aba.append(colunas)
    for indice, largura in enumerate(colunas, start=1):
        celula = aba.cell(row=1, column=indice)
        celula.fill = CABECALHO_FUNDO
        celula.font = CABECALHO_FONTE
        celula.alignment = Alignment(vertical="center")
        aba.column_dimensions[get_column_letter(indice)].width = max(
            14, min(46, len(largura) + 6)
        )
    aba.freeze_panes = "A2"
    return aba


def _finalizar(planilha: Workbook) -> bytes:
    if "Sheet" in planilha.sheetnames:
        del planilha["Sheet"]
    saida = io.BytesIO()
    planilha.save(saida)
    return saida.getvalue()


def _identificacao(aba: Worksheet, coluna_matricula: int) -> None:
    """Matrícula como texto, para que 000123 não vire 123 no Excel."""
    for linha in aba.iter_rows(
        min_row=2, min_col=coluna_matricula, max_col=coluna_matricula
    ):
        for celula in linha:
            celula.number_format = "@"


def _capa(planilha: Workbook, campanha: Campanha, relatorio: str, filtros: dict[str, Any]) -> None:
    """Identifica o que foi exportado, para a planilha não virar número solto."""
    aba = planilha.create_sheet("Sobre", 0)
    aba.column_dimensions["A"].width = 26
    aba.column_dimensions["B"].width = 56

    linhas = [
        ("Relatório", relatorio),
        ("Campanha", campanha.nome),
        ("Período", f"{campanha.data_inicio:%d/%m/%Y} a {campanha.data_fim:%d/%m/%Y}"),
        ("Gerado em", _texto_data(agora_utc())),
    ]
    aplicados = [f"{nome}: {valor}" for nome, valor in filtros.items() if valor]
    linhas.append(("Filtros aplicados", "; ".join(aplicados) if aplicados else "Nenhum"))

    for rotulo, valor in linhas:
        aba.append([rotulo, valor])
        aba.cell(row=aba.max_row, column=1).font = Font(bold=True)


# --------------------------------------------------------------------------
# Participação (seção 20.1)
# --------------------------------------------------------------------------
def participacao(
    campanha: Campanha, linhas: list[LinhaParticipacao], filtros: dict[str, Any]
) -> bytes:
    planilha = Workbook()
    _capa(planilha, campanha, "Participação", filtros)
    aba = _montar(
        planilha,
        "Participação",
        [
            "Nome",
            "Matrícula",
            "Setor",
            "Turno",
            "Início da jornada",
            "Estações concluídas",
            "Total de estações",
            "Conclusão",
            "Situação",
            "Pontos",
            # O desempate do ranking (só a gestão vê; ver services.cronometro).
            "Tempo nas estações com tempo (segundos)",
        ],
    )

    for linha in linhas:
        aba.append(
            [
                linha.nome_completo,
                linha.matricula,
                linha.setor or "",
                linha.turno or "",
                _texto_data(linha.iniciado_em),
                linha.estacoes_concluidas,
                linha.total_estacoes,
                _texto_data(linha.concluido_em),
                SITUACOES.get(linha.situacao, linha.situacao),
                _numero(linha.pontos),
                _numero(linha.tempo_segundos),
            ]
        )

    _identificacao(aba, 2)
    return _finalizar(planilha)


# --------------------------------------------------------------------------
# Respostas (seção 20.2)
# --------------------------------------------------------------------------
def respostas(
    campanha: Campanha, linhas: list[LinhaRespostas], filtros: dict[str, Any]
) -> bytes:
    planilha = Workbook()
    _capa(planilha, campanha, "Respostas por pergunta", filtros)

    resumo = _montar(
        planilha,
        "Perguntas",
        [
            "Pergunta",
            "Estação",
            "Tipo",
            "Respostas recebidas",
            "Respostas consideradas",
            "Acertos",
            "% de acerto",
            "Média de pontos",
            "Dificuldade",
        ],
    )
    for linha in linhas:
        resumo.append(
            [
                linha.questao,
                linha.estacao or "",
                TIPOS_QUESTAO.get(linha.tipo, linha.tipo.value),
                linha.total_respostas,
                linha.respostas_consideradas,
                linha.acertos if linha.correcao_automatica else "",
                (
                    linha.percentual_acerto / 100
                    if linha.percentual_acerto is not None
                    else ""
                ),
                _numero(linha.media_pontos),
                DIFICULDADES.get(linha.dificuldade, linha.dificuldade),
            ]
        )
    for celulas in resumo.iter_rows(min_row=2, min_col=7, max_col=7):
        for celula in celulas:
            celula.number_format = "0%"

    alternativas = _montar(
        planilha,
        "Alternativas",
        ["Pergunta", "Alternativa", "É a correta", "Marcações", "% das marcações"],
    )
    for linha in linhas:
        for alternativa in linha.alternativas:
            alternativas.append(
                [
                    linha.questao,
                    alternativa.texto,
                    "Sim" if alternativa.correta else "Não",
                    alternativa.escolhas,
                    alternativa.percentual / 100,
                ]
            )
    for celulas in alternativas.iter_rows(min_row=2, min_col=5, max_col=5):
        for celula in celulas:
            celula.number_format = "0%"

    # Respostas abertas vão como texto, sem nenhuma classificação automática
    # de certo ou errado (seções 10.2 e 20.2).
    abertas = _montar(planilha, "Respostas abertas", ["Pergunta", "Resposta enviada"])
    for linha in linhas:
        if linha.tipo is not TipoQuestao.DESCRITIVA:
            continue
        for texto in linha.textos:
            abertas.append([linha.questao, texto])
    abertas.column_dimensions["B"].width = 90

    return _finalizar(planilha)


# --------------------------------------------------------------------------
# Pontuação (seção 20.3)
# --------------------------------------------------------------------------
def pontuacao(
    campanha: Campanha, linhas: list[LinhaPontuacao], filtros: dict[str, Any]
) -> bytes:
    planilha = Workbook()
    _capa(planilha, campanha, "Pontuação", filtros)
    aba = _montar(
        planilha,
        "Pontuação",
        [
            "Participante",
            "Matrícula",
            "Setor",
            "Origem",
            "Descrição",
            "Pontuação original",
            "Dias de atraso",
            "Fator de redução",
            "Pontuação final",
            "Total acumulado",
            "Posição no ranking",
        ],
    )

    for linha in linhas:
        aba.append(
            [
                linha.nome_completo,
                linha.matricula,
                linha.setor or "",
                linha.origem,
                linha.descricao,
                _numero(linha.pontuacao_original),
                linha.dias_atraso,
                _numero(linha.fator_reducao),
                _numero(linha.pontuacao_final),
                _numero(linha.total_acumulado),
                linha.posicao or "",
            ]
        )

    _identificacao(aba, 2)
    return _finalizar(planilha)


# --------------------------------------------------------------------------
# Sugestões (seção 20.4)
# --------------------------------------------------------------------------
def sugestoes(
    campanha: Campanha, linhas: list[LinhaSugestao], filtros: dict[str, Any]
) -> bytes:
    planilha = Workbook()
    _capa(planilha, campanha, "Ideias de melhoria", filtros)
    aba = _montar(
        planilha,
        "Ideias",
        [
            "Autor",
            "Matrícula",
            "Setor",
            "Descrição",
            "Benefícios",
            "Enviada em",
            "Situação",
            "Destaque",
            "Pontuável",
            "Avaliador",
            "Nota original",
            "Dias de atraso",
            "Fator de redução",
            "Pontos finais",
            "Avaliada em",
            "Justificativa",
        ],
    )

    for linha in linhas:
        aba.append(
            [
                linha.nome_completo,
                linha.matricula,
                linha.setor or "",
                linha.descricao,
                ", ".join(
                    ROTULO_BENEFICIO.get(codigo, codigo) for codigo in linha.beneficios
                ),
                _texto_data(linha.enviado_em),
                STATUS_SUGESTAO.get(linha.status, linha.status.value),
                "Sim" if linha.destaque else "Não",
                "Sim" if linha.pontuavel else "Não",
                linha.avaliador or "",
                _numero(linha.nota_original),
                linha.dias_atraso,
                _numero(linha.fator_reducao),
                _numero(linha.pontuacao_final),
                _texto_data(linha.avaliado_em),
                linha.justificativa or "",
            ]
        )

    _identificacao(aba, 2)
    aba.column_dimensions["D"].width = 70
    aba.column_dimensions["P"].width = 60
    return _finalizar(planilha)


# --------------------------------------------------------------------------
# Elegíveis à premiação (seção 21)
# --------------------------------------------------------------------------
def brinde_do_dia(campanha: Campanha, resultado: relatorios.BrindeDoDia) -> bytes:
    """Lista do sorteio dos brindes do dia, para levar ao sistema de sorteio."""
    planilha = Workbook()
    _capa(
        planilha,
        campanha,
        "Brinde do dia",
        {
            "Dia": f"{resultado.dia:%d/%m/%Y}",
            "Estações do dia": ", ".join(resultado.estacoes) or "nenhuma",
            "Concorrem": len(resultado.participantes),
            "Regra": "Iniciou todas as estações do dia até a hora desta lista",
        },
    )
    aba = _montar(
        planilha, "Brinde do dia", ["Nome", "Matrícula", "Setor", "Turno", "Ficou elegível em"]
    )
    for linha in resultado.participantes:
        aba.append(
            [
                linha.nome_completo,
                linha.matricula,
                linha.setor or "",
                linha.turno or "",
                _texto_data(linha.completou_em),
            ]
        )
    _identificacao(aba, 2)
    return _finalizar(planilha)


def elegiveis(
    campanha: Campanha, linhas: list[LinhaElegivel], somente_elegiveis: bool
) -> bytes:
    planilha = Workbook()
    resumo = relatorios.resumo_elegibilidade(linhas)
    _capa(
        planilha,
        campanha,
        "Elegibilidade para premiação",
        {
            "Mostrando": "Apenas elegíveis" if somente_elegiveis else "Todos os inscritos",
            "Elegíveis": resumo["elegiveis"],
            "Não elegíveis": resumo["nao_elegiveis"],
        },
    )
    aba = _montar(
        planilha,
        "Elegíveis",
        [
            "Nome",
            "Matrícula",
            "Setor",
            "Turno",
            "Elegível",
            "Motivo",
            "Conclusão",
            "Pontos",
        ],
    )

    for linha in linhas:
        if somente_elegiveis and not linha.elegivel:
            continue
        aba.append(
            [
                linha.nome_completo,
                linha.matricula,
                linha.setor or "",
                linha.turno or "",
                "Sim" if linha.elegivel else "Não",
                linha.motivo,
                _texto_data(linha.concluido_em),
                _numero(linha.pontos),
            ]
        )

    _identificacao(aba, 2)
    aba.column_dimensions["F"].width = 46
    return _finalizar(planilha)
