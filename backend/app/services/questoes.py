"""Banco de questões: validação por tipo, versionamento e publicação.

Dois princípios governam este módulo:

1. **O gabarito nunca sai antes da resposta** (seção 11). Quem decide o que o
   participante vê são os schemas de saída, não o frontend.
2. **Editar conteúdo já respondido não reescreve o passado** (seção 19.1).
   Alterações estruturais em uma questão com respostas criam uma nova versão;
   a versão anterior é arquivada e continua valendo para quem já respondeu.
"""

from __future__ import annotations

import hashlib
import hmac
import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.erros import Conflito, NaoEncontrado
from app.core.tempo import agora_utc
from app.models.campanha import Campanha, Estacao
from app.models.enums import StatusConteudo, TipoQuestao
from app.models.questao import Alternativa, Questao, RegiaoInterativa
from app.models.resposta import Resposta
from app.schemas.questao import (
    GRADE_COLUNAS,
    GRADE_LINHAS,
    AlternativaParticipante,
    ParAssociacao,
    QuestaoParticipante,
)

# Campos cuja alteração muda o que foi perguntado ou como se corrige.
# Mexer neles com respostas registradas exige uma nova versão.
CAMPOS_ESTRUTURAIS = frozenset(
    {"tipo", "enunciado", "pontuacao_maxima", "obrigatoria", "config", "estacao_id"}
)

# Tipos que exigem pelo menos uma alternativa marcada como correta.
TIPOS_COM_CORRETA = frozenset(
    {
        TipoQuestao.MULTIPLA_ESCOLHA,
        TipoQuestao.CHECKBOX,
        TipoQuestao.VERDADEIRO_FALSO,
        TipoQuestao.DECISAO_SITUACIONAL,
    }
)

MIN_ALTERNATIVAS = 2
MAX_ALTERNATIVAS = 12


@dataclass(frozen=True, slots=True)
class Problema:
    campo: str
    mensagem: str


def config_padrao(tipo: TipoQuestao) -> dict[str, Any]:
    """Configuração inicial sugerida para cada tipo."""
    match tipo:
        case TipoQuestao.CHECKBOX:
            return {"pontuacao_parcial": True, "penaliza_incorreta": False}
        case TipoQuestao.DESCRITIVA:
            return {"min_caracteres": 50, "max_caracteres": 1500}
        case TipoQuestao.ENCONTRE_ERROS:
            return {"max_cliques": 10}
        case TipoQuestao.DECISAO_SITUACIONAL:
            return {"justificativa": "OPCIONAL"}
        case _:
            return {}


# --------------------------------------------------------------------------
# Validação
# --------------------------------------------------------------------------
def _validar_alternativas(questao: Questao) -> list[Problema]:
    problemas: list[Problema] = []
    alternativas = questao.alternativas

    if len(alternativas) < MIN_ALTERNATIVAS:
        problemas.append(
            Problema("alternativas", f"Cadastre ao menos {MIN_ALTERNATIVAS} alternativas.")
        )
        return problemas

    if len(alternativas) > MAX_ALTERNATIVAS:
        problemas.append(
            Problema("alternativas", f"O máximo é {MAX_ALTERNATIVAS} alternativas.")
        )

    if any(not (item.texto or "").strip() for item in alternativas):
        problemas.append(Problema("alternativas", "Há alternativa sem texto."))

    return problemas


def _validar_pesos_checkbox(questao: Questao) -> list[Problema]:
    """Pontuação parcial: ou todos os pesos são definidos, ou nenhum.

    Sem peso, a correção divide a pontuação igualmente entre as corretas.
    """
    corretas = [item for item in questao.alternativas if item.correta]
    com_peso = [item for item in corretas if item.peso is not None]

    if not com_peso:
        return []
    if len(com_peso) != len(corretas):
        return [
            Problema(
                "alternativas",
                "Defina o peso de todas as alternativas corretas ou de nenhuma.",
            )
        ]

    soma = sum((item.peso or Decimal(0)) for item in com_peso)
    if soma != questao.pontuacao_maxima:
        return [
            Problema(
                "alternativas",
                f"A soma dos pesos ({soma}) precisa ser igual à pontuação máxima "
                f"({questao.pontuacao_maxima}).",
            )
        ]
    return []


