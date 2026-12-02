"""Dependencias compartilhadas: sessao, usuario autenticado e permissoes.

Toda autorizacao acontece aqui, no servidor. O frontend esconde botoes por
conveniencia, mas nunca e a fonte de verdade (secao 25).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.erros import NaoAutenticado, SemPermissao
from app.core.seguranca import decodificar_token
from app.db.session import get_db
from app.models.enums import PerfilUsuario
from app.models.usuario import Usuario

esquema_bearer = HTTPBearer(auto_error=False, description="Token de acesso JWT")

SessaoDB = Annotated[Session, Depends(get_db)]


def ip_do_cliente(request: Request) -> str | None:
    """IP de origem, considerando proxy reverso (Easypanel/Traefik)."""
    encaminhado = request.headers.get("x-forwarded-for")
    if encaminhado:
        return encaminhado.split(",")[0].strip()[:64]
    return request.client.host if request.client else None


# Cabeçalho que o frontend manda enquanto o Gestor da Qualidade está no modo
# colaborador. Não dá permissão nenhuma sozinho: só vale para o perfil SGQ.
CABECALHO_MODO = "x-modo-jornada"
MODO_COLABORADOR = "colaborador"


def usuario_atual(
    request: Request,
    db: SessaoDB,
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(esquema_bearer)],
) -> Usuario:
    if credenciais is None:
        raise NaoAutenticado("Autenticação necessária.")

    payload = decodificar_token(credenciais.credentials, "access")
    if payload is None:
        raise NaoAutenticado()

    try:
        usuario_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise NaoAutenticado() from exc

    usuario = db.get(Usuario, usuario_id)
    if usuario is None or not usuario.ativo or not usuario.conta_ativada:
        raise NaoAutenticado()

    # O perfil vem sempre do banco, nunca do token: um rebaixamento de
    # privilegio tem efeito imediato, sem esperar o token expirar.
    usuario.modo_colaborador = (
        usuario.pode_modo_colaborador
        and request.headers.get(CABECALHO_MODO, "").strip().lower() == MODO_COLABORADOR
    )
    return usuario


UsuarioAtual = Annotated[Usuario, Depends(usuario_atual)]


def exigir_superadmin(usuario: UsuarioAtual) -> Usuario:
    """Usuários, perfis, bloqueios, histórico e configurações gerais."""
    if usuario.perfil is not PerfilUsuario.ADMIN:
        raise SemPermissao("Esta área é exclusiva do Superadmin.")
    return usuario


# Nome antigo, mantido para as rotas de configuração (setores, turnos).
exigir_admin = exigir_superadmin


def exigir_gestao(usuario: UsuarioAtual) -> Usuario:
    """Superadmin ou Gestor da Qualidade: administração das campanhas."""
    if usuario.perfil not in (PerfilUsuario.ADMIN, PerfilUsuario.SGQ):
        raise SemPermissao("Esta área é exclusiva da gestão da qualidade.")
    return usuario


def exigir_participante(db: SessaoDB, usuario: UsuarioAtual) -> Usuario:
    """Só o participante faz a jornada, envia respostas e sugestões e pontua.

    Perfis de gestão acompanham pela área de gestão; aqui eles são recusados
    mesmo que tenham sobrado inscrições antigas no banco.

    Duas exceções:

    * O Gestor da Qualidade no modo colaborador joga a campanha real, para ter
      o próprio passaporte. Ele é inscrito na primeira vez que entra; ranking,
      indicadores e relatórios continuam contando só o perfil participante.
    * A campanha de teste aberta: nela a gestão joga para ensaiar. As rotas da
      jornada descobrem a campanha por ``campanhas.campanha_do_participante``,
      que fora do modo colaborador devolve à gestão só a de teste.
    """
    if usuario.modo_colaborador:
        from app.services.campanhas import inscrever_gestor_nas_publicadas

        if inscrever_gestor_nas_publicadas(db, usuario):
            db.commit()
        return usuario
    if usuario.administrativo:
        from app.services.campanhas import campanha_de_teste_aberta

        if campanha_de_teste_aberta(db) is not None:
            return usuario
    if not usuario.participa:
        raise SemPermissao(
            "Perfis de gestão acompanham a jornada, mas não participam: não "
            "respondem desafios, não pontuam e não aparecem no ranking."
        )
    return usuario


UsuarioSuperadmin = Annotated[Usuario, Depends(exigir_superadmin)]
UsuarioAdmin = UsuarioSuperadmin
UsuarioGestao = Annotated[Usuario, Depends(exigir_gestao)]
UsuarioParticipante = Annotated[Usuario, Depends(exigir_participante)]
IpCliente = Annotated[str | None, Depends(ip_do_cliente)]
