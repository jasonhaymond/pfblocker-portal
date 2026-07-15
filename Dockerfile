FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-client ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md VERSION ./
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts
RUN chmod +x ./scripts/container-entrypoint.sh ./scripts/doctor.py
RUN python -m pip install --upgrade pip \
    && python -m pip install .

RUN groupadd --system portal \
    && useradd --system --gid portal --home-dir /app portal \
    && mkdir -p /data \
    && chown -R portal:portal /app /data

USER portal
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health/live', timeout=3)" || exit 1

CMD ["./scripts/container-entrypoint.sh"]
