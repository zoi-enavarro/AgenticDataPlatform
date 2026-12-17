# Container for Agent Runtime, built by `agents-cli deploy` (tasks.py deploy).
# The build context is the staging folder tasks.py prepares: this agent plus a
# copy of the shared libs/ it depends on. Adapted from agents-cli 1.9.0.
FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.9.28

WORKDIR /code

COPY ./pyproject.toml ./uv.lock ./
COPY ./libs ./libs
COPY ./sgb_order_confirmation_agent ./sgb_order_confirmation_agent

RUN uv sync --frozen --no-dev

ARG AGENT_VERSION=0.0.0
ENV AGENT_VERSION=${AGENT_VERSION}

# Trust the Agent Gateway root CA passed by the platform, so egress through the
# gateway works (gateway_attached: true in agent.yaml).
# https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-gateway-runtime-deploy#configure-byoc
ARG AGENT_GATEWAY_ROOT_CERTIFICATES
RUN if [ -n "$AGENT_GATEWAY_ROOT_CERTIFICATES" ]; then \
      mkdir -p /usr/local/share/ca-certificates; \
      printf "%b" "$AGENT_GATEWAY_ROOT_CERTIFICATES" \
        | awk 'BEGIN {c=0} /BEGIN CERTIFICATE/ {c++} c > 0 { print > "/usr/local/share/ca-certificates/agw-" c ".crt" }'; \
      update-ca-certificates; \
    fi
ENV SSL_CERT_FILE=${AGENT_GATEWAY_ROOT_CERTIFICATES:+/etc/ssl/certs/ca-certificates.crt}
ENV REQUESTS_CA_BUNDLE=${AGENT_GATEWAY_ROOT_CERTIFICATES:+/etc/ssl/certs/ca-certificates.crt}
ENV GRPC_DEFAULT_SSL_ROOTS_FILE_PATH=${AGENT_GATEWAY_ROOT_CERTIFICATES:+/etc/ssl/certs/ca-certificates.crt}

EXPOSE 8080

CMD ["uv", "run", "--frozen", "--no-dev", "uvicorn", "sgb_order_confirmation_agent.fast_api_app:app", "--host", "0.0.0.0", "--port", "8080"]