def _validar_regioes(questao: Questao) -> list[Problema]:
    problemas: list[Problema] = []
    regioes = questao.regioes

    if not questao.imagem_path:
        problemas.append(Problema("imagem", "Envie a imagem do desafio."))

    if len(regioes) < 1:
        problemas.append(Problema("regioes", "Marque ao menos um ponto de atenção na imagem."))
        return problemas

    for regiao in regioes:
        if not (regiao.rotulo or "").strip():
            problemas.append(Problema("regioes", "Há ponto sem descrição."))
            break

    fora = [
        regiao
        for regiao in regioes
        if not (Decimal(0) <= regiao.x <= Decimal(1) and Decimal(0) <= regiao.y <= Decimal(1))
    ]
    if fora:
        problemas.append(Problema("regioes", "Há ponto fora da área da imagem."))

    max_cliques = int(questao.config.get("max_cliques") or 0)
    if max_cliques and max_cliques < len(regioes):
        problemas.append(
            Problema(
                "config",
                f"O limite de cliques ({max_cliques}) é menor que a quantidade de "
                f"pontos cadastrados ({len(regioes)}).",
            )
        )

    com_pontos = [regiao for regiao in regioes if regiao.pontos and regiao.pontos > 0]
    if com_pontos:
        if len(com_pontos) != len(regioes):
            problemas.append(
                Problema("regioes", "Defina a pontuação de todos os pontos ou de nenhum.")
            )
        else:
            soma = sum(regiao.pontos for regiao in com_pontos)
            if soma != questao.pontuacao_maxima:
                problemas.append(
                    Problema(
                        "regioes",
                        f"A soma dos pontos ({soma}) precisa ser igual à pontuação máxima "
                        f"({questao.pontuacao_maxima}).",
                    )
                )

    return problemas


def validar(questao: Questao) -> list[Problema]:
    """Problemas que impedem a publicação da questão. Lista vazia = pronta."""
    problemas: list[Problema] = []

    if not (questao.enunciado or "").strip():
        problemas.append(Problema("enunciado", "O enunciado não pode ficar vazio."))

    if questao.estacao_id is None:
        problemas.append(Problema("estacao_id", "Vincule a pergunta a uma estação."))

    if questao.pontuacao_maxima <= 0 and questao.obrigatoria:
        problemas.append(
            Problema("pontuacao_maxima", "Uma pergunta obrigatória precisa valer pontos.")
        )

    tipo = questao.tipo

    if tipo in TIPOS_COM_CORRETA:
        problemas.extend(_validar_alternativas(questao))
        corretas = [item for item in questao.alternativas if item.correta]

        if not corretas:
            problemas.append(Problema("alternativas", "Marque a alternativa correta."))
        elif tipo is not TipoQuestao.CHECKBOX and len(corretas) > 1:
            problemas.append(
                Problema("alternativas", "Este tipo aceita apenas uma alternativa correta.")
            )

        if tipo is TipoQuestao.CHECKBOX:
            problemas.extend(_validar_pesos_checkbox(questao))

        if tipo is TipoQuestao.VERDADEIRO_FALSO and len(questao.alternativas) != 2:
            problemas.append(
                Problema("alternativas", "Verdadeiro ou falso tem exatamente duas opções.")
            )

    elif tipo is TipoQuestao.ORDENAR_ETAPAS:
        problemas.extend(_validar_alternativas(questao))
        posicoes = [item.posicao_correta for item in questao.alternativas]
        if any(posicao is None for posicao in posicoes):
            problemas.append(Problema("alternativas", "Defina a posição correta de cada etapa."))
        elif sorted(posicoes) != list(range(1, len(posicoes) + 1)):
            problemas.append(
                Problema(
                    "alternativas",
                    "As posições precisam ser uma sequência de 1 até a quantidade de etapas, "
                    "sem repetir.",
                )
            )

    elif tipo is TipoQuestao.ASSOCIACAO:
        problemas.extend(_validar_alternativas(questao))
        if any(not (item.texto_par or "").strip() for item in questao.alternativas):
            problemas.append(
                Problema("alternativas", "Cada item da primeira coluna precisa de um par.")
            )

    elif tipo is TipoQuestao.DESCRITIVA:
        minimo = int(questao.config.get("min_caracteres") or 0)
        maximo = int(questao.config.get("max_caracteres") or 0)
        if maximo and minimo > maximo:
            problemas.append(
                Problema("config", "O mínimo de caracteres é maior que o máximo.")
            )

    elif tipo is TipoQuestao.ENCONTRE_ERROS:
        problemas.extend(_validar_regioes(questao))

    elif tipo.e_jogo and not questao.conteudo_jogo:
        problemas.append(
            Problema(
                "conteudo_jogo",
                "O conteúdo desta estação-jogo não foi carregado (comando "
                "carregar-estacoes-sdq26).",
            )
        )

    return problemas


