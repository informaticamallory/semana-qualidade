"""Pontuação das tripulações: a planilha da #SDQ26 dentro da plataforma.

Pedido do cliente (07/12/2026), com a planilha "Pontuação das Tripulações ·
#SDQ26" como modelo. A gestão digita tudo (decisão do cliente); o servidor
calcula, com as mesmas fórmulas da planilha:

* **Participação na plataforma (até 50):** ``% = mín(1, estações realizadas
  ÷ (colaboradores × estações por colaborador))`` e ``pontos = % × 50``,
  arredondado a 1 casa;
* **SEGUNDOU – Diálogo + Mural (20)** e **Dinâmica da Atitude ao Resultado
  (30):** o status segue a ordem da planilha — Pendente (nada marcado), Não
  realizada, Falta a data, Fora do prazo, Menos de 50%, Validada, Falta
  conferir 50%. Só "Validada" vale os pontos. O SEGUNDOU vale até o prazo;
  a dinâmica, entre o início e o prazo;
* **Total (0 a 100)** = participação + SEGUNDOU + dinâmica;
* **Ranking com desempate (regulamento, item 8.2):** maior total; empatado,
  maior % de participação; ainda empatado, maior média de pontos por
  colaborador (soma dos pontos ÷ colaboradores, 1 casa). Persistindo o
  empate, a posição é dividida (a planilha manda conferir quem concluiu as
  6 estações e, por fim, sortear no encerramento).

Prazos, pesos e estações por colaborador ficam em parâmetros por campanha.
Sem parâmetros salvos, valem os da planilha (50/30/20 e 6 estações) e prazos
contados do início da campanha: início da dinâmica no 1º dia, prazo do
SEGUNDOU no 2º e prazo da dinâmica no 4º (07, 08 e 10/12 na #SDQ26).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.erros import Conflito, NaoEncontrado
from app.models.campanha import Campanha
from app.models.enums import StatusCampanha
from app.models.tripulacao_pontuacao import ParametrosTripulacoes, RegistroTripulacao
from app.services import auditoria, tripulacoes

PESO_PARTICIPACAO = Decimal("50")
PONTOS_DINAMICA = Decimal("30")
PONTOS_SEGUNDOU = Decimal("20")
ESTACOES_POR_COLABORADOR = 6

PENDENTE = "Pendente"
NAO_REALIZADA = "Não realizada"
FALTA_DATA = "Falta a data"
FORA_DO_PRAZO = "Fora do prazo"
MENOS_DA_METADE = "Menos de 50%"
VALIDADA = "Validada"
FALTA_CONFERIR = "Falta conferir 50%"

UMA_CASA = Decimal("0.1")

CAMPOS_REGISTRO = (
    "colaboradores",
    "estacoes_realizadas",
    "soma_pontos",
    "segundou_postou",
    "segundou_data",
    "segundou_metade",
    "dinamica_postou",
    "dinamica_data",
    "dinamica_metade",
    "observacoes",
)
CAMPOS_PARAMETROS = (
    "prazo_segundou",
    "inicio_dinamica",
    "prazo_dinamica",
    "peso_participacao",
    "pontos_dinamica",
    "pontos_segundou",
    "estacoes_por_colaborador",
)


def _arredondar(valor: Decimal | Fraction, casas: Decimal = UMA_CASA) -> Decimal:
    """Como o ARRED do Excel: metade para cima (os valores aqui não são negativos)."""
    if isinstance(valor, Fraction):
        valor = Decimal(valor.numerator) / Decimal(valor.denominator)
    return valor.quantize(casas, rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------
# Parâmetros
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Parametros:
    prazo_segundou: date | None
    inicio_dinamica: date | None
    prazo_dinamica: date | None
    peso_participacao: Decimal
    pontos_dinamica: Decimal
    pontos_segundou: Decimal
    estacoes_por_colaborador: int
    # False enquanto a gestão não salvou: valem os da planilha.
    salvos: bool = False


def parametros(db: Session, campanha: Campanha) -> Parametros:
    salvo = db.get(ParametrosTripulacoes, campanha.id)
    if salvo is not None:
        return Parametros(
            **{campo: getattr(salvo, campo) for campo in CAMPOS_PARAMETROS}, salvos=True
        )
    inicio = campanha.data_inicio
    return Parametros(
        prazo_segundou=inicio + timedelta(days=1),
        inicio_dinamica=inicio,
        prazo_dinamica=inicio + timedelta(days=3),
        peso_participacao=PESO_PARTICIPACAO,
        pontos_dinamica=PONTOS_DINAMICA,
        pontos_segundou=PONTOS_SEGUNDOU,
        estacoes_por_colaborador=ESTACOES_POR_COLABORADOR,
    )


def _garantir_aberta(campanha: Campanha) -> None:
    # A dinâmica pode ser conferida depois do fim da campanha; só a arquivada
    # (histórico guardado) não muda mais.
    if campanha.status is StatusCampanha.ARQUIVADA:
        raise Conflito("A campanha está arquivada: a pontuação das tripulações não muda mais.")


def _serializar(valor: Any) -> Any:
    if isinstance(valor, date | datetime):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    return valor


def salvar_parametros(
    db: Session, campanha: Campanha, dados: dict[str, Any], *, autor_id: int, ip: str | None
) -> Parametros:
    _garantir_aberta(campanha)
    if (
        dados.get("inicio_dinamica")
        and dados.get("prazo_dinamica")
        and dados["prazo_dinamica"] < dados["inicio_dinamica"]
    ):
        raise Conflito("O prazo da dinâmica não pode ser antes do início dela.")
    antes = parametros(db, campanha)
    salvo = db.get(ParametrosTripulacoes, campanha.id)
    if salvo is None:
        salvo = ParametrosTripulacoes(campanha_id=campanha.id)
        db.add(salvo)
    for campo in CAMPOS_PARAMETROS:
        setattr(salvo, campo, dados[campo])
    salvo.atualizado_por_id = autor_id
    auditoria.registrar(
        db,
        acao="TRIPULACAO_PARAMETROS",
        entidade="tripulacoes_parametros",
        entidade_id=campanha.id,
        campanha_id=campanha.id,
        usuario_id=autor_id,
        descricao="Prazos e pesos da pontuação das tripulações.",
        dados_anteriores={c: _serializar(getattr(antes, c)) for c in CAMPOS_PARAMETROS},
        dados_novos={c: _serializar(dados[c]) for c in CAMPOS_PARAMETROS},
        ip=ip,
    )
    db.flush()
    return parametros(db, campanha)


# --------------------------------------------------------------------------
# Cálculo de uma linha
# --------------------------------------------------------------------------
def status_da_atividade(
    postou: bool | None,
    data: date | None,
    metade: bool | None,
    *,
    inicio: date | None,
    prazo: date | None,
) -> str:
    """O status da planilha, na mesma ordem das condições dela.

    Sem prazo (ou sem início) definido, a data não é conferida nesse lado.
    """
    if postou is None:
        return PENDENTE
    if postou is False:
        return NAO_REALIZADA
    if data is None:
        return FALTA_DATA
    if (prazo is not None and data > prazo) or (inicio is not None and data < inicio):
        return FORA_DO_PRAZO
    if metade is False:
        return MENOS_DA_METADE
    if metade is True:
        return VALIDADA
    return FALTA_CONFERIR


@dataclass(slots=True)
class LinhaTripulacao:
    codigo: str
    nome: str
    colaboradores: int | None = None
    estacoes_realizadas: int | None = None
    soma_pontos: Decimal | None = None
    segundou_postou: bool | None = None
    segundou_data: date | None = None
    segundou_metade: bool | None = None
    dinamica_postou: bool | None = None
    dinamica_data: date | None = None
    dinamica_metade: bool | None = None
    observacoes: str | None = None
    atualizado_em: datetime | None = None
    # Calculados no servidor.
    participacao: Decimal | None = None  # 0 a 1, 4 casas (para exibir)
    pontos_participacao: Decimal = Decimal("0.0")
    segundou_status: str = PENDENTE
    pontos_segundou: Decimal = Decimal("0")
    dinamica_status: str = PENDENTE
    pontos_dinamica: Decimal = Decimal("0")
    total: Decimal = Decimal("0.0")
    media_pontos: Decimal | None = None
    posicao: int = 0
    _participacao_exata: Fraction = field(default=Fraction(0), repr=False)

    def chave(self) -> tuple[Decimal, Fraction, Decimal]:
        """O que decide a posição: total, % de participação, média (vazios = 0)."""
        return (self.total, self._participacao_exata, self.media_pontos or Decimal("0"))


def calcular(linha: LinhaTripulacao, p: Parametros) -> LinhaTripulacao:
    colaboradores = linha.colaboradores or 0
    if colaboradores > 0 and p.estacoes_por_colaborador > 0:
        exata = min(
            Fraction(1),
            Fraction(linha.estacoes_realizadas or 0, colaboradores * p.estacoes_por_colaborador),
        )
        linha._participacao_exata = exata
        linha.participacao = _arredondar(exata, Decimal("0.0001"))
        linha.pontos_participacao = _arredondar(exata * Fraction(p.peso_participacao))
    else:
        linha._participacao_exata = Fraction(0)
        linha.participacao = None
        linha.pontos_participacao = Decimal("0.0")

    linha.segundou_status = status_da_atividade(
        linha.segundou_postou,
        linha.segundou_data,
        linha.segundou_metade,
        inicio=None,
        prazo=p.prazo_segundou,
    )
    linha.pontos_segundou = p.pontos_segundou if linha.segundou_status == VALIDADA else Decimal("0")
    linha.dinamica_status = status_da_atividade(
        linha.dinamica_postou,
        linha.dinamica_data,
        linha.dinamica_metade,
        inicio=p.inicio_dinamica,
        prazo=p.prazo_dinamica,
    )
    linha.pontos_dinamica = p.pontos_dinamica if linha.dinamica_status == VALIDADA else Decimal("0")

    linha.total = _arredondar(
        linha.pontos_participacao + linha.pontos_segundou + linha.pontos_dinamica
    )
    linha.media_pontos = (
        _arredondar(Decimal(linha.soma_pontos) / colaboradores)
        if colaboradores > 0 and linha.soma_pontos is not None
        else None
    )
    return linha


def classificar(linhas: list[LinhaTripulacao]) -> list[LinhaTripulacao]:
    """Posição = 1 + quantas tripulações estão à frente; empate total divide."""
    for linha in linhas:
        linha.posicao = 1 + sum(1 for outra in linhas if outra.chave() > linha.chave())
    return sorted(linhas, key=lambda item: (item.posicao, item.codigo))


# --------------------------------------------------------------------------
# Quadro e registro
# --------------------------------------------------------------------------
def quadro(db: Session, campanha: Campanha) -> tuple[Parametros, list[LinhaTripulacao]]:
    """As 19 tripulações (nomes da gestão, se renomeadas) já calculadas."""
    p = parametros(db, campanha)
    registros = {
        item.codigo: item
        for item in db.scalars(
            select(RegistroTripulacao).where(RegistroTripulacao.campanha_id == campanha.id)
        ).all()
    }
    linhas = []
    for codigo, nome in tripulacoes.nomes(db).items():
        linha = LinhaTripulacao(codigo=codigo, nome=nome)
        registro = registros.get(codigo)
        if registro is not None:
            for campo in CAMPOS_REGISTRO:
                setattr(linha, campo, getattr(registro, campo))
            linha.atualizado_em = registro.atualizado_em
        linhas.append(calcular(linha, p))
    return p, classificar(linhas)


def salvar_registro(
    db: Session,
    campanha: Campanha,
    codigo: str,
    dados: dict[str, Any],
    *,
    autor_id: int,
    ip: str | None,
) -> None:
    _garantir_aberta(campanha)
    codigo = codigo.upper()
    if codigo not in tripulacoes.NOME_DA_ARTE:
        raise NaoEncontrado("Tripulação não encontrada.")

    registro = db.scalar(
        select(RegistroTripulacao).where(
            RegistroTripulacao.campanha_id == campanha.id, RegistroTripulacao.codigo == codigo
        )
    )
    antes = (
        {c: _serializar(getattr(registro, c)) for c in CAMPOS_REGISTRO} if registro else None
    )
    if registro is None:
        registro = RegistroTripulacao(campanha_id=campanha.id, codigo=codigo)
        db.add(registro)
    observacoes = (dados.get("observacoes") or "").strip() or None
    for campo in CAMPOS_REGISTRO:
        setattr(registro, campo, observacoes if campo == "observacoes" else dados.get(campo))
    registro.atualizado_por_id = autor_id
    db.flush()

    p = parametros(db, campanha)
    linha = calcular(
        LinhaTripulacao(
            codigo=codigo,
            nome=codigo,
            **{c: getattr(registro, c) for c in CAMPOS_REGISTRO},
        ),
        p,
    )
    auditoria.registrar(
        db,
        acao="TRIPULACAO_PONTUACAO",
        entidade="tripulacoes_registros",
        entidade_id=registro.id,
        campanha_id=campanha.id,
        usuario_id=autor_id,
        descricao=(
            f"{codigo}: total {linha.total} (participação {linha.pontos_participacao}, "
            f"SEGUNDOU {linha.segundou_status}, dinâmica {linha.dinamica_status})."
        ),
        dados_anteriores=antes,
        dados_novos={c: _serializar(getattr(registro, c)) for c in CAMPOS_REGISTRO},
        ip=ip,
    )

