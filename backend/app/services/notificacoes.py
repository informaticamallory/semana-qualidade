"""Centro de notificações (seção 22).

As notificações ficam no banco e são lidas dentro da plataforma. Nenhum
serviço externo de mensagens é necessário para o funcionamento básico.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models.enums import TipoNotificacao
from app.models.gamificacao import Notificacao


def criar(
    db: Session,
    *,
    usuario_id: int,
    tipo: TipoNotificacao,
    titulo: str,
    mensagem: str,
    campanha_id: int | None = None,
    link: str | None = None,
) -> Notificacao:
    notificacao = Notificacao(
        usuario_id=usuario_id,
        campanha_id=campanha_id,
        tipo=tipo,
        titulo=titulo,
        mensagem=mensagem,
        link=link,
        criado_em=agora_utc(),
    )
    db.add(notificacao)
    db.flush()
    return notificacao


def nao_lidas(db: Session, usuario_id: int) -> list[Notificacao]:
    return list(
        db.scalars(
            select(Notificacao)
            .where(Notificacao.usuario_id == usuario_id, Notificacao.lida_em.is_(None))
            .order_by(Notificacao.criado_em.desc())
        )
    )


def marcar_como_lida(db: Session, notificacao: Notificacao) -> None:
    if notificacao.lida_em is None:
        notificacao.lida_em = agora_utc()
