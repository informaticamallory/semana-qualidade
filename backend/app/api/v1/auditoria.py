"""Consulta do histórico administrativo — exclusiva do Superadmin.

Os registros são gravados pelas próprias ações (``app.services.auditoria``),
na mesma transação. Aqui só se lê: não há rota que altere ou apague histórico.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.api.deps import SessaoDB, UsuarioSuperadmin
from app.core.tempo import FUSO_LOCAL
from app.models.usuario import LogAuditoria, Usuario
from app.schemas.comum import Pagina

router = APIRouter(prefix="/auditoria", tags=["Auditoria"])


class Responsavel(BaseModel):
    id: int
    nome_completo: str
    matricula: str


class RegistroAuditoria(BaseModel):
    id: int
    criado_em: datetime
    acao: str
    entidade: str
    entidade_id: int | None = None
    campanha_id: int | None = None
    descricao: str | None = None
    responsavel: Responsavel | None = None
    alvo: str | None = None
    dados_anteriores: dict[str, Any] | None = None
    dados_novos: dict[str, Any] | None = None
    ip: str | None = None


def _inicio_do_dia(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=FUSO_LOCAL).astimezone(UTC)


@router.get("", response_model=Pagina[RegistroAuditoria])
def listar(
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    acao: str | None = None,
    entidade: str | None = None,
    entidade_id: int | None = None,
    campanha_id: int | None = None,
    responsavel: Annotated[
        str | None, Query(description="Nome ou matrícula de quem executou")
    ] = None,
    desde: date | None = None,
    ate: date | None = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Pagina[RegistroAuditoria]:
    consulta = select(LogAuditoria)

    if acao:
        consulta = consulta.where(LogAuditoria.acao == acao)
    if entidade:
        consulta = consulta.where(LogAuditoria.entidade == entidade)
    if entidade_id is not None:
        consulta = consulta.where(LogAuditoria.entidade_id == entidade_id)
    if campanha_id is not None:
        consulta = consulta.where(LogAuditoria.campanha_id == campanha_id)
    if responsavel:
        termo = f"%{responsavel.strip()}%"
        autores = select(Usuario.id).where(
            or_(Usuario.nome_completo.ilike(termo), Usuario.matricula.ilike(termo))
        )
        consulta = consulta.where(LogAuditoria.usuario_id.in_(autores))
    # Os dias são do calendário local; os instantes estão gravados em UTC.
    if desde is not None:
        consulta = consulta.where(LogAuditoria.criado_em >= _inicio_do_dia(desde))
    if ate is not None:
        consulta = consulta.where(
            LogAuditoria.criado_em < _inicio_do_dia(ate + timedelta(days=1))
        )

    total = db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    registros = db.scalars(
        consulta.order_by(LogAuditoria.criado_em.desc(), LogAuditoria.id.desc())
        .offset((pagina - 1) * tamanho)
        .limit(tamanho)
    ).all()

    # Nome da conta afetada, quando a operação foi sobre um usuário.
    ids_alvo = {
        item.entidade_id
        for item in registros
        if item.entidade == "usuarios" and item.entidade_id is not None
    }
    nomes_alvo = (
        dict(db.execute(select(Usuario.id, Usuario.nome_completo).where(Usuario.id.in_(ids_alvo))).all())
        if ids_alvo
        else {}
    )

    return Pagina(
        itens=[
            RegistroAuditoria(
                id=item.id,
                criado_em=item.criado_em,
                acao=item.acao,
                entidade=item.entidade,
                entidade_id=item.entidade_id,
                campanha_id=item.campanha_id,
                descricao=item.descricao,
                responsavel=(
                    Responsavel(
                        id=item.usuario.id,
                        nome_completo=item.usuario.nome_completo,
                        matricula=item.usuario.matricula,
                    )
                    if item.usuario is not None
                    else None
                ),
                alvo=nomes_alvo.get(item.entidade_id) if item.entidade == "usuarios" else None,
                dados_anteriores=item.dados_anteriores,
                dados_novos=item.dados_novos,
                ip=item.ip,
            )
            for item in registros
        ],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
    )


@router.get("/acoes", response_model=list[str])
def acoes(db: SessaoDB, autor: UsuarioSuperadmin) -> list[str]:
    """Ações já registradas, para o filtro da tela."""
    return list(db.scalars(select(LogAuditoria.acao).distinct().order_by(LogAuditoria.acao)))
