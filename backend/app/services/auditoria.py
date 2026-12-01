"""Trilha de auditoria.

Toda acao administrativa relevante passa por aqui. O registro e adicionado a
sessao corrente, dentro da mesma transacao da acao auditada: se a acao falhar,
o log tambem nao e gravado.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.tempo import agora_utc
from app.models.usuario import LogAuditoria


def registrar(
    db: Session,
    *,
    acao: str,
    entidade: str,
    entidade_id: int | None = None,
    usuario_id: int | None = None,
    campanha_id: int | None = None,
    descricao: str | None = None,
    dados_anteriores: dict[str, Any] | None = None,
    dados_novos: dict[str, Any] | None = None,
    ip: str | None = None,
) -> LogAuditoria:
    log = LogAuditoria(
        acao=acao,
        entidade=entidade,
        entidade_id=entidade_id,
        usuario_id=usuario_id,
        campanha_id=campanha_id,
        descricao=descricao,
        dados_anteriores=dados_anteriores,
        dados_novos=dados_novos,
        ip=ip,
        criado_em=agora_utc(),
    )
    db.add(log)
    return log
