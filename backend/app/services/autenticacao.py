"""Login, bloqueio por tentativas e ciclo de vida dos refresh tokens."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.erros import ExcessoDeTentativas, NaoAutenticado
from app.core.seguranca import (
    conferir_hash_opaco,
    gerar_hash_senha,
    gerar_refresh_token,
    hash_opaco,
    precisa_rehash,
    verificar_senha,
)
from app.core.tempo import agora_utc, garantir_utc, para_local
from app.models.usuario import SessaoRefresh, Usuario
from app.services.usuarios import buscar_por_matricula

# Mensagem unica para matricula inexistente, senha errada e conta inativa:
# nao revela quais matriculas existem.
_CREDENCIAIS_INVALIDAS = "Matrícula ou senha incorretos."

# Tolerância para reapresentação do refresh token logo após a rotação.
# Curta o bastante para não abrir janela útil a um atacante, longa o bastante
# para cobrir repetições do próprio cliente.
JANELA_REUSO_SEGUNDOS = 20


def _esta_bloqueado(usuario: Usuario) -> bool:
    return usuario.bloqueado_ate is not None and garantir_utc(usuario.bloqueado_ate) > agora_utc()


def autenticar(db: Session, matricula: str, senha: str) -> Usuario:
    """Valida credenciais e aplica bloqueio progressivo (secao 25)."""
    usuario = buscar_por_matricula(db, matricula)

    if usuario is None:
        # Sem usuario nao ha o que bloquear; o custo do hash tambem nao se
        # paga aqui. A mensagem e a mesma do caso de senha errada.
        raise NaoAutenticado(_CREDENCIAIS_INVALIDAS)

    if _esta_bloqueado(usuario):
        minuto = para_local(usuario.bloqueado_ate).strftime("%H:%M")
        raise ExcessoDeTentativas(
            f"Muitas tentativas. Tente novamente após as {minuto}."
        )

    if not usuario.conta_ativada:
        raise NaoAutenticado(
            "Esta conta ainda não foi ativada. Use a opção 'Iniciar minha jornada' "
            "com o código de ativação recebido."
        )

    if not verificar_senha(senha, usuario.senha_hash):
        usuario.tentativas_login += 1
        if usuario.tentativas_login >= settings.login_max_tentativas:
            usuario.bloqueado_ate = agora_utc() + timedelta(minutes=settings.login_bloqueio_minutos)
            usuario.tentativas_login = 0
            db.commit()
            raise ExcessoDeTentativas(
                f"Conta bloqueada por {settings.login_bloqueio_minutos} minutos "
                "após várias tentativas incorretas."
            )
        db.commit()
        raise NaoAutenticado(_CREDENCIAIS_INVALIDAS)

    if not usuario.ativo:
        raise NaoAutenticado("Esta conta está inativa. Procure o gestor da qualidade.")

    # Login bem-sucedido
    usuario.tentativas_login = 0
    usuario.bloqueado_ate = None
    usuario.ultimo_acesso_em = agora_utc()
    if precisa_rehash(usuario.senha_hash or ""):
        usuario.senha_hash = gerar_hash_senha(senha)
    return usuario


# --------------------------------------------------------------------------
# Refresh tokens
# --------------------------------------------------------------------------
def criar_sessao(
    db: Session,
    usuario: Usuario,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> str:
    """Cria uma sessao de refresh e devolve o token em claro."""
    token = gerar_refresh_token()
    agora = agora_utc()
    sessao = SessaoRefresh(
        usuario_id=usuario.id,
        token_hash=hash_opaco(token),
        expira_em=agora + timedelta(days=settings.refresh_token_expire_days),
        user_agent=(user_agent or "")[:255] or None,
        ip=(ip or "")[:64] or None,
        criado_em=agora,
    )
    db.add(sessao)
    db.flush()
    return token


def rotacionar_sessao(
    db: Session,
    token: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> tuple[Usuario, str]:
    """Troca um refresh token por um novo, invalidando o anterior.

    Reapresentar um token já revogado normalmente indica roubo, e aí todas as
    sessões do usuário caem. A exceção é a reapresentação logo após a rotação,
    dentro de ``JANELA_REUSO_SEGUNDOS``, com a sucessora ainda viva: isso é
    repetição benigna do próprio cliente — uma retransmissão de rede ou duas
    chamadas concorrentes — e derrubar a sessão nesse caso seria punir o
    usuário por um detalhe de implementação do navegador.
    """
    sessao = db.scalar(select(SessaoRefresh).where(SessaoRefresh.token_hash == hash_opaco(token)))
    if sessao is None:
        raise NaoAutenticado()

    agora = agora_utc()

    if sessao.revogado_em is not None:
        sucessora = (
            db.get(SessaoRefresh, sessao.substituido_por_id)
            if sessao.substituido_por_id is not None
            else None
        )
        segundos_desde_revogacao = (agora - garantir_utc(sessao.revogado_em)).total_seconds()
        repeticao_benigna = (
            sucessora is not None
            and sucessora.revogado_em is None
            and segundos_desde_revogacao <= JANELA_REUSO_SEGUNDOS
        )
        if not repeticao_benigna:
            revogar_todas(db, sessao.usuario_id)
            db.commit()
            raise NaoAutenticado("Sessão invalidada por segurança. Faça login novamente.")

    if garantir_utc(sessao.expira_em) < agora:
        sessao.revogado_em = agora
        db.commit()
        raise NaoAutenticado()

    usuario = db.get(Usuario, sessao.usuario_id)
    if usuario is None or not usuario.ativo:
        raise NaoAutenticado()

    novo_token = criar_sessao(db, usuario, user_agent=user_agent, ip=ip)
    nova_sessao = db.scalar(
        select(SessaoRefresh).where(SessaoRefresh.token_hash == hash_opaco(novo_token))
    )
    sessao.revogado_em = agora
    sessao.substituido_por_id = nova_sessao.id if nova_sessao else None
    usuario.ultimo_acesso_em = agora
    return usuario, novo_token


def revogar(db: Session, token: str) -> None:
    sessao = db.scalar(select(SessaoRefresh).where(SessaoRefresh.token_hash == hash_opaco(token)))
    if sessao is not None and sessao.revogado_em is None:
        sessao.revogado_em = agora_utc()


def revogar_todas(db: Session, usuario_id: int) -> int:
    """Revoga todas as sessoes ativas. Usado no logout global e na troca de senha."""
    agora = agora_utc()
    sessoes = db.scalars(
        select(SessaoRefresh).where(
            SessaoRefresh.usuario_id == usuario_id,
            SessaoRefresh.revogado_em.is_(None),
        )
    ).all()
    for sessao in sessoes:
        sessao.revogado_em = agora
    return len(sessoes)


def conferir_token_bruto(token: str, hash_armazenado: str) -> bool:
    return conferir_hash_opaco(token, hash_armazenado)
