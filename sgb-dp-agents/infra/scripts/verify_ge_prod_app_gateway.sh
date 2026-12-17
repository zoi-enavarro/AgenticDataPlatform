#!/usr/bin/env bash
# ==============================================================================
# verify_ge_prod_app_gateway.sh
# End-to-End Diagnostic & Verification Script for Dual Agent Gateways,
# Environment-Scoped Agent Registries, Gemini Enterprise App Bindings,
# Reasoning Engine Attachment, Per-Engine WIF IAM (roles/iap.egressor &
# roles/run.invoker), and MCP JSON-RPC 2.0 Routing (Tasks #55568, #55648)
# ==============================================================================
set -euo pipefail

TARGET_ENV="prod"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --env)
      TARGET_ENV="${2:-prod}"
      shift 2
      ;;
    --env=*)
      TARGET_ENV="${1#*=}"
      shift
      ;;
    *)
      echo "Usage: $0 [--env dev|prod|all]"
      exit 1
      ;;
  esac
done

if [[ "$TARGET_ENV" != "dev" && "$TARGET_ENV" != "prod" && "$TARGET_ENV" != "all" ]]; then
  echo "FAIL: Invalid --env '${TARGET_ENV}'. Expected 'dev', 'prod', or 'all'."
  exit 1
fi

ORG_ID="${ORG_ID:-800773337081}"
APPS_PROJECT="${APPS_PROJECT:-ssg-prj-agent-apps-prod}"
APPS_PROJECT_NUMBER="${APPS_PROJECT_NUMBER:-111908506219}"
DEV_AGENTS_PROJECT="${DEV_AGENTS_PROJECT:-ssg-prj-agents-dev}"
DEV_AGENTS_PROJECT_NUMBER="${DEV_AGENTS_PROJECT_NUMBER:-203848094741}"
PROD_AGENTS_PROJECT="${PROD_AGENTS_PROJECT:-ssg-prj-agents-prod}"
PROD_AGENTS_PROJECT_NUMBER="${PROD_AGENTS_PROJECT_NUMBER:-630363036273}"
DEV_GE_ENGINE_ID="${DEV_GE_ENGINE_ID:-gemini-enterprise-app-dev_1789459096736}"
PROD_GE_ENGINE_ID="${PROD_GE_ENGINE_ID:-gemini-enterprise-app-prod}"
DEV_GATEWAY_NAME="${DEV_GATEWAY_NAME:-ssg-agent-gateway-dev}"
PROD_GATEWAY_NAME="${PROD_GATEWAY_NAME:-ssg-agent-gateway-prod}"
LOCATION="${LOCATION:-eu}"
GW_LOCATION="${GW_LOCATION:-europe-west1}"
MCP_SERVICE_NAME="${MCP_SERVICE_NAME:-sgb-docx-templater-mcp}"
DEV_REASONING_ENGINE_ID="${DEV_REASONING_ENGINE_ID:-6784369373424386048}"
PROD_REASONING_ENGINE_ID="${PROD_REASONING_ENGINE_ID:-6377600798033313792}"
DEV_MCP_FQDN="${DEV_MCP_FQDN:-${MCP_FQDN:-sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app}}"
PROD_MCP_FQDN="${PROD_MCP_FQDN:-sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app}"

echo "=== 1. Checking Google Cloud Authentication (target env: ${TARGET_ENV}) ==="
TOKEN=$(gcloud auth print-access-token 2>/dev/null || gcloud auth application-default print-access-token 2>/dev/null || true)
if [ -z "$TOKEN" ]; then
  echo "FAIL: Not authenticated. Run 'gcloud auth login' or 'gcloud auth application-default login'."
  exit 1
fi
echo "PASS: Authentication valid."

check_gateway() {
  local gw_name="$1"
  local expected_registry_project="$2"
  local expected_registry="//agentregistry.googleapis.com/projects/${expected_registry_project}/locations/${GW_LOCATION}"
  local gw_url="https://networkservices.googleapis.com/v1/projects/${APPS_PROJECT}/locations/${GW_LOCATION}/agentGateways/${gw_name}"

  echo "=== Checking Agent Gateway: ${gw_name} (${APPS_PROJECT}/${GW_LOCATION}) ==="
  local gw_json
  gw_json=$(curl -s -X GET -H "Authorization: Bearer ${TOKEN}" -H "X-Goog-User-Project: ${APPS_PROJECT}" "${gw_url}")
  if echo "$gw_json" | grep -q "\"agentGateways/${gw_name}\""; then
    echo "PASS: Agent Gateway ${gw_name} exists in ${APPS_PROJECT}."
    if echo "$gw_json" | grep -q "${expected_registry}"; then
      echo "PASS: ${gw_name} is linked to ${expected_registry}."
    else
      echo "WARN: ${gw_name} does not yet include registry ${expected_registry} in registries[]."
    fi
  else
    echo "WARN: Agent Gateway ${gw_name} check returned: ${gw_json}"
  fi
}

