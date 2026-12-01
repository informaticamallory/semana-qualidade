#!/bin/sh
# Aplica as migracoes antes de subir a API.
#
# O Alembic e idempotente: se o banco ja estiver na ultima revisao, nada muda.
# Falhar aqui e proposital - subir a API com o schema desatualizado seria pior.
set -e

echo "[entrypoint] Aplicando migracoes..."
alembic upgrade head

echo "[entrypoint] Iniciando a aplicacao..."
exec "$@"