# --------------------------------------------------------------------------
# Consulta
# --------------------------------------------------------------------------
def obter(db: Session, campanha: Campanha, questao_id: int) -> Questao:
    questao = db.get(Questao, questao_id)
    if questao is None or questao.campanha_id != campanha.id:
        raise NaoEncontrado("Pergunta não encontrada nesta campanha.")
    return questao


def tem_respostas(db: Session, questao_id: int) -> bool:
    return bool(
        db.scalar(select(func.count(Resposta.id)).where(Resposta.questao_id == questao_id))
    )


def proxima_ordem(db: Session, estacao_id: int | None) -> int:
    if estacao_id is None:
        return 1
    maior = db.scalar(select(func.max(Questao.ordem)).where(Questao.estacao_id == estacao_id))
    return (maior or 0) + 1


def validar_estacao(db: Session, campanha: Campanha, estacao_id: int | None) -> None:
    if estacao_id is None:
        return
    estacao = db.get(Estacao, estacao_id)
    if estacao is None or estacao.campanha_id != campanha.id:
        raise NaoEncontrado("Estação não encontrada nesta campanha.")


# --------------------------------------------------------------------------
# Versionamento
# --------------------------------------------------------------------------
def alteracao_e_estrutural(
    questao: Questao,
    alteracoes: dict[str, Any],
    *,
    mexeu_em_alternativas: bool = False,
    mexeu_em_regioes: bool = False,
) -> bool:
    """Diz se a edição muda o que foi perguntado ou como se corrige."""
    if mexeu_em_alternativas or mexeu_em_regioes:
        return True
    return any(
        campo in CAMPOS_ESTRUTURAIS and getattr(questao, campo) != valor
        for campo, valor in alteracoes.items()
    )


def clonar_para_nova_versao(
    db: Session, questao: Questao, *, arquivar_anterior: bool = True
) -> Questao:
    """Cria a próxima versão da questão, copiando alternativas e regiões.

    A versão anterior é arquivada: ela continua sendo a referência das
    respostas já enviadas. Com ``arquivar_anterior=False`` ela segue no ar até
    a nova ser publicada (ver ``nova_versao_para_trocar_imagem``).
    """
    origem_id = questao.questao_origem_id or questao.id
    maior = db.scalar(
        select(func.max(Questao.versao)).where(
            (Questao.questao_origem_id == origem_id) | (Questao.id == origem_id)
        )
    )

    nova = Questao(
        campanha_id=questao.campanha_id,
        estacao_id=questao.estacao_id,
        tipo=questao.tipo,
        titulo=questao.titulo,
        enunciado=questao.enunciado,
        instrucoes=questao.instrucoes,
        ordem=questao.ordem,
        obrigatoria=questao.obrigatoria,
        pontuacao_maxima=questao.pontuacao_maxima,
        config=dict(questao.config or {}),
        feedback_correto=questao.feedback_correto,
        feedback_incorreto=questao.feedback_incorreto,
        explicacao=questao.explicacao,
        imagem_path=questao.imagem_path,
        video_url=questao.video_url,
        status=questao.status,
        versao=(maior or questao.versao) + 1,
        questao_origem_id=origem_id,
        revisar_sgq=questao.revisar_sgq,
        nota_revisao=questao.nota_revisao,
        criado_por_id=questao.criado_por_id,
        publicado_em=questao.publicado_em,
    )
    db.add(nova)
    db.flush()

    for item in questao.alternativas:
        db.add(
            Alternativa(
                questao_id=nova.id,
                ordem=item.ordem,
                texto=item.texto,
                texto_par=item.texto_par,
                imagem_path=item.imagem_path,
                correta=item.correta,
                posicao_correta=item.posicao_correta,
                peso=item.peso,
                feedback=item.feedback,
            )
        )

    for regiao in questao.regioes:
        db.add(
            RegiaoInterativa(
                questao_id=nova.id,
                ordem=regiao.ordem,
                forma=regiao.forma,
                x=regiao.x,
                y=regiao.y,
                raio=regiao.raio,
                largura=regiao.largura,
                altura=regiao.altura,
                rotulo=regiao.rotulo,
                descricao=regiao.descricao,
                explicacao=regiao.explicacao,
                pontos=regiao.pontos,
            )
        )

    if arquivar_anterior:
        questao.status = StatusConteudo.ARQUIVADA
        questao.arquivado_em = agora_utc()
    db.flush()
    return nova


