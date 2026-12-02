"""Tripulações da #SDQ26: ranking de equipes, só para a gestão.

As 19 tripulações são fixas e seguem a arte "Conheça as tripulações da
#SDQ26": cada uma reúne setores da base do RH. Só Injeção / Moinho /
Abastecimento e Montagem se dividem por turno; nos demais setores o turno não
importa.

Quem pertence a cada tripulação é **derivado** do setor (e, nesses dois casos,
do turno) — nada fica gravado por pessoa. Reimportar a base do RH já reflete
na hora, e não existe cadastro paralelo que possa divergir da base.

A gestão pode **ajustar** a arte sem mexer no código: renomear qualquer uma das
19 (tabela ``tripulacoes``, só as renomeadas) e mudar a tripulação de um setor
(``setores.tripulacao``: um código ou ``FORA``; vazio segue a arte). Os setores
divididos por turno não têm escolha: a tripulação deles depende do turno de
cada pessoa.

A classificação é pela **média de pontos por integrante**: a soma dos pontos
confirmados dividida por todos os integrantes, inclusive quem ainda não criou
a conta ou não jogou (conta como zero). Assim uma tripulação grande não vence
só por ser grande, e a adesão também pesa.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.models.base_rh import BaseColaborador
from app.models.campanha import Campanha
from app.models.enums import PerfilUsuario
from app.models.organizacao import NomeTripulacao, Setor, Turno
from app.models.usuario import Usuario
from app.services import auditoria
from app.services.relatorios import CENTAVO, SEM_SETOR, GrupoComparado, participacao

SEM_TRIPULACAO = "Sem tripulação"
# Escolha gravada no setor para tirá-lo de todas as tripulações.
FORA = "FORA"
# Valor aceito na entrada para voltar a seguir a arte.
PADRAO = "PADRAO"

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
NOME_DA_ARTE: dict[str, str] = dict(TRIPULACOES)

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


def padrao_do_setor(setor: str | None) -> str | None:
    """Tripulação do setor pela arte (None também para os divididos por turno)."""
    return _POR_SETOR.get(normalizar(setor))


def tripulacao_de(
    setor: str | None, turno: str | None, escolhas: Mapping[str, str] | None = None
) -> str | None:
    """Código da tripulação da pessoa, ou None se ela não se encaixa em nenhuma.

    ``escolhas`` são os ajustes da gestão por nome de setor (``escolhas_por_setor``);
    valem só para setores que não se dividem por turno.
    """
    chave = normalizar(setor)
    if chave in _POR_TURNO:
        numero = numero_do_turno(turno)
        return _POR_TURNO[chave].get(numero) if numero is not None else None
    if escolhas and setor in escolhas:
        escolha = escolhas[setor]
        return None if escolha == FORA else escolha
    return _POR_SETOR.get(chave)


def escolhas_por_setor(db: Session) -> dict[str, str]:
    """Setores que a gestão tirou da arte: nome do setor → código ou ``FORA``."""
    return {
        nome: escolha
        for nome, escolha in db.execute(
            select(Setor.nome, Setor.tripulacao).where(Setor.tripulacao.is_not(None))
        ).all()
    }


def nomes(db: Session) -> dict[str, str]:
    """Nome de cada tripulação: o da gestão, se ela renomeou; senão o da arte."""
    resultado = dict(NOME_DA_ARTE)
    for item in db.scalars(select(NomeTripulacao)).all():
        if item.codigo in resultado:
            resultado[item.codigo] = item.nome
    return resultado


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


def _pessoas_da_base(db: Session) -> dict[str, tuple[str | None, str | None]]:
    """Base do RH ativa, sem a gestão: matrícula → (setor, turno)."""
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
    return pessoas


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
    pessoas = _pessoas_da_base(db)
    inscritos = {linha.matricula: linha for linha in participacao(db, campanha)}
    for matricula, linha in inscritos.items():
        da_base = pessoas.get(matricula, (None, None))
        pessoas[matricula] = (linha.setor or da_base[0], linha.turno or da_base[1])

    escolhas = escolhas_por_setor(db)
    tripulacoes = {
        codigo: GrupoTripulacao(nome=nome, codigo=codigo) for codigo, nome in nomes(db).items()
    }
    sem_tripulacao = GrupoTripulacao(nome=SEM_TRIPULACAO)
    por_setor: dict[tuple[str | None, str], GrupoComparado] = {}

    for matricula, (setor, turno) in pessoas.items():
        codigo = tripulacao_de(setor, turno, escolhas)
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


# --------------------------------------------------------------------------
# Ajustes da gestão: nomes e setores
# --------------------------------------------------------------------------
@dataclass(slots=True)
class SetorConfigurado:
    """Um setor na tela de ajuste e a tripulação dele."""

    id: int
    nome: str
    integrantes: int
    por_turno: bool
    padrao: str | None  # pela arte
    escolha: str | None  # da gestão: código, FORA ou None (segue a arte)
    efetiva: str | None  # a que vale hoje (None: sem tripulação ou por turno)


@dataclass(slots=True)
class TripulacaoConfigurada:
    codigo: str
    nome: str
    nome_da_arte: str
    setores: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Configuracao:
    tripulacoes: list[TripulacaoConfigurada]
    setores: list[SetorConfigurado]


def configuracao(db: Session) -> Configuracao:
    """Nomes das 19 e a tripulação de cada setor, para a tela de ajuste.

    ``integrantes`` conta quem está no setor hoje: a base do RH ativa e, para
    quem tem conta de participante, o setor da conta.
    """
    pessoas = _pessoas_da_base(db)
    for matricula, setor in db.execute(
        select(Usuario.matricula, Setor.nome)
        .join(Setor, Setor.id == Usuario.setor_id)
        .where(Usuario.perfil == PerfilUsuario.COLABORADOR, Usuario.ativo.is_(True))
    ).all():
        turno = pessoas.get(matricula, (None, None))[1]
        pessoas[matricula] = (setor, turno)
    por_nome: dict[str, int] = {}
    for setor, _turno in pessoas.values():
        if setor:
            por_nome[setor] = por_nome.get(setor, 0) + 1

    atuais = nomes(db)
    tripulacoes = {
        codigo: TripulacaoConfigurada(codigo=codigo, nome=atuais[codigo], nome_da_arte=nome)
        for codigo, nome in TRIPULACOES
    }
    setores: list[SetorConfigurado] = []
    for setor in db.scalars(select(Setor).order_by(Setor.nome)).all():
        integrantes = por_nome.get(setor.nome, 0)
        if not setor.ativo and not integrantes:
            continue
        por_turno = dividido_por_turno(setor.nome)
        escolha = None if por_turno else setor.tripulacao
        efetiva = (
            None
            if por_turno
            else tripulacao_de(setor.nome, None, {setor.nome: escolha} if escolha else None)
        )
        if efetiva in tripulacoes:
            tripulacoes[efetiva].setores.append(setor.nome)
        setores.append(
            SetorConfigurado(
                id=setor.id,
                nome=setor.nome,
                integrantes=integrantes,
                por_turno=por_turno,
                padrao=padrao_do_setor(setor.nome),
                escolha=escolha,
                efetiva=efetiva,
            )
        )
    return Configuracao(tripulacoes=list(tripulacoes.values()), setores=setores)


def renomear(
    db: Session, *, codigo: str, nome: str, autor_id: int, ip: str | None = None
) -> str:
    """Dá outro nome a uma das 19. O nome da arte apaga o ajuste."""
    if codigo not in NOME_DA_ARTE:
        raise NaoEncontrado("Tripulação não encontrada.")
    nome = " ".join(nome.split())
    if len(nome) < 2:
        raise Conflito("Informe o nome da tripulação.")
    atuais = nomes(db)
    repetido = next(
        (
            outro
            for outro, atual in atuais.items()
            if outro != codigo and atual.lower() == nome.lower()
        ),
        None,
    )
    if repetido:
        raise Conflito(f"A {repetido} já se chama {nome}.")

    antes = atuais[codigo]
    registro = db.get(NomeTripulacao, codigo)
    if nome == NOME_DA_ARTE[codigo]:
        if registro is not None:
            db.delete(registro)
    elif registro is None:
        db.add(NomeTripulacao(codigo=codigo, nome=nome))
    else:
        registro.nome = nome
    auditoria.registrar(
        db,
        acao="TRIPULACAO_RENOMEADA",
        entidade="tripulacoes",
        usuario_id=autor_id,
        dados_anteriores={"codigo": codigo, "nome": antes},
        dados_novos={"codigo": codigo, "nome": nome},
        descricao=f"{codigo}: {antes} → {nome}.",
        ip=ip,
    )
    return nome


def definir_do_setor(
    db: Session, *, setor_id: int, destino: str, autor_id: int, ip: str | None = None
) -> Setor:
    """Põe o setor em outra tripulação (código), tira de todas (FORA) ou volta à arte (PADRAO).

    Escolher o mesmo que a arte já faz grava vazio: o setor continua seguindo
    a arte se ela mudar no código.
    """
    setor = db.get(Setor, setor_id)
    if setor is None:
        raise NaoEncontrado("Setor não encontrado.")
    if dividido_por_turno(setor.nome):
        raise Conflito(
            f"{setor.nome} se divide por turno: cada pessoa vai para a tripulação do "
            "próprio turno, escolhido no primeiro acesso ou vindo da base do RH."
        )
    if destino != PADRAO and destino != FORA and destino not in NOME_DA_ARTE:
        raise Conflito("Tripulação inválida.")

    padrao = padrao_do_setor(setor.nome)
    if destino == PADRAO or destino == padrao or (destino == FORA and padrao is None):
        nova = None
    else:
        nova = destino

    antes = setor.tripulacao
    setor.tripulacao = nova
    efetiva = tripulacao_de(setor.nome, None, {setor.nome: nova} if nova else None)
    auditoria.registrar(
        db,
        acao="TRIPULACAO_SETOR_DEFINIDO",
        entidade="setores",
        entidade_id=setor.id,
        usuario_id=autor_id,
        dados_anteriores={"tripulacao": antes},
        dados_novos={"tripulacao": nova},
        descricao=f"Setor {setor.nome}: {efetiva or SEM_TRIPULACAO}.",
        ip=ip,
    )
    return setor
