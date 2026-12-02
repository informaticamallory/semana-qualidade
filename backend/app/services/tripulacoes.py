"""Tripulações da #SDQ26: ranking de equipes, só para a gestão.

As 19 tripulações são fixas e seguem a arte "Conheça as tripulações da
#SDQ26": cada uma reúne setores da base do RH. Só Injeção / Moinho /
Abastecimento e Montagem se dividem por turno; nos demais setores o turno não
importa.

Quem pertence a cada tripulação é **derivado** do setor (e, nesses dois casos,
do turno) — nada fica gravado. Reimportar a base do RH já reflete na hora, e
não existe cadastro paralelo que possa divergir da base.

A classificação é pela **média de pontos por integrante**: a soma dos pontos
confirmados dividida por todos os integrantes, inclusive quem ainda não criou
a conta ou não jogou (conta como zero). Assim uma tripulação grande não vence
só por ser grande, e a adesão também pesa.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base_rh import BaseColaborador
from app.models.campanha import Campanha
from app.models.enums import PerfilUsuario
from app.models.organizacao import Setor, Turno
from app.models.usuario import Usuario
from app.services.relatorios import CENTAVO, SEM_SETOR, GrupoComparado, participacao

SEM_TRIPULACAO = "Sem tripulação"

# Código e nome exatamente como na arte.
TRIPULACOES: tuple[tuple[str, str], ...] = (
    ("TRIP01", "Injeção / Moinho / Abastecimento – 1º turno"),
    ("TRIP02", "Injeção / Moinho / Abastecimento – 2º turno"),
    ("TRIP03", "Injeção / Moinho / Abastecimento – 3º turno"),
    ("TRIP04", "Montagem – 1º turno"),
    ("TRIP05", "Montagem – 2º turno"),
    ("TRIP06", "Ferramentaria"),
    ("TRIP07", "Gestão de Fábrica"),
    ("TRIP08", "Manutenção"),
    ("TRIP09", "Logística Operacional"),
    ("TRIP10", "Logística Administrativa"),
    ("TRIP11", "Compras / E-commerce / Gestão Estratégica / PCP"),
    ("TRIP12", "Contas a Pagar / Contas a Receber / Importação / Jurídico / Planejamento"),
    ("TRIP13", "Adm. de Vendas / Atendimento ao Consumidor / Comercial / Exportação"),
    ("TRIP14", "Engenharia / Informática"),
    ("TRIP15", "Marketing / Trade Marketing"),
    ("TRIP16", "Retrabalho / Segurança do Trabalho / Serviços Gerais"),
    ("TRIP17", "Gestão de Pessoas / Produto"),
    ("TRIP18", "Almoxarifado / Assistência Técnica"),
    ("TRIP19", "Contabilidade / Controladoria / Auditoria / Fiscal"),
)

_INJECAO = {1: "TRIP01", 2: "TRIP02", 3: "TRIP03"}
# A arte não tem Montagem do 3º turno: quem está nele fica sem tripulação.
_MONTAGEM = {1: "TRIP04", 2: "TRIP05"}

# Setores divididos por turno (nome normalizado → turno → tripulação).
# Temporários da Montagem vão com a Montagem, conforme pedido da Qualidade.
_POR_TURNO: dict[str, dict[int, str]] = {
    "INJECAO": _INJECAO,
    "MOINHO": _INJECAO,
    "ABASTECIMENTO": _INJECAO,
    "MATERIA PRIMA ABASTECIMENTO": _INJECAO,
    "MONTAGEM": _MONTAGEM,
    "TEMPORARIOS MONTAGEM": _MONTAGEM,
}

# Demais setores (nome normalizado → tripulação). Inclui as grafias da base do
# RH ("ADM. DE VENDAS", "CONTROLADORIA/AUDITORIA"…) e as da arte.
_POR_SETOR: dict[str, str] = {
    "FERRAMENTARIA": "TRIP06",
    "GESTAO DE FABRICA": "TRIP07",
    "MANUTENCAO": "TRIP08",
    "LOGISTICA OPERACIONAL": "TRIP09",
    "LOGISTICA ADMINISTRATIVA": "TRIP10",
    "COMPRAS": "TRIP11",
    "ECOMMERCE": "TRIP11",
    "E COMMERCE": "TRIP11",
    "GESTAO ESTRATEGICA": "TRIP11",
    "PCP": "TRIP11",
    "CONTAS A PAGAR": "TRIP12",
    "CONTAS A RECEBER": "TRIP12",
    "IMPORTACAO": "TRIP12",
    "JURIDICO": "TRIP12",
    "PLANEJAMENTO": "TRIP12",
    "ADM DE VENDAS": "TRIP13",
    "ADMINISTRACAO DE VENDAS": "TRIP13",
    "ATENDIMENTO AO CONSUMIDOR": "TRIP13",
    "COMERCIAL": "TRIP13",
    "EXPORTACAO": "TRIP13",
    "ENGENHARIA": "TRIP14",
    "INFORMATICA": "TRIP14",
    "MARKETING": "TRIP15",
    "TRADE MARKETING": "TRIP15",
    "TRADE MARKETING REGIAO NORTE E NORDESTE": "TRIP15",
    "RETRABALHO": "TRIP16",
    "SEGURANCA DO TRABALHO": "TRIP16",
    "SERVICOS GERAIS": "TRIP16",
    "GESTAO DE PESSOAS": "TRIP17",
    "PRODUTO": "TRIP17",
    "ALMOXARIFADO": "TRIP18",
    "ASSISTENCIA TECNICA": "TRIP18",
    "CONTABILIDADE": "TRIP19",
    "CONTROLADORIA": "TRIP19",
    "AUDITORIA": "TRIP19",
    "CONTROLADORIA AUDITORIA": "TRIP19",
    "FISCAL": "TRIP19",
}


def normalizar(texto: str | None) -> str:
    """Sem acento, em maiúsculas e só com letras e números separados por espaço.

    "ADM. DE VENDAS" e "Adm de Vendas" viram a mesma chave, e uma diferença de
    pontuação na planilha do RH não tira ninguém da tripulação.
    """
    sem_acento = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", " ", sem_acento.upper()).strip()


def numero_do_turno(turno: str | None) -> int | None:
    """1, 2 ou 3 para "1º Turno", "2o turno"…; None para Comercial, Administrativo."""
    encontrado = re.match(r"\s*([123])\D", f"{turno or ''} ")
    return int(encontrado.group(1)) if encontrado else None


def dividido_por_turno(setor: str | None) -> bool:
    return normalizar(setor) in _POR_TURNO


def tripulacao_de(setor: str | None, turno: str | None) -> str | None:
    """Código da tripulação da pessoa, ou None se ela não se encaixa em nenhuma."""
    chave = normalizar(setor)
    if chave in _POR_TURNO:
        numero = numero_do_turno(turno)
        return _POR_TURNO[chave].get(numero) if numero is not None else None
    return _POR_SETOR.get(chave)


@dataclass(slots=True)
class GrupoTripulacao(GrupoComparado):
    """Uma tripulação no ranking; ``setores`` são os setores que a compõem."""

    codigo: str | None = None


def _chave_classificacao(grupo: GrupoComparado) -> tuple[Fraction, Fraction]:
    """Média por integrante e, no empate, a participação. Frações exatas."""
    total = grupo.colaboradores or 1
    return Fraction(grupo.pontos) / total, Fraction(grupo.iniciaram, total)


def _classificar(grupos: list, desempate) -> list:
    """Ordena pela média (maior primeiro); empate total divide a posição."""
    grupos.sort(key=lambda g: (tuple(-v for v in _chave_classificacao(g)), desempate(g)))
    for indice, grupo in enumerate(grupos):
        anterior = grupos[indice - 1] if indice else None
        grupo.posicao = (
            anterior.posicao
            if anterior and _chave_classificacao(anterior) == _chave_classificacao(grupo)
            else indice + 1
        )
    return grupos


def _rotulo_do_setor(setor: str | None, turno: str | None) -> str:
    nome = setor or SEM_SETOR
    if dividido_por_turno(setor):
        return f"{nome} · {turno or 'sem turno'}"
    return nome


def comparar(db: Session, campanha: Campanha) -> list[GrupoTripulacao]:
    """As 19 tripulações classificadas, e quem não se encaixa no fim.

    Integrantes: a base do RH (ativos) somada a quem está inscrito na
    campanha. Para quem tem conta valem o setor e o turno da conta (o turno
    pode ter sido escolhido no primeiro acesso); para os demais, os da base.
    Gestão e Superadmin ficam fora: não jogam a campanha, e contá-los como
    zero puxaria a média da tripulação deles para baixo.

    Tripulação sem nenhum integrante fica sem posição (não há o que comparar),
    assim como o grupo "Sem tripulação" — que existe para a gestão ver quem
    ficou de fora e por quê (setor fora da arte ou turno que não se encaixa).
    """
    gestao = set(
        db.scalars(select(Usuario.matricula).where(Usuario.perfil != PerfilUsuario.COLABORADOR))
    )

    pessoas: dict[str, tuple[str | None, str | None]] = {}
    for matricula, setor, turno in db.execute(
        select(BaseColaborador.matricula, Setor.nome, Turno.nome)
        .outerjoin(Setor, Setor.id == BaseColaborador.setor_id)
        .outerjoin(Turno, Turno.id == BaseColaborador.turno_id)
        .where(BaseColaborador.ativo.is_(True))
    ).all():
        if matricula not in gestao:
            pessoas[matricula] = (setor, turno)

    inscritos = {linha.matricula: linha for linha in participacao(db, campanha)}
    for matricula, linha in inscritos.items():
        da_base = pessoas.get(matricula, (None, None))
        pessoas[matricula] = (linha.setor or da_base[0], linha.turno or da_base[1])

    tripulacoes = {
        codigo: GrupoTripulacao(nome=nome, codigo=codigo) for codigo, nome in TRIPULACOES
    }
    sem_tripulacao = GrupoTripulacao(nome=SEM_TRIPULACAO)
    por_setor: dict[tuple[str | None, str], GrupoComparado] = {}

    for matricula, (setor, turno) in pessoas.items():
        codigo = tripulacao_de(setor, turno)
        destino = tripulacoes[codigo] if codigo else sem_tripulacao
        rotulo = _rotulo_do_setor(setor, turno)
        grupo = por_setor.get((codigo, rotulo))
        if grupo is None:
            grupo = por_setor[(codigo, rotulo)] = GrupoComparado(nome=rotulo)
            destino.setores.append(grupo)

        grupo.colaboradores += 1
        linha = inscritos.get(matricula)
        if linha is not None:
            grupo.cadastrados += 1
            if linha.situacao != "NAO_INICIADA":
                grupo.iniciaram += 1
            if linha.situacao == "CONCLUIDA":
                grupo.concluiram += 1
            grupo.pontos += Decimal(str(linha.pontos or 0))

    for tripulacao in (*tripulacoes.values(), sem_tripulacao):
        for setor in tripulacao.setores:
            setor.pontos = setor.pontos.quantize(CENTAVO)
            tripulacao.somar(setor)
        tripulacao.pontos = tripulacao.pontos.quantize(CENTAVO)
        _classificar(tripulacao.setores, lambda g: g.nome)

    com_gente = [t for t in tripulacoes.values() if t.colaboradores]
    vazias = [t for t in tripulacoes.values() if not t.colaboradores]
    resultado = _classificar(com_gente, lambda t: t.codigo)
    resultado.extend(vazias)  # já na ordem dos códigos, sem posição
    if sem_tripulacao.colaboradores:
        # Fora da comparação: nem o grupo nem os setores dele têm posição.
        for setor in sem_tripulacao.setores:
            setor.posicao = None
        resultado.append(sem_tripulacao)
    return resultado