def nova_versao_para_trocar_imagem(db: Session, questao: Questao) -> Questao:
    """Versão nova para receber outra imagem, quando a atual já foi respondida.

    Os cliques enviados são coordenadas sobre a imagem antiga, então ela não
    pode ser trocada no lugar. Diferente das demais alterações estruturais, a
    versão nova nasce **incompleta**: as marcações antigas pertencem a outra
    foto e são descartadas. Por isso ela começa em rascunho, e a versão
    respondida segue no ar até a nova ser publicada — sem isso, quem
    percorresse a estação nesse intervalo ficaria sem a pergunta (seção 15).
    """
    nova = clonar_para_nova_versao(db, questao, arquivar_anterior=False)
    for regiao in list(nova.regioes):
        db.delete(regiao)
    nova.status = StatusConteudo.RASCUNHO
    nova.publicado_em = None
    db.flush()
    db.refresh(nova)
    return nova


def imagem_em_uso(db: Session, caminho: str, *, exceto_questao_id: int) -> bool:
    """Se outra pergunta, ou alternativa, ainda aponta para este arquivo.

    Versões e cópias compartilham a imagem da original. Apagar o arquivo de
    uma deixaria as outras — às vezes já publicadas e respondidas — com a
    imagem quebrada.
    """
    outra_questao = db.scalar(
        select(func.count(Questao.id)).where(
            Questao.imagem_path == caminho, Questao.id != exceto_questao_id
        )
    )
    alternativa = db.scalar(
        select(func.count(Alternativa.id)).where(Alternativa.imagem_path == caminho)
    )
    return bool(outra_questao or alternativa)


# --------------------------------------------------------------------------
# Publicação
# --------------------------------------------------------------------------
def publicar(db: Session, questao: Questao) -> None:
    """Publica a pergunta e arquiva as outras versões dela que ainda estão no ar.

    Normalmente a versão anterior já foi arquivada ao criar a nova. A exceção é
    a troca de imagem, em que a anterior fica no ar até esta publicação.
    """
    problemas = validar(questao)
    if problemas:
        raise Conflito(
            "A pergunta ainda não pode ser publicada: "
            + " ".join(item.mensagem for item in problemas)
        )
    if questao.revisar_sgq:
        raise Conflito(
            "Esta pergunta está marcada para revisão do SGQ. "
            "Confirme o gabarito antes de publicar."
        )

    questao.status = StatusConteudo.PUBLICADA
    questao.publicado_em = agora_utc()
    questao.arquivado_em = None

    origem_id = questao.questao_origem_id or questao.id
    agora = agora_utc()
    for outra in db.scalars(
        select(Questao).where(
            (Questao.questao_origem_id == origem_id) | (Questao.id == origem_id),
            Questao.id != questao.id,
            Questao.status != StatusConteudo.ARQUIVADA,
        )
    ):
        outra.status = StatusConteudo.ARQUIVADA
        outra.arquivado_em = agora


def arquivar(db: Session, questao: Questao) -> None:
    questao.status = StatusConteudo.ARQUIVADA
    questao.arquivado_em = agora_utc()


