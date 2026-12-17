#!/usr/bin/env bash
# ==============================================================================
# bind_gateway_to_ge_engine.sh
# Assigns an Agent Gateway directly to a Gemini Enterprise App (Discovery Engine)
# ==============================================================================
set -euo pipefail

APPS_PROJECT_NUMBER="${1:-111908506219}"
GE_LOCATION="${2:-eu}"
GE_ENGINE_ID="${3:-gemini-enterprise-app-prod}"
GATEWAY_RESOURCE_NAME="${4:-projects/ssg-prj-agent-apps-prod/locations/europe-west1/agentGateways/ssg-agent-gateway-prod}"

echo "=========================================================="
echo "Assigning Agent Gateway to Gemini Enterprise Engine"
echo "  Apps Project Number  : ${APPS_PROJECT_NUMBER}"
echo "  Location             : ${GE_LOCATION}"
echo "  Engine ID            : ${GE_ENGINE_ID}"
echo "  Gateway Resource Name: ${GATEWAY_RESOURCE_NAME}"
echo "=========================================================="

TOKEN=$(gcloud auth print-access-token 2>/dev/null || gcloud auth application-default print-access-token 2>/dev/null)
if [ -z "$TOKEN" ]; then
  echo "ERROR: Failed to retrieve Google Cloud access token."
  exit 1
fi

ENDPOINT="https://${GE_LOCATION}-discoveryengine.googleapis.com/v1/projects/${APPS_PROJECT_NUMBER}/locations/${GE_LOCATION}/collections/default_collection/engines/${GE_ENGINE_ID}?updateMask=agentGatewaySetting.defaultEgressAgentGateway.name"

RESPONSE=$(curl -s -w "\n%{http_code}" -X PATCH \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: ssg-prj-agent-apps-prod" \
  -d '{
    "agentGatewaySetting": {
      "defaultEgressAgentGateway": {
        "name": "'"${GATEWAY_RESOURCE_NAME}"'"
      }
    }
  }' \
  "${ENDPOINT}")

HTTP_BODY=$(echo "$RESPONSE" | sed '$d')
HTTP_STATUS=$(echo "$RESPONSE" | tail -n 1)

if [[ "$HTTP_STATUS" =~ ^20[0-9]$ ]]; then
  echo "SUCCESS: Gateway assigned successfully (HTTP $HTTP_STATUS)."
  echo "$HTTP_BODY" | grep -A 4 "agentGatewaySetting" || echo "$HTTP_BODY"
else
  echo "ERROR: Failed to assign gateway (HTTP $HTTP_STATUS)."
  echo "$HTTP_BODY"
  exit 1
fi
