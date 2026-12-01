"""Configuracao da aplicacao, lida exclusivamente de variaveis de ambiente."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

SECRET_KEY_PADRAO = "desenvolvimento-nao-use-em-producao"
TAMANHO_MINIMO_SECRET_KEY = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Aplicacao ---------------------------------------------------------
    app_name: str = "Jornada da Qualidade"
    app_env: str = "development"
    timezone: str = "America/Sao_Paulo"

    # --- Banco -------------------------------------------------------------
    database_url: str = "sqlite+pysqlite:///./jornada.sqlite3"

    # --- Seguranca ---------------------------------------------------------
    secret_key: str = Field(default=SECRET_KEY_PADRAO, min_length=16)
    access_token_expire_minutes: int = 20
    refresh_token_expire_days: int = 7
    codigo_ativacao_validade_dias: int = 15
    login_max_tentativas: int = 5
    login_bloqueio_minutos: int = 15

    # --- Primeiro acesso pela base do RH ------------------------------------
    # Entra no código de conferência da data de nascimento e do CPF. Fica só
    # no .env: sem ela, nem um banco vazado permite testar combinações.
    base_rh_chave: str = ""
    cadastro_max_tentativas: int = 5
    cadastro_max_tentativas_ip: int = 30
    cadastro_bloqueio_minutos: int = 15
    # Validade da ficha que liga a conferência dos dados à criação da senha.
    ficha_cadastro_minutos: int = 10

    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str = ""

    # --- CORS --------------------------------------------------------------
    # NoDecode: a variavel vem como lista separada por virgulas, nao como JSON.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # --- Armazenamento -----------------------------------------------------
    storage_dir: Path = Path("./storage")
    max_upload_mb: int = 8

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, valor: object) -> object:
        if isinstance(valor, str):
            return [item.strip() for item in valor.split(",") if item.strip()]
        return valor

    @field_validator("cookie_samesite")
    @classmethod
    def _valida_samesite(cls, valor: str) -> str:
        normalizado = valor.lower()
        if normalizado not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE deve ser lax, strict ou none")
        return normalizado

    @model_validator(mode="after")
    def _exigencias_de_producao(self) -> Settings:
        """Recusa subir em produção com configuração insegura (seção 29).

        Falhar na inicialização é proposital. Cada item abaixo é silencioso em
        funcionamento e só aparece quando já houve dano: a chave de exemplo
        permite forjar token de qualquer pessoa, o cookie sem ``Secure`` viaja
        em claro, e CORS com curinga somado a credenciais abre a API para
        qualquer site. Subir assim e descobrir depois é pior que não subir.
        """
        if not self.producao:
            return self

        problemas: list[str] = []

        if self.secret_key == SECRET_KEY_PADRAO:
            problemas.append("SECRET_KEY ainda é a de exemplo.")
        elif len(self.secret_key) < TAMANHO_MINIMO_SECRET_KEY:
            problemas.append(
                f"SECRET_KEY tem menos de {TAMANHO_MINIMO_SECRET_KEY} caracteres."
            )

        if len(self.base_rh_chave) < TAMANHO_MINIMO_SECRET_KEY:
            problemas.append(
                "BASE_RH_CHAVE vazia ou curta: o primeiro acesso pela base do RH "
                f"exige ao menos {TAMANHO_MINIMO_SECRET_KEY} caracteres."
            )

        if not self.cookie_secure:
            problemas.append("COOKIE_SECURE precisa ser true sob HTTPS.")

        if self.cookie_samesite == "none" and not self.cookie_secure:
            problemas.append("COOKIE_SAMESITE=none exige COOKIE_SECURE=true.")

        if not self.cors_origins:
            problemas.append("CORS_ORIGINS está vazio; o site não conseguiria usar a API.")
        elif any(origem.strip() == "*" for origem in self.cors_origins):
            problemas.append(
                "CORS_ORIGINS não pode ser '*' com credenciais; liste as origens."
            )

        if self.database_url.startswith("sqlite"):
            problemas.append("DATABASE_URL aponta para SQLite; use PostgreSQL.")

        if problemas:
            raise ValueError(
                "Configuração insegura para APP_ENV=production:\n- "
                + "\n- ".join(problemas)
            )
        return self

    @property
    def producao(self) -> bool:
        return self.app_env.lower() in {"production", "producao", "prod"}

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
