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


def usuario_atual(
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

    A exceção é a campanha de teste aberta: nela a gestão joga para ensaiar.
    As rotas da jornada descobrem a campanha por
    ``campanhas.campanha_do_participante``, que para a gestão só devolve a de
    teste — a campanha real continua fechada para ela.
    """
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
