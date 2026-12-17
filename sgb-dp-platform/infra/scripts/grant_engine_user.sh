#!/usr/bin/env bash
# =============================================================================
# Grant roles/discoveryengine.agentspaceUser on ONE Gemini Enterprise app
# (Discovery Engine engine) to a Cloud Identity group (AB#54784).
#
# Why a script: the pinned google-beta provider has no engine IAM resource, and
# engines.setIamPolicy replaces the whole policy. This does a read-modify-write
# with the current etag, keeps every existing binding, and is idempotent.
#
# Usage:
#   grant_engine_user.sh <engine_id> <group_email>            # dry run, prints the new policy
#   grant_engine_user.sh <engine_id> <group_email> --apply    # writes it
#   grant_engine_user.sh <engine_id> <group_email> --check    # exit 0 if the group holds the role, 1 if not
#
# --check changes nothing. Run it after every deploy or engine recreation:
# a missing prod grant silently removes access for all prod users.
#
# Requires: gcloud (authenticated as a principal with roles/discoveryengine.agentspaceAdmin), curl, jq.
# =============================================================================
set -Eeuo pipefail

for tool in gcloud curl jq; do
  command -v "${tool}" >/dev/null 2>&1 || { echo "ERROR: ${tool} is required but not on PATH." >&2; exit 1; }
done

PROJECT_ID="${PROJECT_ID:-ssg-prj-agent-apps-prod}"
LOCATION="eu"
ENDPOINT="https://eu-discoveryengine.googleapis.com/v1"
ROLE="roles/discoveryengine.agentspaceUser"

usage() {
  cat >&2 <<'USAGE'
Usage:
  grant_engine_user.sh <engine_id> <group_email>            # dry run, prints the new policy
  grant_engine_user.sh <engine_id> <group_email> --apply    # writes it
  grant_engine_user.sh <engine_id> <group_email> --check    # exit 0 if the group holds the role, 1 if not
USAGE
}

if [[ $# -lt 2 || $# -gt 3 ]]; then
  usage
  exit 2
fi

ENGINE_ID="$1"
GROUP_EMAIL="$2"
APPLY="${3:-}"

if [[ ! "${ENGINE_ID}" =~ ^[a-zA-Z0-9_-]+$ ]]; then
  echo "ERROR: ${ENGINE_ID} is not a plain engine ID (letters, digits, '_' and '-' only; no resource path)." >&2
  exit 2
fi
if [[ ! "${GROUP_EMAIL}" =~ ^grp-sgb-[a-z0-9-]+@sgb-smit\.group$ ]]; then
  echo "ERROR: ${GROUP_EMAIL} is not a grp-sgb-*@sgb-smit.group group (no individual grants)." >&2
  exit 2
fi
if [[ -n "${APPLY}" && "${APPLY}" != "--apply" && "${APPLY}" != "--check" ]]; then
  echo "ERROR: unknown option ${APPLY}" >&2
  exit 2
fi

MEMBER="group:${GROUP_EMAIL}"
BASE="${ENDPOINT}/projects/${PROJECT_ID}/locations/${LOCATION}/collections/default_collection/engines/${ENGINE_ID}"
TOKEN="$(gcloud auth print-access-token 2>/dev/null)" || TOKEN=""
if [[ -z "${TOKEN// /}" ]]; then
  echo "ERROR: no usable gcloud access token. Run gcloud auth login first." >&2
  exit 1
fi
# Keep the token out of the process arguments (visible via ps): pass the header from a private file.
umask 077
AUTH_HEADER_FILE="$(mktemp)"
trap 'rm -f "${AUTH_HEADER_FILE}"' EXIT
printf 'Authorization: Bearer %s\n' "${TOKEN}" >"${AUTH_HEADER_FILE}"
unset TOKEN
CURL=(curl --fail-with-body --silent --show-error -H "@${AUTH_HEADER_FILE}" -H "x-goog-user-project: ${PROJECT_ID}" -H "Content-Type: application/json")

# Request policy version 3 so conditional bindings are returned and written back intact.
CURRENT="$("${CURL[@]}" -X GET "${BASE}:getIamPolicy?options.requestedPolicyVersion=3")"

if [[ "${APPLY}" == "--check" ]]; then
  if jq -e --arg role "${ROLE}" --arg member "${MEMBER}" \
    '[.bindings[]? | select(.role == $role and .condition == null) | .members[]?] | index($member) != null' <<<"${CURRENT}" >/dev/null; then
    echo "OK: ${MEMBER} holds ${ROLE} on ${ENGINE_ID}." >&2
    exit 0
  fi
  echo "MISSING: ${MEMBER} does not hold ${ROLE} on ${ENGINE_ID}. Run this script with --apply." >&2
  exit 1
fi

echo "Current policy of ${ENGINE_ID}:" >&2
jq . <<<"${CURRENT}" >&2

if jq -e --arg role "${ROLE}" --arg member "${MEMBER}" \
  '[.bindings[]? | select(.role == $role and .condition == null) | .members[]?] | index($member) != null' <<<"${CURRENT}" >/dev/null; then
  echo "${MEMBER} already holds ${ROLE} on ${ENGINE_ID}; nothing to do." >&2
  exit 0
fi

# Keep every existing binding, add the member to the role's unconditional binding (or create it).
UPDATED="$(jq --arg role "${ROLE}" --arg member "${MEMBER}" '
  .version = 3
  | .bindings = (.bindings // [])
  | if any(.bindings[]; .role == $role and .condition == null)
    then .bindings |= map(if .role == $role and .condition == null then .members += [$member] else . end)
    else .bindings += [{role: $role, members: [$member]}]
    end' <<<"${CURRENT}")"

echo "Policy after adding ${MEMBER}:" >&2
jq . <<<"${UPDATED}" >&2

if [[ "${APPLY}" != "--apply" ]]; then
  echo "Dry run only. Re-run with --apply to write this policy." >&2
  exit 0
fi

RESPONSE="$("${CURL[@]}" -X POST "${BASE}:setIamPolicy" -d "$(jq '{policy: .}' <<<"${UPDATED}")")"
jq . <<<"${RESPONSE}" || echo "${RESPONSE}"
echo "Done. Permission changes can take a few minutes to propagate." >&2
