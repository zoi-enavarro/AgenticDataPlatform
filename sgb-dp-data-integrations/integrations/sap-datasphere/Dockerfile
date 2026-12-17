FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 10001 appuser && \
    useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash appuser

COPY pyproject.toml README.md ./
COPY config ./config
COPY src ./src

RUN pip install --upgrade pip && \
    pip install . && \
    chown -R appuser:appuser /app

USER appuser

ENTRYPOINT ["sap-datasphere-ingest"]
CMD ["sync-catalog", "--discover-live-schema", "--config", "/app/config/sap_datasphere_tables.yaml"]
