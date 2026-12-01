"""Cadastro de áreas, setores e turnos."""

from __future__ import annotations

from fastapi import APIRouter, status
from sqlalchemy import func, select

from app.api.deps import IpCliente, SessaoDB, UsuarioAdmin, UsuarioAtual
from app.core.erros import Conflito, NaoEncontrado
from app.models.organizacao import Area, Setor, Turno
from app.schemas.comum import Mensagem
from app.schemas.usuario import (
    AreaDetalhe,
    AreaDoSetor,
    AreaEntrada,
    SetorDetalhe,
    SetorEntrada,
    SetorResumo,
    TurnoDetalhe,
    TurnoEntrada,
    TurnoResumo,
)
from app.services import auditoria

router = APIRouter(tags=["Organizacao"])


# --------------------------------------------------------------------------
# Leitura: qualquer usuario autenticado precisa disso para formularios.
# --------------------------------------------------------------------------
@router.get("/setores", response_model=list[SetorResumo])
def listar_setores(db: SessaoDB, usuario: UsuarioAtual) -> list[SetorResumo]:
    itens = db.scalars(select(Setor).where(Setor.ativo.is_(True)).order_by(Setor.nome)).all()
    return [SetorResumo.model_validate(item) for item in itens]


@router.get("/turnos", response_model=list[TurnoResumo])
def listar_turnos(db: SessaoDB, usuario: UsuarioAtual) -> list[TurnoResumo]:
    itens = db.scalars(select(Turno).where(Turno.ativo.is_(True)).order_by(Turno.nome)).all()
    return [TurnoResumo.model_validate(item) for item in itens]


