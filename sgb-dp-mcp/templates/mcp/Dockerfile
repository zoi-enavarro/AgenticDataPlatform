# Stage 1: Build stage
FROM python:3.12-slim AS builder

WORKDIR /build

RUN pip install --no-cache-dir --upgrade pip

COPY pyproject.toml .
# Install dependencies into /build/deps
RUN pip install --no-cache-dir --target=/build/deps .

# Stage 2: Hardened runtime container (nonroot:nonroot, uid 65532)
FROM python:3.12-slim AS runtime

WORKDIR /app

# Create unprivileged nonroot user (uid 65532)
RUN groupadd -g 65532 nonroot && \
    useradd -r -u 65532 -g nonroot -s /bin/false -d /home/nonroot -m nonroot

# Copy installed dependencies and service code
COPY --from=builder --chown=nonroot:nonroot /build/deps /usr/local/lib/python3.12/site-packages
COPY --chown=nonroot:nonroot src/ /app/src

# Set environment variables for Cloud Run
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8080

EXPOSE 8080

# Enforce non-root execution
USER nonroot:nonroot

# Run FastMCP server in streamable HTTP mode for Cloud Run
CMD ["python", "src/{{name}}/server.py", "dev", "--host", "0.0.0.0", "--port", "8080"]
