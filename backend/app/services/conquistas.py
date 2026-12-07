"""Conquistas e medalhas (seção 14.7).

Medalhas são reconhecimento visual e **não somam pontos**, salvo configuração
explícita de ``pontos_extras`` pelo gestor. O catálogo é por campanha e pode
ser editado: o que vem abaixo é o conteúdo inicial.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models.campanha import Campanha, Estacao, Passaporte
from app.models.enums import (
    AtitudeEstacao,
    CriterioConquista,
    OrigemPonto,
    TipoNotificacao,
)
from app.models.gamificacao import Conquista, ConquistaUsuario
from app.models.pontuacao import LancamentoPonto
from app.models.resposta import ProgressoEstacao, Resposta
from app.models.sugestao import Sugestao
from app.models.usuario import Usuario
from app.services import notificacoes

# Os seis carimbos do Passaporte da Qualidade (dossiê SDQ26, seção 7): um por
# estação concluída. Na campanha SDQ26 são as únicas conquistas ativas.
CARIMBOS = [
    (AtitudeEstacao.PERCEBER, "Olhar de Qualidade", "eye"),
    (AtitudeEstacao.FAZER, "Jeito Certo de Fazer", "clipboard-check"),
    (AtitudeEstacao.DECIDIR, "Caminhos da Decisão", "check-circle"),
    (AtitudeEstacao.AGIR, "Contra o Relógio", "zap"),
    (AtitudeEstacao.AVALIAR, "Fato ou Achismo?", "search"),
    (AtitudeEstacao.MELHORAR, "Melhoria em Cadeia", "lightbulb"),
]
CODIGOS_CARIMBOS = {f"CARIMBO_{atitude.value}" for atitude, _, _ in CARIMBOS}

CATALOGO_INICIAL = [
    {
        "codigo": "PRIMEIRO_PASSO",
        "nome": "Primeiro Passo",
        "descricao": "Concluiu o primeiro desafio da jornada.",
        "icone": "footprints",
        "criterio": CriterioConquista.PRIMEIRO_DESAFIO,
        "config": {},
        "ordem": 1,
    },
    *(
        {
            "codigo": f"CARIMBO_{atitude.value}",
            "nome": f"Carimbo {atitude.value.capitalize()}",
            "descricao": f"Concluiu a estação {estacao}.",
            "icone": icone,
            "criterio": CriterioConquista.ESTACAO_CONCLUIDA,
            "config": {"atitude": atitude.value},
            "ordem": 2 + indice,
        }
        for indice, (atitude, estacao, icone) in enumerate(CARIMBOS)
    ),
    {
        "codigo": "PARTICIPACAO_EM_DIA",
        "nome": "Participação em Dia",
        "descricao": "Concluiu um desafio no próprio dia da liberação.",
        "icone": "calendar-check",
        "criterio": CriterioConquista.DESAFIO_NO_PRAZO,
        "config": {},
        "ordem": 8,
    },
    {
        "codigo": "IDEIA_EM_DESTAQUE",
        "nome": "Ideia em Destaque",
        "descricao": "Teve uma sugestão selecionada pela gestão da qualidade.",
        "icone": "lightbulb",
        "criterio": CriterioConquista.SUGESTAO_DESTAQUE,
        "config": {},
        "ordem": 9,
    },
    {
        "codigo": "COMPROMISSO_COM_A_QUALIDADE",
        "nome": "Compromisso com a Qualidade",
        "descricao": "Concluiu as seis estações da jornada.",
        "icone": "award",
        "criterio": CriterioConquista.JORNADA_CONCLUIDA,
        "config": {},
        "ordem": 10,
    },
]


def manter_so_carimbos(db: Session, campanha: Campanha) -> int:
    """Desativa as conquistas que não são carimbos de estação (modelo SDQ26).

    O dossiê prevê só os seis carimbos do passaporte. As outras conquistas
    continuam no catálogo, desativadas: não são concedidas nem aparecem.
    """
    semear_catalogo(db, campanha)
    desativadas = 0
    for conquista in db.scalars(select(Conquista).where(Conquista.campanha_id == campanha.id)):
        if conquista.codigo not in CODIGOS_CARIMBOS and conquista.ativa:
            conquista.ativa = False
            desativadas += 1
    db.flush()
    return desativadas


def semear_catalogo(db: Session, campanha: Campanha) -> int:
    """Cria o catálogo inicial da campanha, sem duplicar o que já existe."""
    criadas = 0
    for modelo in CATALOGO_INICIAL:
        existente = db.scalar(
            select(Conquista).where(
                Conquista.campanha_id == campanha.id,
                Conquista.codigo == modelo["codigo"],
            )
        )
        if existente is not None:
            continue

        db.add(
            Conquista(
                campanha_id=campanha.id,
                codigo=modelo["codigo"],
                nome=modelo["nome"],
                descricao=modelo["descricao"],
                icone=modelo["icone"],
                criterio=modelo["criterio"],
                config=modelo["config"],
                pontos_extras=Decimal("0.00"),
                ordem=modelo["ordem"],
                ativa=True,
            )
        )
        criadas += 1

    db.flush()
    return criadas


# --------------------------------------------------------------------------
# Avaliação dos critérios
# --------------------------------------------------------------------------
def _concluiu_estacao_com_atitude(
    db: Session, campanha_id: int, usuario_id: int, atitude: str
) -> bool:
    return bool(
        db.scalar(
            select(func.count(ProgressoEstacao.id))
            .join(Estacao, Estacao.id == ProgressoEstacao.estacao_id)
            .where(
                ProgressoEstacao.campanha_id == campanha_id,
                ProgressoEstacao.usuario_id == usuario_id,
                ProgressoEstacao.concluido_em.isnot(None),
                Estacao.atitude == atitude,
            )
        )
    )


def _criterio_atendido(
    db: Session, campanha: Campanha, usuario: Usuario, conquista: Conquista
) -> bool:
    match conquista.criterio:
        case CriterioConquista.PRIMEIRO_DESAFIO:
            return bool(
                db.scalar(
                    select(func.count(Resposta.id)).where(
                        Resposta.campanha_id == campanha.id,
                        Resposta.usuario_id == usuario.id,
                    )
                )
            )

        case CriterioConquista.ESTACAO_CONCLUIDA:
            atitude = str((conquista.config or {}).get("atitude") or "")
            if not atitude:
                return False
            return _concluiu_estacao_com_atitude(db, campanha.id, usuario.id, atitude)

        case CriterioConquista.DESAFIO_NO_PRAZO:
            return bool(
                db.scalar(
                    select(func.count(Resposta.id)).where(
                        Resposta.campanha_id == campanha.id,
                        Resposta.usuario_id == usuario.id,
                        Resposta.dias_atraso == 0,
                    )
                )
            )

        case CriterioConquista.SUGESTAO_DESTAQUE:
            return bool(
                db.scalar(
                    select(func.count(Sugestao.id)).where(
                        Sugestao.campanha_id == campanha.id,
                        Sugestao.usuario_id == usuario.id,
                        Sugestao.destaque.is_(True),
                    )
                )
            )

        case CriterioConquista.JORNADA_CONCLUIDA:
            passaporte = db.scalar(
                select(Passaporte).where(
                    Passaporte.campanha_id == campanha.id,
                    Passaporte.usuario_id == usuario.id,
                )
            )
            return passaporte is not None and passaporte.concluido_em is not None

        case CriterioConquista.MANUAL:
            # Entregue pelo gestor, nunca por avaliação automática.
            return False

    return False


def avaliar(db: Session, campanha: Campanha, usuario: Usuario) -> list[Conquista]:
    """Concede as conquistas cujos critérios o participante já cumpre.

    Idempotente: a restrição única (conquista, usuário) impede duplicar, e
    conquistas já obtidas são ignoradas. Perfis de gestão não recebem medalhas,
    exceto na campanha de teste, que é só deles.
    """
    from app.services.permissoes import participa_da

    if not participa_da(usuario, campanha):
        return []
    ja_tem = {
        linha
        for linha in db.scalars(
            select(ConquistaUsuario.conquista_id).where(
                ConquistaUsuario.campanha_id == campanha.id,
                ConquistaUsuario.usuario_id == usuario.id,
            )
        )
    }

    candidatas = db.scalars(
        select(Conquista)
        .where(Conquista.campanha_id == campanha.id, Conquista.ativa.is_(True))
        .order_by(Conquista.ordem)
    ).all()

    novas: list[Conquista] = []
    agora = agora_utc()

    for conquista in candidatas:
        if conquista.id in ja_tem:
            continue
        if not _criterio_atendido(db, campanha, usuario, conquista):
            continue

        db.add(
            ConquistaUsuario(
                conquista_id=conquista.id,
                usuario_id=usuario.id,
                campanha_id=campanha.id,
                conquistado_em=agora,
            )
        )
        novas.append(conquista)

        # Medalhas não pontuam, salvo configuração explícita (seção 14.7).
        if conquista.pontos_extras and conquista.pontos_extras > 0:
            db.add(
                LancamentoPonto(
                    campanha_id=campanha.id,
                    usuario_id=usuario.id,
                    origem=OrigemPonto.CONQUISTA,
                    referencia_id=conquista.id,
                    pontos=conquista.pontos_extras,
                    descricao=f"Conquista: {conquista.nome}",
                    criado_em=agora,
                )
            )

        notificacoes.criar(
            db,
            usuario_id=usuario.id,
            campanha_id=campanha.id,
            tipo=TipoNotificacao.MEDALHA_CONQUISTADA,
            titulo="Nova conquista!",
            mensagem=f"Você conquistou a medalha {conquista.nome}.",
            # As medalhas ficam em Minha Gamificação; /conquistas não existe.
            link="/gamificacao",
        )

    db.flush()
    return novas


def minhas(db: Session, campanha_id: int, usuario_id: int) -> list[ConquistaUsuario]:
    return list(
        db.scalars(
            select(ConquistaUsuario)
            .join(Conquista, Conquista.id == ConquistaUsuario.conquista_id)
            .where(
                ConquistaUsuario.campanha_id == campanha_id,
                ConquistaUsuario.usuario_id == usuario_id,
            )
            .order_by(Conquista.ordem)
        )
    )


def catalogo(db: Session, campanha_id: int) -> list[Conquista]:
    return list(
        db.scalars(
            select(Conquista)
            .where(Conquista.campanha_id == campanha_id, Conquista.ativa.is_(True))
            .order_by(Conquista.ordem)
        )
    )


def contar(db: Session, campanha_id: int, usuario_id: int) -> int:
    return (
        db.scalar(
            select(func.count(ConquistaUsuario.id)).where(
                ConquistaUsuario.campanha_id == campanha_id,
                ConquistaUsuario.usuario_id == usuario_id,
            )
        )
        or 0
    )