# --------------------------------------------------------------------------
# Escrita: exclusiva do administrador (secao 3.1).
# --------------------------------------------------------------------------
@router.post("/setores", response_model=SetorDetalhe, status_code=status.HTTP_201_CREATED)
def criar_setor(
    dados: SetorEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> SetorDetalhe:
    nome = dados.nome.strip()
    if db.scalar(select(Setor).where(Setor.nome == nome)):
        raise Conflito(f"Já existe um setor chamado {nome}.")

    setor = Setor(nome=nome, descricao=dados.descricao, ativo=dados.ativo)
    db.add(setor)
    db.flush()
    auditoria.registrar(
        db,
        acao="SETOR_CRIADO",
        entidade="setores",
        entidade_id=setor.id,
        usuario_id=autor.id,
        dados_novos={"nome": nome},
        ip=ip,
    )
    db.commit()
    db.refresh(setor)
    return SetorDetalhe.model_validate(setor)


@router.patch("/setores/{setor_id}", response_model=SetorDetalhe)
def atualizar_setor(
    setor_id: int, dados: SetorEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> SetorDetalhe:
    setor = db.get(Setor, setor_id)
    if setor is None:
        raise NaoEncontrado("Setor não encontrado.")

    antes = {"nome": setor.nome, "ativo": setor.ativo}
    setor.nome = dados.nome.strip()
    setor.descricao = dados.descricao
    setor.ativo = dados.ativo

    auditoria.registrar(
        db,
        acao="SETOR_ATUALIZADO",
        entidade="setores",
        entidade_id=setor.id,
        usuario_id=autor.id,
        dados_anteriores=antes,
        dados_novos={"nome": setor.nome, "ativo": setor.ativo},
        ip=ip,
    )
    db.commit()
    db.refresh(setor)
    return SetorDetalhe.model_validate(setor)


# --------------------------------------------------------------------------
# Áreas: agrupam setores para o ranking (Administrativo, Fábrica…)
# --------------------------------------------------------------------------
def _area_detalhe(db: SessaoDB, area: Area) -> AreaDetalhe:
    setores = db.scalars(
        select(Setor).where(Setor.area_id == area.id).order_by(Setor.nome)
    ).all()
    return AreaDetalhe(
        id=area.id,
        nome=area.nome,
        setores=[SetorResumo.model_validate(setor) for setor in setores],
    )


def _nome_de_area_livre(db: SessaoDB, nome: str, exceto: int | None = None) -> None:
    existente = db.scalar(select(Area).where(func.lower(Area.nome) == nome.lower()))
    if existente is not None and existente.id != exceto:
        raise Conflito(f"Já existe uma área chamada {existente.nome}.")


@router.get("/areas", response_model=list[AreaDetalhe])
def listar_areas(db: SessaoDB, usuario: UsuarioAtual) -> list[AreaDetalhe]:
    """Áreas com os setores de cada uma (o ranking e a gestão usam)."""
    return [
        _area_detalhe(db, area) for area in db.scalars(select(Area).order_by(Area.nome)).all()
    ]


@router.post("/areas", response_model=AreaDetalhe, status_code=status.HTTP_201_CREATED)
def criar_area(
    dados: AreaEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> AreaDetalhe:
    nome = " ".join(dados.nome.split())
    _nome_de_area_livre(db, nome)
    area = Area(nome=nome)
    db.add(area)
    db.flush()
    auditoria.registrar(
        db,
        acao="AREA_CRIADA",
        entidade="areas",
        entidade_id=area.id,
        usuario_id=autor.id,
        dados_novos={"nome": nome},
        ip=ip,
    )
    db.commit()
    return _area_detalhe(db, area)


@router.patch("/areas/{area_id}", response_model=AreaDetalhe)
def renomear_area(
    area_id: int, dados: AreaEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> AreaDetalhe:
    area = db.get(Area, area_id)
    if area is None:
        raise NaoEncontrado("Área não encontrada.")
    nome = " ".join(dados.nome.split())
    _nome_de_area_livre(db, nome, exceto=area.id)
    antes = area.nome
    area.nome = nome
    auditoria.registrar(
        db,
        acao="AREA_ATUALIZADA",
        entidade="areas",
        entidade_id=area.id,
        usuario_id=autor.id,
        dados_anteriores={"nome": antes},
        dados_novos={"nome": nome},
        ip=ip,
    )
    db.commit()
    return _area_detalhe(db, area)


@router.delete("/areas/{area_id}", response_model=Mensagem)
def excluir_area(area_id: int, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente) -> Mensagem:
    """Os setores da área ficam sem área; nenhum dado de pessoa muda."""
    area = db.get(Area, area_id)
    if area is None:
        raise NaoEncontrado("Área não encontrada.")
    setores = db.scalars(select(Setor).where(Setor.area_id == area.id)).all()
    for setor in setores:
        setor.area_id = None
    nome = area.nome
    auditoria.registrar(
        db,
        acao="AREA_EXCLUIDA",
        entidade="areas",
        entidade_id=area.id,
        usuario_id=autor.id,
        dados_anteriores={"nome": nome, "setores": [setor.nome for setor in setores]},
        ip=ip,
    )
    db.delete(area)
    db.commit()
    return Mensagem(mensagem=f"Área {nome} excluída. {len(setores)} setor(es) ficaram sem área.")


@router.put("/setores/{setor_id}/area", response_model=SetorResumo)
def definir_area_do_setor(
    setor_id: int, dados: AreaDoSetor, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> SetorResumo:
    setor = db.get(Setor, setor_id)
    if setor is None:
        raise NaoEncontrado("Setor não encontrado.")
    area = None
    if dados.area_id is not None:
        area = db.get(Area, dados.area_id)
        if area is None:
            raise NaoEncontrado("Área não encontrada.")
    antes = setor.area.nome if setor.area else None
    setor.area_id = area.id if area else None
    auditoria.registrar(
        db,
        acao="SETOR_AREA_DEFINIDA",
        entidade="setores",
        entidade_id=setor.id,
        usuario_id=autor.id,
        dados_anteriores={"area": antes},
        dados_novos={"area": area.nome if area else None},
        descricao=f"Setor {setor.nome}: área {area.nome if area else 'nenhuma'}.",
        ip=ip,
    )
    db.commit()
    db.refresh(setor)
    return SetorResumo.model_validate(setor)


@router.post("/turnos", response_model=TurnoDetalhe, status_code=status.HTTP_201_CREATED)
def criar_turno(
    dados: TurnoEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> TurnoDetalhe:
    nome = dados.nome.strip()
    if db.scalar(select(Turno).where(Turno.nome == nome)):
        raise Conflito(f"Já existe um turno chamado {nome}.")

    turno = Turno(nome=nome, descricao=dados.descricao, ativo=dados.ativo)
    db.add(turno)
    db.flush()
    auditoria.registrar(
        db,
        acao="TURNO_CRIADO",
        entidade="turnos",
        entidade_id=turno.id,
        usuario_id=autor.id,
        dados_novos={"nome": nome},
        ip=ip,
    )
    db.commit()
    db.refresh(turno)
    return TurnoDetalhe.model_validate(turno)


@router.patch("/turnos/{turno_id}", response_model=TurnoDetalhe)
def atualizar_turno(
    turno_id: int, dados: TurnoEntrada, db: SessaoDB, autor: UsuarioAdmin, ip: IpCliente
) -> TurnoDetalhe:
    turno = db.get(Turno, turno_id)
    if turno is None:
        raise NaoEncontrado("Turno não encontrado.")

    antes = {"nome": turno.nome, "ativo": turno.ativo}
    turno.nome = dados.nome.strip()
    turno.descricao = dados.descricao
    turno.ativo = dados.ativo

    auditoria.registrar(
        db,
        acao="TURNO_ATUALIZADO",
        entidade="turnos",
        entidade_id=turno.id,
        usuario_id=autor.id,
        dados_anteriores=antes,
        dados_novos={"nome": turno.nome, "ativo": turno.ativo},
        ip=ip,
    )
    db.commit()
    db.refresh(turno)
    return TurnoDetalhe.model_validate(turno)