# --------------------------------------------------------------------------
# Visão do participante
# --------------------------------------------------------------------------
def _embaralhar(questao_id: int | str, usuario_id: int, quantidade: int) -> list[int]:
    """Permutação estável por (pergunta, participante), não adivinhável.

    Estável para que recarregar a página não reembaralhe as opções no meio da
    resposta, e recomputável na correção. A semente passa pela chave da
    aplicação: na associação, saber a permutação equivaleria a saber o
    gabarito.
    """
    semente = hmac.new(
        settings.secret_key.encode(),
        f"{questao_id}:{usuario_id}".encode(),
        hashlib.sha256,
    ).digest()

    indices = list(range(quantidade))
    random.Random(semente).shuffle(indices)
    return indices


ESTILOS_DE_APRESENTACAO = {"fato_ou_achismo"}
CAMPOS_COMPARACAO = (
    "acao",
    "indicador",
    "antes",
    "antes_detalhe",
    "depois",
    "depois_detalhe",
    "meta",
)


def _comparacao(config: dict[str, Any]) -> dict[str, str] | None:
    bruto = config.get("comparacao")
    if not isinstance(bruto, dict):
        return None
    return {campo: str(bruto[campo]) for campo in CAMPOS_COMPARACAO if campo in bruto}


def ordenar_para_participante(questoes: list[Questao], usuario_id: int) -> list[Questao]:
    """Embaralha, por pessoa, as perguntas vizinhas do mesmo grupo.

    Perguntas com o mesmo ``config.grupo_embaralhar`` (as frases da fase 1 do
    Fato ou Achismo, por exemplo) trocam de lugar entre si, sempre na mesma
    ordem para a mesma pessoa. As demais ficam onde o gestor pôs. Assim um
    colega não passa a resposta como "a terceira é fato".
    """
    resultado: list[Questao] = []
    inicio = 0
    while inicio < len(questoes):
        grupo = (questoes[inicio].config or {}).get("grupo_embaralhar")
        fim = inicio + 1
        if grupo:
            while fim < len(questoes) and (questoes[fim].config or {}).get(
                "grupo_embaralhar"
            ) == grupo:
                fim += 1
            bloco = questoes[inicio:fim]
            chave = f"grupo:{grupo}:{bloco[0].estacao_id}"
            resultado.extend(bloco[i] for i in _embaralhar(chave, usuario_id, len(bloco)))
        else:
            resultado.append(questoes[inicio])
        inicio = fim
    return resultado


def para_participante(questao: Questao, usuario_id: int) -> QuestaoParticipante:
    """Monta a questão sem nenhum traço do gabarito (seção 11)."""
    config = questao.config or {}
    saida = QuestaoParticipante(
        id=questao.id,
        versao=questao.versao,
        tipo=questao.tipo,
        titulo=questao.titulo,
        enunciado=questao.enunciado,
        instrucoes=questao.instrucoes,
        obrigatoria=questao.obrigatoria,
        pontuacao_maxima=questao.pontuacao_maxima,
        imagem_url=questao.imagem_url,
        video_url=questao.video_url,
        estilo=(
            config.get("estilo") if config.get("estilo") in ESTILOS_DE_APRESENTACAO else None
        ),
        comparacao=_comparacao(config),
    )

    alternativas = sorted(questao.alternativas, key=lambda item: item.ordem)

    match questao.tipo:
        case (
            TipoQuestao.MULTIPLA_ESCOLHA
            | TipoQuestao.VERDADEIRO_FALSO
            | TipoQuestao.DECISAO_SITUACIONAL
        ):
            # A ordem do gestor é preservada: ela costuma ter sentido
            # ("Revisão 01, 02, 03"). Com ``embaralhar_alternativas``, cada
            # pessoa vê uma ordem própria, como no jogo original da SDQ26.
            if config.get("embaralhar_alternativas"):
                ordem = _embaralhar(questao.id, usuario_id, len(alternativas))
                alternativas = [alternativas[posicao] for posicao in ordem]
            saida.alternativas = [
                AlternativaParticipante(id=item.id, ordem=indice + 1, texto=item.texto)
                for indice, item in enumerate(alternativas)
            ]
            if questao.tipo is TipoQuestao.DECISAO_SITUACIONAL:
                saida.justificativa = str(config.get("justificativa") or "NENHUMA")

        case TipoQuestao.CHECKBOX:
            saida.permite_multipla_selecao = True
            saida.alternativas = [
                AlternativaParticipante(id=item.id, ordem=item.ordem, texto=item.texto)
                for item in alternativas
            ]

        case TipoQuestao.ORDENAR_ETAPAS:
            # Sem embaralhar, a ordem cadastrada seria a própria resposta.
            ordem = _embaralhar(questao.id, usuario_id, len(alternativas))
            saida.alternativas = [
                AlternativaParticipante(
                    id=alternativas[posicao].id,
                    ordem=indice + 1,
                    texto=alternativas[posicao].texto,
                )
                for indice, posicao in enumerate(ordem)
            ]

        case TipoQuestao.ASSOCIACAO:
            saida.alternativas = [
                AlternativaParticipante(id=item.id, ordem=item.ordem, texto=item.texto)
                for item in alternativas
            ]
            # A coluna B vai embaralhada e identificada por posição, não pelo
            # id da alternativa: o id entregaria o par correto.
            ordem = _embaralhar(questao.id, usuario_id, len(alternativas))
            saida.pares = [
                ParAssociacao(
                    id=rotulo_par(indice), texto=alternativas[posicao].texto_par or ""
                )
                for indice, posicao in enumerate(ordem)
            ]

        case TipoQuestao.DESCRITIVA:
            saida.min_caracteres = int(config.get("min_caracteres") or 0) or None
            saida.max_caracteres = int(config.get("max_caracteres") or 0) or None

        case TipoQuestao.ENCONTRE_ERROS:
            # Quantos procurar, sim. Onde estão, não.
            saida.quantidade_erros = len(questao.regioes)
            saida.max_cliques = int(config.get("max_cliques") or 0) or len(questao.regioes)
            saida.grade_linhas = GRADE_LINHAS
            saida.grade_colunas = GRADE_COLUNAS

    return saida


