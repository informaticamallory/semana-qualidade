# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=America/Sao_Paulo

WORKDIR /app

# libpq nao e necessaria: psycopg[binary] ja traz o driver compilado.
# fonts-dejavu-core: reserva do Passaporte da Qualidade em PNG. As fontes do
# pacote SDQ26 vêm no próprio código (app/fontes); a DejaVu só entra se elas
# faltarem, e sem nenhuma o Pillow cai na fonte embutida.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl tzdata fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# As dependencias mudam menos que o codigo: camada propria para aproveitar cache.
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

# Volume persistente das imagens enviadas (fotos, desafios, logos).
RUN mkdir -p /app/storage && useradd --create-home --uid 10001 jornada \
    && chown -R jornada:jornada /app
USER jornada

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
