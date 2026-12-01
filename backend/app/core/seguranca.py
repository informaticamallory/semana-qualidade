"""Hash de senhas, codigos de ativacao e emissao/validacao de tokens JWT."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import settings
from app.core.tempo import agora_utc

_hasher = PasswordHasher()

ALGORITMO_JWT = "HS256"
# "cadastro" é a ficha curta entre a conferência dos dados do RH e a criação
# da senha: prova que a primeira tela foi vencida, sem repetir o CPF.
TipoToken = Literal["access", "refresh", "cadastro"]

# Alfabeto sem caracteres ambiguos (0/O, 1/I/L) para codigos ditados por telefone.
_ALFABETO_CODIGO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# --------------------------------------------------------------------------
# Senhas
# --------------------------------------------------------------------------
def gerar_hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, hash_armazenado: str | None) -> bool:
    """Compara senha com o hash. Retorna False em vez de levantar excecao."""
    if not hash_armazenado:
        return False
    try:
        return _hasher.verify(hash_armazenado, senha)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def precisa_rehash(hash_armazenado: str) -> bool:
    try:
        return _hasher.check_needs_rehash(hash_armazenado)
    except (InvalidHashError, ValueError):
        return True


def validar_forca_senha(senha: str) -> list[str]:
    """Retorna a lista de problemas encontrados. Lista vazia = senha aceita."""
    problemas: list[str] = []
    if len(senha) < 8:
        problemas.append("A senha deve ter pelo menos 8 caracteres.")
    if len(senha) > 128:
        problemas.append("A senha deve ter no máximo 128 caracteres.")
    if not any(c.isalpha() for c in senha):
        problemas.append("A senha deve conter pelo menos uma letra.")
    if not any(c.isdigit() for c in senha):
        problemas.append("A senha deve conter pelo menos um número.")
    return problemas


# --------------------------------------------------------------------------
# Codigos de ativacao e tokens opacos
# --------------------------------------------------------------------------
def gerar_codigo_ativacao(tamanho: int = 8) -> str:
    """Gera um codigo legivel. O valor em claro so existe neste retorno."""
    bruto = "".join(secrets.choice(_ALFABETO_CODIGO) for _ in range(tamanho))
    return f"{bruto[: tamanho // 2]}-{bruto[tamanho // 2 :]}"


def normalizar_codigo(codigo: str) -> str:
    return codigo.strip().upper().replace(" ", "")


def hash_opaco(valor: str) -> str:
    """SHA-256 com chave da aplicacao, para codigos e refresh tokens.

    Usado em segredos de alta entropia, onde Argon2 seria custo sem ganho.
    """
    return hmac.new(settings.secret_key.encode(), valor.encode(), hashlib.sha256).hexdigest()


def conferir_hash_opaco(valor: str, hash_armazenado: str) -> bool:
    return hmac.compare_digest(hash_opaco(valor), hash_armazenado)


def gerar_refresh_token() -> str:
    return secrets.token_urlsafe(48)


# --------------------------------------------------------------------------
# JWT
# --------------------------------------------------------------------------
def criar_access_token(usuario_id: int, perfil: str, expira_em_minutos: int | None = None) -> str:
    agora = agora_utc()
    minutos = expira_em_minutos or settings.access_token_expire_minutes
    payload: dict[str, Any] = {
        "sub": str(usuario_id),
        "perfil": perfil,
        "tipo": "access",
        "iat": int(agora.timestamp()),
        "exp": int((agora + timedelta(minutes=minutos)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITMO_JWT)


def decodificar_token(token: str, tipo_esperado: TipoToken = "access") -> dict[str, Any] | None:
    """Decodifica e valida o token. Retorna None se invalido ou expirado."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITMO_JWT])
    except jwt.PyJWTError:
        return None
    if payload.get("tipo") != tipo_esperado:
        return None
    return payload


def criar_ficha_cadastro(matricula: str) -> str:
    """Ficha assinada e curta: a matrícula cujos dados do RH já conferiram."""
    agora = agora_utc()
    payload: dict[str, Any] = {
        "sub": matricula,
        "tipo": "cadastro",
        "iat": int(agora.timestamp()),
        "exp": int((agora + timedelta(minutes=settings.ficha_cadastro_minutos)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITMO_JWT)


def ler_ficha_cadastro(ficha: str) -> str | None:
    """Matrícula da ficha, ou None se ela for inválida, alterada ou vencida."""
    payload = decodificar_token(ficha, "cadastro")
    if payload is None:
        return None
    matricula = payload.get("sub")
    return matricula if isinstance(matricula, str) and matricula else None


# --------------------------------------------------------------------------
# Código de conferência da base do RH
# --------------------------------------------------------------------------
def _material_conferencia(chave: str, data_nascimento: str, cpf_inicio: str) -> str:
    """HMAC da data e do início do CPF com a chave do .env.

    A combinação tem pouca variedade (alguns bilhões de valores). Sem a chave,
    quem tiver só o banco não consegue nem começar a testar combinações; com
    o Argon2 por cima, mesmo com a chave cada tentativa sai cara.
    """
    mensagem = f"{data_nascimento}|{cpf_inicio}".encode()
    return hmac.new(chave.encode(), mensagem, hashlib.sha256).hexdigest()


def gerar_verificador(chave: str, data_nascimento: str, cpf_inicio: str) -> str:
    return _hasher.hash(_material_conferencia(chave, data_nascimento, cpf_inicio))


def conferir_verificador(
    chave: str, data_nascimento: str, cpf_inicio: str, verificador: str | None
) -> bool:
    """Confere sem levantar exceção. Sem verificador, gasta o mesmo tempo.

    Gastar o mesmo tempo evita que a demora da resposta revele se a
    matrícula existe na base.
    """
    material = _material_conferencia(chave, data_nascimento, cpf_inicio)
    try:
        return _hasher.verify(verificador or _VERIFICADOR_FICTICIO, material) and bool(
            verificador
        )
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


# Hash de valor aleatório, só para igualar o tempo de quem não está na base.
_VERIFICADOR_FICTICIO = _hasher.hash(secrets.token_hex(16))