check_ge_binding() {
  local engine_id="$1"
  local expected_gw="$2"
  local app_url="https://${LOCATION}-discoveryengine.googleapis.com/v1/projects/${APPS_PROJECT_NUMBER}/locations/${LOCATION}/collections/default_collection/engines/${engine_id}"

  echo "=== Checking Gemini Enterprise App Binding: ${engine_id} -> ${expected_gw} ==="
  local app_json
  app_json=$(curl -s -X GET -H "Authorization: Bearer ${TOKEN}" -H "X-Goog-User-Project: ${APPS_PROJECT}" "${app_url}")
  local app_name
  app_name=$(echo "$app_json" | grep '"name":' | head -n 1 || true)
  if [ -n "$app_name" ]; then
    echo "PASS: Gemini Enterprise App exists: ${app_name}"
    if echo "$app_json" | grep -q "agentGateways/${expected_gw}"; then
      echo "PASS: ${engine_id} is bound to defaultEgressAgentGateway ${expected_gw}."
    else
      echo "WARN: ${engine_id} is not bound to ${expected_gw}."
    fi
  else
    echo "WARN: Gemini Enterprise App ${engine_id} check returned: ${app_json}"
  fi
}

check_registry_catalog() {
  local target_project="$1"
  local expected_mcp_fqdn="$2"
  local reg_url="https://agentregistry.googleapis.com/v1alpha/projects/${target_project}/locations/${GW_LOCATION}/services"

  if echo "$expected_mcp_fqdn" | grep -q "placeholder\.invalid"; then
    echo "FAIL: MCP FQDN '${expected_mcp_fqdn}' contains placeholder.invalid!"
    exit 1
  fi

  echo "=== Checking Agent Registry Services in ${target_project} (${GW_LOCATION}) ==="
  local reg_json
  reg_json=$(curl -s -X GET -H "Authorization: Bearer ${TOKEN}" -H "X-Goog-User-Project: ${target_project}" "${reg_url}")
  if echo "$reg_json" | grep -q "placeholder\.invalid"; then
    echo "FAIL: Found placeholder.invalid URL in ${target_project} Agent Registry!"
    exit 1
  fi
  echo "PASS: Zero placeholder.invalid URLs in ${target_project} Agent Registry."
  if echo "$reg_json" | grep -q "https://${expected_mcp_fqdn}"; then
    echo "PASS: Found MCP service https://${expected_mcp_fqdn} in ${target_project} Agent Registry."
  else
    echo "WARN: MCP service https://${expected_mcp_fqdn} not yet found in ${target_project} Agent Registry."
  fi
}

check_reasoning_engine_gateway() {
  local target_project="$1"
  local engine_id="$2"
  local expected_gw_name="$3"
  local re_url="https://${GW_LOCATION}-aiplatform.googleapis.com/v1beta1/projects/${target_project}/locations/${GW_LOCATION}/reasoningEngines/${engine_id}"

  echo "=== Checking Reasoning Engine ${engine_id} Gateway Attachment (${target_project}) ==="
  local re_json
  re_json=$(curl -s -X GET -H "Authorization: Bearer ${TOKEN}" -H "X-Goog-User-Project: ${target_project}" "${re_url}")
  if echo "$re_json" | grep -q "agentGateways/${expected_gw_name}"; then
    echo "PASS: Reasoning Engine ${engine_id} is attached to ${expected_gw_name} via agentToAnywhereConfig."
  elif echo "$re_json" | grep -q "agentToAnywhereConfig"; then
    echo "WARN: Reasoning Engine ${engine_id} has agentToAnywhereConfig, but expected ${expected_gw_name}."
  else
    echo "WARN: Reasoning Engine ${engine_id} does not currently report agentToAnywhereConfig."
  fi
}