def rotulo_par(indice: int) -> str:
    """Identificador da posição na coluna B da associação."""
    return f"p{indice}"


def gabarito_associacao(questao: Questao, usuario_id: int) -> dict[str, int]:
    """Mapa posição da coluna B -> id da alternativa, para a correção.

    Recalcula a mesma permutação usada na entrega, sem guardar estado.
    """
    alternativas = sorted(questao.alternativas, key=lambda item: item.ordem)
    ordem = _embaralhar(questao.id, usuario_id, len(alternativas))
    return {rotulo_par(indice): alternativas[posicao].id for indice, posicao in enumerate(ordem)}


def duplicar(db: Session, questao: Questao) -> Questao:
    """Cópia independente, em rascunho, sem vínculo de versão com a original."""
    copia = Questao(
        campanha_id=questao.campanha_id,
        estacao_id=questao.estacao_id,
        tipo=questao.tipo,
        titulo=f"{questao.titulo} (cópia)",
        enunciado=questao.enunciado,
        instrucoes=questao.instrucoes,
        ordem=proxima_ordem(db, questao.estacao_id),
        obrigatoria=questao.obrigatoria,
        pontuacao_maxima=questao.pontuacao_maxima,
        config=dict(questao.config or {}),
        feedback_correto=questao.feedback_correto,
        feedback_incorreto=questao.feedback_incorreto,
        explicacao=questao.explicacao,
        imagem_path=questao.imagem_path,
        video_url=questao.video_url,
        status=StatusConteudo.RASCUNHO,
        versao=1,
        revisar_sgq=questao.revisar_sgq,
        nota_revisao=questao.nota_revisao,
        criado_por_id=questao.criado_por_id,
    )
    db.add(copia)
    db.flush()

    for item in questao.alternativas:
        db.add(
            Alternativa(
                questao_id=copia.id,
                ordem=item.ordem,
                texto=item.texto,
                texto_par=item.texto_par,
                correta=item.correta,
                posicao_correta=item.posicao_correta,
                peso=item.peso,
                feedback=item.feedback,
            )
        )

    for regiao in questao.regioes:
        db.add(
            RegiaoInterativa(
                questao_id=copia.id,
                ordem=regiao.ordem,
                forma=regiao.forma,
                x=regiao.x,
                y=regiao.y,
                raio=regiao.raio,
                largura=regiao.largura,
                altura=regiao.altura,
                rotulo=regiao.rotulo,
                descricao=regiao.descricao,
                explicacao=regiao.explicacao,
                pontos=regiao.pontos,
            )
        )

    db.flush()
    return copia
