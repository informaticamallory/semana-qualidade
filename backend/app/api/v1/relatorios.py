"""Painel, relatórios, exportações e elegibilidade (seções 18.1, 20 e 21)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.api.deps import SessaoDB, UsuarioGestao
from app.core.erros import Conflito
from app.core.tempo import hoje_local
from app.models.campanha import Campanha
from app.models.enums import StatusSugestao
from app.schemas.comum import Pagina
from app.schemas.relatorio import (
    AcompanhamentoSaida,
    AreaComparadaSaida,
    BrindeDoDiaSaida,
    ContaSaida,
    ElegivelDoDiaSaida,
    ElegivelSaida,
    EstacaoAcompanhadaSaida,
    PainelElegibilidade,
    PainelGestor,
    ParticipacaoSaida,
    PontuacaoRelatorioSaida,
    RespostaRecebida,
    RespostasQuestaoSaida,
    ResumoElegibilidade,
    SugestaoRelatorioSaida,
    TripulacaoSaida,
)
from app.services import campanhas as servico_campanhas
from app.services import exportacao, relatorios, tripulacoes

router = APIRouter(prefix="/campanhas/{campanha_id}", tags=["Relatórios"])

TIPO_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

SetorId = Annotated[int | None, Query(description="Filtrar por setor")]
TurnoId = Annotated[int | None, Query(description="Filtrar por turno")]


def _planilha(conteudo: bytes, nome: str) -> Response:
    """Entrega o arquivo sem deixá-lo em cache compartilhado.

    ``filename*`` em UTF-8 porque os nomes têm acento, e ``private`` porque a
    planilha contém dados de pessoas identificadas.
    """
    seguro = quote(nome)
    return Response(
        content=conteudo,
        media_type=TIPO_EXCEL,
        headers={
            "Content-Disposition": f"attachment; filename=\"{seguro}\"; filename*=UTF-8''{seguro}",
            "Cache-Control": "private, no-store",
        },
    )


def _sufixo(campanha: Campanha) -> str:
    return f"{campanha.id}-{campanha.data_inicio:%Y%m%d}"


# --------------------------------------------------------------------------
# Painel (seção 18.1)
# --------------------------------------------------------------------------
@router.get("/painel", response_model=PainelGestor)
def painel(campanha_id: int, db: SessaoDB, autor: UsuarioGestao) -> PainelGestor:
    """Indicadores da campanha. Todos os números vêm do banco."""
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    return PainelGestor.model_validate(relatorios.dashboard(db, campanha))


@router.get("/ranking-areas", response_model=list[AreaComparadaSaida])
def ranking_areas(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao
) -> list[AreaComparadaSaida]:
    """Áreas pela participação (iniciaram ÷ colaboradores), com os setores de cada uma."""
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    return [
        AreaComparadaSaida.model_validate(area)
        for area in relatorios.comparar_areas(db, campanha)
    ]


@router.get("/ranking-tripulacoes", response_model=list[TripulacaoSaida])
def ranking_tripulacoes(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao
) -> list[TripulacaoSaida]:
    """Tripulações da #SDQ26 pela média de pontos por integrante. Só gestão.

    Não aparece para participantes nem no telão: a dependência
    ``UsuarioGestao`` barra qualquer outro perfil aqui no servidor.
    """
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    return [
        TripulacaoSaida.model_validate(tripulacao)
        for tripulacao in tripulacoes.comparar(db, campanha)
    ]


@router.get("/acompanhamento", response_model=AcompanhamentoSaida)
def acompanhamento(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao
) -> AcompanhamentoSaida:
    """Minha Jornada no modo de acompanhamento da gestão — só leitura.

    O gestor vê todas as estações, o que está liberado ou encerrado e o
    andamento dos participantes. Não há como responder por aqui: as rotas de
    resposta exigem o perfil de participante.
    """
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.participacao(db, campanha)
    return AcompanhamentoSaida(
        campanha_id=campanha.id,
        campanha=campanha.nome,
        status=campanha.status.value,
        data_inicio=campanha.data_inicio,
        data_fim=campanha.data_fim,
        total_inscritos=len(linhas),
        total_iniciaram=sum(1 for linha in linhas if linha.situacao != "NAO_INICIADA"),
        total_concluiram=sum(1 for linha in linhas if linha.situacao == "CONCLUIDA"),
        estacoes=[
            EstacaoAcompanhadaSaida.model_validate(item)
            for item in relatorios.acompanhamento(db, campanha)
        ],
    )


@router.get("/relatorios/contas", response_model=list[ContaSaida])
def relatorio_contas(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    situacao: Annotated[
        Literal["COM_CONTA", "SEM_CONTA"], Query(description="Com conta ou ainda sem conta")
    ] = "COM_CONTA",
) -> list[ContaSaida]:
    """Quem já criou a conta e quem da base do RH ainda não criou.

    A lista é a mesma em qualquer campanha (é a adesão ao sistema); a rota fica
    aqui para seguir a mesma permissão do painel que a mostra.
    """
    servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    return [ContaSaida.model_validate(linha) for linha in relatorios.contas(db, situacao)]


# --------------------------------------------------------------------------
# Participação (seção 20.1)
# --------------------------------------------------------------------------
@router.get("/relatorios/participacao", response_model=list[ParticipacaoSaida])
def relatorio_participacao(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    setor_id: SetorId = None,
    turno_id: TurnoId = None,
    situacao: Annotated[str | None, Query(description="Situação da jornada")] = None,
) -> list[ParticipacaoSaida]:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.participacao(
        db, campanha, setor_id=setor_id, turno_id=turno_id, situacao=situacao
    )
    return [ParticipacaoSaida.model_validate(linha) for linha in linhas]


@router.get("/relatorios/participacao.xlsx", response_class=Response)
def exportar_participacao(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    setor_id: SetorId = None,
    turno_id: TurnoId = None,
    situacao: Annotated[str | None, Query()] = None,
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.participacao(
        db, campanha, setor_id=setor_id, turno_id=turno_id, situacao=situacao
    )
    arquivo = exportacao.participacao(
        campanha,
        linhas,
        {"Setor": setor_id, "Turno": turno_id, "Situação": situacao},
    )
    return _planilha(arquivo, f"participacao-{_sufixo(campanha)}.xlsx")


# --------------------------------------------------------------------------
# Respostas (seção 20.2)
# --------------------------------------------------------------------------
@router.get("/relatorios/respostas", response_model=list[RespostasQuestaoSaida])
def relatorio_respostas(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    estacao_id: Annotated[int | None, Query(description="Filtrar por estação")] = None,
) -> list[RespostasQuestaoSaida]:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.respostas_por_questao(db, campanha, estacao_id=estacao_id)
    return [RespostasQuestaoSaida.model_validate(linha) for linha in linhas]


@router.get("/relatorios/respostas.xlsx", response_class=Response)
def exportar_respostas(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    estacao_id: Annotated[int | None, Query()] = None,
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.respostas_por_questao(
        db, campanha, estacao_id=estacao_id, limite_textos=5000
    )
    arquivo = exportacao.respostas(campanha, linhas, {"Estação": estacao_id})
    return _planilha(arquivo, f"respostas-{_sufixo(campanha)}.xlsx")


# --------------------------------------------------------------------------
# Pontuação (seção 20.3)
# --------------------------------------------------------------------------
@router.get("/relatorios/pontuacao", response_model=list[PontuacaoRelatorioSaida])
def relatorio_pontuacao(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    setor_id: SetorId = None,
    turno_id: TurnoId = None,
) -> list[PontuacaoRelatorioSaida]:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.pontuacao_detalhada(
        db, campanha, setor_id=setor_id, turno_id=turno_id
    )
    return [PontuacaoRelatorioSaida.model_validate(linha) for linha in linhas]


@router.get("/relatorios/pontuacao.xlsx", response_class=Response)
def exportar_pontuacao(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    setor_id: SetorId = None,
    turno_id: TurnoId = None,
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.pontuacao_detalhada(
        db, campanha, setor_id=setor_id, turno_id=turno_id
    )
    arquivo = exportacao.pontuacao(
        campanha, linhas, {"Setor": setor_id, "Turno": turno_id}
    )
    return _planilha(arquivo, f"pontuacao-{_sufixo(campanha)}.xlsx")


# --------------------------------------------------------------------------
# Sugestões (seção 20.4)
# --------------------------------------------------------------------------
@router.get("/relatorios/sugestoes", response_model=list[SugestaoRelatorioSaida])
def relatorio_sugestoes(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    status: Annotated[StatusSugestao | None, Query(description="Situação")] = None,
    setor_id: SetorId = None,
) -> list[SugestaoRelatorioSaida]:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.sugestoes_detalhadas(
        db, campanha, status=status, setor_id=setor_id
    )
    return [SugestaoRelatorioSaida.model_validate(linha) for linha in linhas]


@router.get("/relatorios/sugestoes.xlsx", response_class=Response)
def exportar_sugestoes(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    status: Annotated[StatusSugestao | None, Query()] = None,
    setor_id: SetorId = None,
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.sugestoes_detalhadas(
        db, campanha, status=status, setor_id=setor_id
    )
    arquivo = exportacao.sugestoes(
        campanha,
        linhas,
        {"Situação": status.value if status else None, "Setor": setor_id},
    )
    return _planilha(arquivo, f"sugestoes-{_sufixo(campanha)}.xlsx")


# --------------------------------------------------------------------------
# Respostas recebidas (§27, tela 31)
# --------------------------------------------------------------------------
@router.get("/respostas", response_model=Pagina[RespostaRecebida])
def listar_respostas(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    estacao_id: Annotated[int | None, Query()] = None,
    questao_id: Annotated[int | None, Query()] = None,
    usuario_id: Annotated[int | None, Query(description="Só as respostas desta pessoa")] = None,
    situacao: Annotated[
        str | None, Query(description="PENDENTE, CORRETA, INCORRETA ou AVALIADA")
    ] = None,
    busca: Annotated[str | None, Query(max_length=120, description="Nome ou matrícula")] = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Pagina[RespostaRecebida]:
    """Cada resposta enviada, com o que foi respondido e quanto valeu."""
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    if situacao and situacao not in relatorios.SITUACOES_RESPOSTA:
        raise Conflito("Situação inválida.")

    itens, total = relatorios.respostas_recebidas(
        db,
        campanha,
        estacao_id=estacao_id,
        questao_id=questao_id,
        usuario_id=usuario_id,
        situacao=situacao,
        busca=busca,
        pagina=pagina,
        tamanho=tamanho,
    )
    return Pagina(
        itens=[RespostaRecebida(**item) for item in itens],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
    )


# --------------------------------------------------------------------------
# Elegibilidade para premiação (seção 21)
# --------------------------------------------------------------------------
Dia = Annotated[date | None, Query(description="Dia do brinde (AAAA-MM-DD); padrão: hoje")]


@router.get("/premiacao/brinde-do-dia", response_model=BrindeDoDiaSaida)
def brinde_do_dia(campanha_id: int, db: SessaoDB, autor: UsuarioGestao, dia: Dia = None) -> BrindeDoDiaSaida:
    """Quem concorre aos brindes do dia: iniciou todas as estações daquele dia.

    A lista vale para o momento em que é gerada; gere na hora do sorteio. O
    sorteio em si é feito fora do sistema.
    """
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    resultado = relatorios.elegiveis_do_dia(db, campanha, dia or hoje_local())
    return BrindeDoDiaSaida(
        dia=resultado.dia,
        estacoes=resultado.estacoes,
        total=len(resultado.participantes),
        participantes=[ElegivelDoDiaSaida.model_validate(item) for item in resultado.participantes],
    )


@router.get("/premiacao/brinde-do-dia.xlsx", response_class=Response)
def exportar_brinde_do_dia(
    campanha_id: int, db: SessaoDB, autor: UsuarioGestao, dia: Dia = None
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    resultado = relatorios.elegiveis_do_dia(db, campanha, dia or hoje_local())
    arquivo = exportacao.brinde_do_dia(campanha, resultado)
    return _planilha(arquivo, f"brinde-do-dia-{resultado.dia:%Y%m%d}-{campanha.id}.xlsx")


@router.get("/premiacao/elegiveis", response_model=PainelElegibilidade)
def listar_elegiveis(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    somente_elegiveis: Annotated[bool, Query()] = False,
) -> PainelElegibilidade:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.elegiveis(db, campanha)
    resumo = relatorios.resumo_elegibilidade(linhas)

    visiveis = [linha for linha in linhas if linha.elegivel or not somente_elegiveis]
    return PainelElegibilidade(
        premiacao_habilitada=campanha.premiacao_habilitada,
        resumo=ResumoElegibilidade(**resumo),
        itens=[ElegivelSaida.model_validate(linha) for linha in visiveis],
    )


@router.get("/premiacao/elegiveis.xlsx", response_class=Response)
def exportar_elegiveis(
    campanha_id: int,
    db: SessaoDB,
    autor: UsuarioGestao,
    somente_elegiveis: Annotated[bool, Query()] = True,
) -> Response:
    campanha = servico_campanhas.obter_para_gestao(db, campanha_id, autor)
    linhas = relatorios.elegiveis(db, campanha)
    arquivo = exportacao.elegiveis(campanha, linhas, somente_elegiveis)
    return _planilha(arquivo, f"elegiveis-{_sufixo(campanha)}.xlsx")
