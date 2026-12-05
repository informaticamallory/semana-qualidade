"""Administração de usuários e permissões — exclusiva do Superadmin.

Não existe cadastro administrativo de contas: cada pessoa cria a própria pelo
"Iniciar minha jornada" e nasce como participante. Aqui o Superadmin apenas
administra contas existentes — perfil, bloqueio, dados cadastrais e
recuperação de acesso. Toda alteração fica na trilha de auditoria.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import func, or_, select

from app.api.deps import IpCliente, SessaoDB, UsuarioSuperadmin
from app.core.erros import Conflito
from app.models.enums import PerfilUsuario
from app.models.usuario import Usuario
from app.schemas.comum import Mensagem, Pagina
from app.schemas.usuario import (
    AvaliadorIdeiasAlteracao,
    CodigoAtivacaoGerado,
    ExclusaoConta,
    PerfilAlteracao,
    PerfilComPermissoes,
    UsuarioAtualizacao,
    UsuarioDetalhe,
)
from app.services import auditoria
from app.services import usuarios as servico
from app.services.autenticacao import revogar_todas
from app.services.permissoes import PERMISSAO_AVALIAR_IDEIAS, permissoes

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])


@router.get("", response_model=Pagina[UsuarioDetalhe])
def listar(
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    busca: Annotated[str | None, Query(description="Nome ou matrícula")] = None,
    perfil: PerfilUsuario | None = None,
    avalia_ideias: Annotated[
        bool | None, Query(description="Com perfil COLABORADOR: avaliador de ideias ou não")
    ] = None,
    ativo: bool | None = None,
    setor_id: int | None = None,
    turno_id: int | None = None,
    pagina: Annotated[int, Query(ge=1)] = 1,
    tamanho: Annotated[int, Query(ge=1, le=200)] = 25,
) -> Pagina[UsuarioDetalhe]:
    consulta = select(Usuario)

    if busca:
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            or_(Usuario.nome_completo.ilike(termo), Usuario.matricula.ilike(termo))
        )
    if perfil is not None:
        consulta = consulta.where(Usuario.perfil == perfil)
    if avalia_ideias is not None:
        consulta = consulta.where(Usuario.avalia_ideias.is_(avalia_ideias))
    if ativo is not None:
        consulta = consulta.where(Usuario.ativo.is_(ativo))
    if setor_id is not None:
        consulta = consulta.where(Usuario.setor_id == setor_id)
    if turno_id is not None:
        consulta = consulta.where(Usuario.turno_id == turno_id)

    total = db.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    itens = db.scalars(
        consulta.order_by(Usuario.nome_completo)
        .offset((pagina - 1) * tamanho)
        .limit(tamanho)
    ).all()

    return Pagina(
        itens=[UsuarioDetalhe.model_validate(item) for item in itens],
        total=total,
        pagina=pagina,
        tamanho=tamanho,
    )


@router.get("/perfis", response_model=list[PerfilComPermissoes])
def perfis(autor: UsuarioSuperadmin) -> list[PerfilComPermissoes]:
    """O que cada perfil permite, para a tela mostrar antes de alterar."""
    return [
        PerfilComPermissoes(perfil=perfil, permissoes=permissoes(perfil))
        for perfil in PerfilUsuario
    ]


@router.get("/{usuario_id}", response_model=UsuarioDetalhe)
def obter(usuario_id: int, db: SessaoDB, autor: UsuarioSuperadmin) -> UsuarioDetalhe:
    return UsuarioDetalhe.model_validate(servico.obter_ou_404(db, usuario_id))


@router.patch("/{usuario_id}", response_model=UsuarioDetalhe)
def atualizar(
    usuario_id: int,
    dados: UsuarioAtualizacao,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> UsuarioDetalhe:
    """Nome, setor e turno. Perfil e bloqueio têm rotas próprias."""
    usuario = servico.obter_ou_404(db, usuario_id)
    alteracoes = dados.model_dump(exclude_unset=True)

    if "setor_id" in alteracoes or "turno_id" in alteracoes:
        servico.validar_setor_turno(
            db,
            alteracoes.get("setor_id", usuario.setor_id),
            alteracoes.get("turno_id", usuario.turno_id),
        )

    antes = {campo: getattr(usuario, campo) for campo in alteracoes}
    for campo, valor in alteracoes.items():
        setattr(usuario, campo, valor)

    auditoria.registrar(
        db,
        acao="USUARIO_ATUALIZADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        dados_anteriores=antes,
        dados_novos=alteracoes,
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return UsuarioDetalhe.model_validate(usuario)


@router.put("/{usuario_id}/perfil", response_model=UsuarioDetalhe)
def alterar_perfil(
    usuario_id: int,
    dados: PerfilAlteracao,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> UsuarioDetalhe:
    """Promove ou rebaixa a conta: é assim que permissões são concedidas."""
    usuario = servico.obter_ou_404(db, usuario_id)
    if dados.avalia_ideias and dados.perfil is not PerfilUsuario.COLABORADOR:
        raise Conflito(
            "Avaliador de ideias é um participante: a gestão já avalia as ideias pelo perfil."
        )
    avaliava = usuario.avaliador_de_ideias
    anterior = servico.alterar_perfil(db, autor=autor, usuario=usuario, perfil=dados.perfil)
    # A marcação de avaliador é do participante: com a troca de perfil ela cai
    # (para não voltar sozinha num rebaixamento futuro), a não ser que a
    # gestão seja rebaixada direto para avaliador.
    usuario.avalia_ideias = dados.avalia_ideias

    def rotulo(perfil: PerfilUsuario, avalia: bool) -> str:
        return "Avaliador de ideias" if avalia else servico.ROTULO_PERFIL[perfil]

    def permissoes_de(perfil: PerfilUsuario, avalia: bool) -> list[str]:
        return permissoes(perfil) + ([PERMISSAO_AVALIAR_IDEIAS] if avalia else [])

    promocao = dados.perfil is not PerfilUsuario.COLABORADOR
    acao = "USUARIO_PROMOVIDO" if promocao else "USUARIO_REBAIXADO"
    auditoria.registrar(
        db,
        acao=acao,
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        descricao=(
            f"{usuario.nome_completo}: {rotulo(anterior, avaliava)} → "
            f"{rotulo(dados.perfil, dados.avalia_ideias)}."
        ),
        dados_anteriores={
            "perfil": anterior.value,
            "avalia_ideias": avaliava,
            "permissoes": permissoes_de(anterior, avaliava),
        },
        dados_novos={
            "perfil": dados.perfil.value,
            "avalia_ideias": dados.avalia_ideias,
            "permissoes": permissoes_de(dados.perfil, dados.avalia_ideias),
        },
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return UsuarioDetalhe.model_validate(usuario)


@router.put("/{usuario_id}/avaliador-ideias", response_model=UsuarioDetalhe)
def alterar_avaliador_de_ideias(
    usuario_id: int,
    dados: AvaliadorIdeiasAlteracao,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> UsuarioDetalhe:
    """Liga ou desliga o avaliador de ideias de um participante.

    Ele continua participante (jornada, ranking, premiação) e ganha só a nota
    da Ideia que Vale. Gestão já avalia pelo perfil, por isso a marcação é só
    para participantes.
    """
    usuario = servico.obter_ou_404(db, usuario_id)
    if usuario.perfil is not PerfilUsuario.COLABORADOR:
        raise Conflito(
            "Só participantes recebem a marcação de avaliador de ideias: "
            "a gestão já avalia as ideias pelo perfil."
        )
    if usuario.avalia_ideias == dados.ativo:
        return UsuarioDetalhe.model_validate(usuario)

    usuario.avalia_ideias = dados.ativo
    auditoria.registrar(
        db,
        acao="AVALIADOR_IDEIAS_LIGADO" if dados.ativo else "AVALIADOR_IDEIAS_DESLIGADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        descricao=(
            f"{usuario.nome_completo} "
            + ("passa a avaliar as ideias." if dados.ativo else "deixa de avaliar as ideias.")
        ),
        dados_anteriores={"avalia_ideias": not dados.ativo},
        dados_novos={"avalia_ideias": dados.ativo},
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return UsuarioDetalhe.model_validate(usuario)


@router.post("/{usuario_id}/bloquear", response_model=UsuarioDetalhe)
def bloquear(
    usuario_id: int, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> UsuarioDetalhe:
    """Bloqueia o acesso e encerra as sessões. Nada é apagado."""
    usuario = servico.obter_ou_404(db, usuario_id)
    servico.bloquear(db, autor=autor, usuario=usuario)
    auditoria.registrar(
        db,
        acao="USUARIO_BLOQUEADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        descricao=f"Acesso de {usuario.nome_completo} bloqueado.",
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return UsuarioDetalhe.model_validate(usuario)


@router.post("/{usuario_id}/desbloquear", response_model=UsuarioDetalhe)
def desbloquear(
    usuario_id: int, db: SessaoDB, autor: UsuarioSuperadmin, ip: IpCliente
) -> UsuarioDetalhe:
    usuario = servico.obter_ou_404(db, usuario_id)
    servico.desbloquear(db, autor=autor, usuario=usuario)
    auditoria.registrar(
        db,
        acao="USUARIO_DESBLOQUEADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        descricao=f"Acesso de {usuario.nome_completo} desbloqueado.",
        ip=ip,
    )
    db.commit()
    db.refresh(usuario)
    return UsuarioDetalhe.model_validate(usuario)


@router.post("/{usuario_id}/excluir", response_model=Mensagem)
def excluir(
    usuario_id: int,
    dados: ExclusaoConta,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> Mensagem:
    """Exclui uma conta que nunca participou da jornada.

    Quem já participou só pode ser bloqueado: excluir apagaria respostas e
    pontos e mudaria o ranking. A auditoria guarda quem foi excluído.
    """
    usuario = servico.obter_ou_404(db, usuario_id)
    retrato = {
        "id": usuario.id,
        "matricula": usuario.matricula,
        "nome_completo": usuario.nome_completo,
        "perfil": usuario.perfil.value,
        "setor": usuario.setor.nome if usuario.setor else None,
        "turno": usuario.turno.nome if usuario.turno else None,
    }
    servico.excluir(db, autor=autor, usuario=usuario, matricula_confirmada=dados.matricula)
    auditoria.registrar(
        db,
        acao="USUARIO_EXCLUIDO",
        entidade="usuarios",
        entidade_id=retrato["id"],
        usuario_id=autor.id,
        descricao=(
            f"Conta de {retrato['nome_completo']} (matrícula {retrato['matricula']}) excluída. "
            "Não tinha participação na jornada."
        ),
        dados_anteriores=retrato,
        ip=ip,
    )
    db.commit()
    return Mensagem(mensagem=f"Conta de {retrato['nome_completo']} excluída.")


@router.post(
    "/{usuario_id}/codigo-ativacao",
    response_model=CodigoAtivacaoGerado,
    status_code=status.HTTP_201_CREATED,
)
def gerar_codigo_ativacao(
    usuario_id: int,
    db: SessaoDB,
    autor: UsuarioSuperadmin,
    ip: IpCliente,
) -> CodigoAtivacaoGerado:
    """Recuperação de acesso assistida.

    Para quem já tem senha: invalida a senha atual e encerra as sessões, sem
    que ninguém veja a senha anterior (seção 4). O participante volta pelo
    "Iniciar minha jornada" e a senha volta a ser o início do CPF; contas de
    gestão usam o código e criam uma senha própria.
    """
    usuario = servico.obter_ou_404(db, usuario_id)

    if not usuario.ativo:
        raise Conflito("Desbloqueie o acesso antes de gerar um código.")
    if usuario.id == autor.id:
        raise Conflito("Use \"Alterar senha\" em Meu Perfil para trocar a sua senha.")

    recuperacao = usuario.conta_ativada
    codigo, registro = servico.gerar_codigo(db, usuario, autor)

    if recuperacao:
        usuario.senha_hash = None
        usuario.senha_definida_em = None
        usuario.tentativas_login = 0
        usuario.bloqueado_ate = None
        revogar_todas(db, usuario.id)

    auditoria.registrar(
        db,
        acao="CODIGO_ATIVACAO_GERADO" if not recuperacao else "ACESSO_RECUPERADO",
        entidade="usuarios",
        entidade_id=usuario.id,
        usuario_id=autor.id,
        descricao=(
            "Recuperação de acesso assistida: senha anterior invalidada."
            if recuperacao
            else "Código de primeiro acesso gerado."
        ),
        ip=ip,
    )
    db.commit()

    if usuario.perfil is PerfilUsuario.COLABORADOR:
        return CodigoAtivacaoGerado(
            matricula=usuario.matricula,
            nome_completo=usuario.nome_completo,
            codigo=codigo,
            expira_em=registro.expira_em,
            exige_codigo=False,
            aviso=(
                "O participante não precisa de código: ele entra em \"Iniciar minha "
                "jornada\", confirma os dados e a senha volta a ser os 5 primeiros "
                "dígitos do CPF."
            ),
        )
    return CodigoAtivacaoGerado(
        matricula=usuario.matricula,
        nome_completo=usuario.nome_completo,
        codigo=codigo,
        expira_em=registro.expira_em,
    )
