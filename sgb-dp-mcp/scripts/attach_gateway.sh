#!/usr/bin/env bash
# Attach (or detach) the central Agent Gateway on a reasoning engine.
#
# There is no agents-cli command and no Terraform resource for this - it is a
# REST PATCH on the engine's spec.deploymentSpec.agentGatewayConfig.
#
# Agent Gateway egress operates via Private Service Connect (PSC) endpoint
# 240.0.0.2:443 backing Google's Secure Web Proxy (SWP). SWP enforces exact
# FQDN matching (no wildcards) against the Agent Registry (Google Support
# Case #75737669 resolution). Ensure all required REST/gRPC endpoints and
# MCP Cloud Run hostnames are declared before attaching.
#
# IMPORTANT: re-run attach after ANY change to the egress allowlist. The
# secure web gateway does NOT watch Agent Registry live; it only picks up new
# destinations when agentGatewayConfig is re-applied.
#
# Usage:
#   scripts/attach_gateway.sh <engine-resource-path> <gateway-resource-name>
#   scripts/attach_gateway.sh <engine-resource-path> --detach
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS_REPO_ROOT="${AGENTS_REPO_ROOT:-$REPO_ROOT/../ssg-prj-agents}"
export CLOUDSDK_CONFIG="${CLOUDSDK_CONFIG:-$AGENTS_REPO_ROOT/agents/sgb_contract_agent/.gcloud_config}"

ENGINE="${1:?usage: attach_gateway.sh <engine-resource-path> <gateway-resource-name|--detach>}"
GATEWAY="${2:?usage: attach_gateway.sh <engine-resource-path> <gateway-resource-name|--detach>}"

REGION=$(echo "$ENGINE" | sed -n 's#.*/locations/\([^/]*\)/.*#\1#p')
if [ -z "$REGION" ]; then echo "FAIL: cannot parse region from '$ENGINE'" >&2; exit 1; fi

if [ "$GATEWAY" = "--detach" ]; then
  BODY='{"spec":{"deploymentSpec":{"agentGatewayConfig":{}}}}'
  echo "Detaching gateway from $ENGINE"
else
  # Shape verified live 2026-09-21: the gateway reference sits under
  # agentToAnywhereConfig for AGENT_TO_ANYWHERE gateways, NOT flat on
  # agentGatewayConfig. A flat body silently no-ops.
  BODY="{\"spec\":{\"deploymentSpec\":{\"agentGatewayConfig\":{\"agentToAnywhereConfig\":{\"agentGateway\":\"${GATEWAY}\"}}}}}"
  echo "Attaching $GATEWAY to $ENGINE"
fi

TOKEN=$(gcloud auth print-access-token)
curl -s -X PATCH \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "https://${REGION}-aiplatform.googleapis.com/v1beta1/${ENGINE}?updateMask=spec.deploymentSpec.agentGatewayConfig" \
  -d "$BODY" > /tmp/attach_gateway_resp.json

# Read the engine back rather than trusting the PATCH response.
sleep 5
ACTUAL=$(curl -s -H "Authorization: Bearer $TOKEN" \
  "https://${REGION}-aiplatform.googleapis.com/v1beta1/${ENGINE}" \
  | python3 -c "
import json,sys
d=json.load(sys.stdin)
cfg=d.get('spec',{}).get('deploymentSpec',{}).get('agentGatewayConfig',{})
# Tolerate both the nested AGENT_TO_ANYWHERE shape and a flat one.
print(cfg.get('agentToAnywhereConfig',{}).get('agentGateway','') or cfg.get('agentGateway',''))
")

if [ "$GATEWAY" = "--detach" ]; then
  if [ -n "$ACTUAL" ]; then echo "FAIL: still attached to '$ACTUAL'" >&2; exit 1; fi
  echo "PASS: gateway detached."
else
  if [ "${ACTUAL##*/}" != "${GATEWAY##*/}" ]; then
    echo "FAIL: engine reports gateway '$ACTUAL', expected '${GATEWAY##*/}'" >&2
    cat /tmp/attach_gateway_resp.json >&2
    exit 1
  fi
  echo "PASS: engine attached to $ACTUAL"
  echo "NOTE: wait 60-90s for SWP route compilation, then smoke-test the agent."
  echo "      Check Cloud Logging (networkservices.googleapis.com/Gateway) if needed."
fi