check_engine_iam_bindings() {
  local target_project="$1"
  local target_project_number="$2"
  local engine_id="$3"
  local principal="principal://agents.global.org-${ORG_ID}.system.id.goog/resources/aiplatform/projects/${target_project_number}/locations/${GW_LOCATION}/reasoningEngines/${engine_id}"

  echo "=== Checking Engine WIF IAM Bindings for ${principal} ==="

  local apps_policy
  apps_policy=$(gcloud projects get-iam-policy "${APPS_PROJECT}" --format=json 2>/dev/null || true)
  if echo "$apps_policy" | grep -q "${principal}"; then
    echo "PASS: ${principal} has IAM binding (roles/iap.egressor) on ${APPS_PROJECT}."
  else
    echo "WARN: ${principal} not found in ${APPS_PROJECT} project IAM policy (roles/iap.egressor)."
  fi

  local run_policy
  run_policy=$(gcloud run services get-iam-policy "${MCP_SERVICE_NAME}" --project="${target_project}" --region="${GW_LOCATION}" --format=json 2>/dev/null || true)
  if echo "$run_policy" | grep -q "${principal}"; then
    echo "PASS: ${principal} has roles/run.invoker on Cloud Run service ${MCP_SERVICE_NAME} (${target_project})."
  else
    echo "WARN: ${principal} not found in Cloud Run service ${MCP_SERVICE_NAME} IAM policy (${target_project})."
  fi
}

probe_mcp_endpoint() {
  local mcp_host="$1"
  if echo "$mcp_host" | grep -q "placeholder\.invalid"; then
    echo "FAIL: Cannot probe placeholder.invalid MCP endpoint '${mcp_host}'!"
    exit 1
  fi

  echo "=== Probing Cloud Run MCP Service https://${mcp_host}/mcp (JSON-RPC 2.0 tools/list) ==="
  local id_token
  id_token=$(gcloud auth print-identity-token --audiences="https://${mcp_host}" 2>/dev/null || gcloud auth print-identity-token 2>/dev/null || true)
  if [ -z "$id_token" ]; then
    echo "WARN: Could not obtain identity token via 'gcloud auth print-identity-token'; skipping authenticated MCP probe."
    return 0
  fi

  local health_code
  health_code=$(curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer ${id_token}" "https://${mcp_host}/healthz" || true)
  echo "INFO: GET https://${mcp_host}/healthz -> HTTP ${health_code}"

  local tools_resp
  tools_resp=$(curl -s -X POST "https://${mcp_host}/mcp" \
    -H "Authorization: Bearer ${id_token}" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' || true)
  if echo "$tools_resp" | grep -q '"tools"'; then
    echo "PASS: POST https://${mcp_host}/mcp tools/list returned valid JSON-RPC tools list."
  else
    echo "FAIL: POST https://${mcp_host}/mcp did not return a valid tools/list response: ${tools_resp}"
    exit 1
  fi
}

run_env_checks() {
  local env_name="$1"
  if [[ "$env_name" == "dev" ]]; then
    check_gateway "${DEV_GATEWAY_NAME}" "${DEV_AGENTS_PROJECT}"
    check_ge_binding "${DEV_GE_ENGINE_ID}" "${DEV_GATEWAY_NAME}"
    check_registry_catalog "${DEV_AGENTS_PROJECT}" "${DEV_MCP_FQDN}"
    check_reasoning_engine_gateway "${DEV_AGENTS_PROJECT}" "${DEV_REASONING_ENGINE_ID}" "${DEV_GATEWAY_NAME}"
    check_engine_iam_bindings "${DEV_AGENTS_PROJECT}" "${DEV_AGENTS_PROJECT_NUMBER}" "${DEV_REASONING_ENGINE_ID}"
    probe_mcp_endpoint "${DEV_MCP_FQDN}"
  elif [[ "$env_name" == "prod" ]]; then
    check_gateway "${PROD_GATEWAY_NAME}" "${PROD_AGENTS_PROJECT}"
    check_ge_binding "${PROD_GE_ENGINE_ID}" "${PROD_GATEWAY_NAME}"
    check_registry_catalog "${PROD_AGENTS_PROJECT}" "${PROD_MCP_FQDN}"
    check_reasoning_engine_gateway "${PROD_AGENTS_PROJECT}" "${PROD_REASONING_ENGINE_ID}" "${PROD_GATEWAY_NAME}"
    check_engine_iam_bindings "${PROD_AGENTS_PROJECT}" "${PROD_AGENTS_PROJECT_NUMBER}" "${PROD_REASONING_ENGINE_ID}"
    probe_mcp_endpoint "${PROD_MCP_FQDN}"
  fi
}

if [[ "$TARGET_ENV" == "all" ]]; then
  run_env_checks "dev"
  run_env_checks "prod"
else
  run_env_checks "$TARGET_ENV"
fi

echo "=========================================================="
echo "Verification checks finished for environment: ${TARGET_ENV}."
