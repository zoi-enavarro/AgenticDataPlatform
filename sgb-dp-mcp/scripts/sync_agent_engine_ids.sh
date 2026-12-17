#!/usr/bin/env bash
# Bridge agents-cli (ssg-prj-agents repo) -> Terraform (this repo).
#
# agents-cli deploy creates the reasoning engine and records it in
# <agents-repo>/agents/<agent>/deployment_metadata.json. Terraform needs the
# numeric engine ID to build the principal:// identity for roles/iap.egressor,
# but cannot discover it - and the two now live in separate repositories.
#
# Only agents deployed to agent_runtime are included: agent_engine-target
# agents (i.e. production) are deliberately NOT gateway-governed.
#
# Run after every `agents-cli deploy`, then re-apply the platform root.
#
# Override the agents repo location with:
#   AGENTS_REPO_ROOT=/path/to/ssg-prj-agents scripts/sync_agent_engine_ids.sh
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS_REPO_ROOT="${AGENTS_REPO_ROOT:-$REPO_ROOT/../ssg-prj-agents}"

if [ ! -d "$AGENTS_REPO_ROOT/agents" ]; then
  echo "FAIL: no agents/ directory at '$AGENTS_REPO_ROOT'." >&2
  echo "Clone ssg-prj-agents as a sibling of this repo, or set AGENTS_REPO_ROOT." >&2
  exit 1
fi

OUT="$REPO_ROOT/infra/terraform/platform/agent-gateway/agents.auto.tfvars.json"

python3 - "$AGENTS_REPO_ROOT" "$OUT" <<'PY'
import json, pathlib, sys

agents_root = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])

engine_ids = {}
for meta_path in sorted((agents_root / "agents").glob("*/deployment_metadata.json")):
    agent_key = meta_path.parent.name
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"SKIP {agent_key}: unreadable deployment_metadata.json ({exc})", file=sys.stderr)
        continue

    target = meta.get("deployment_target")
    if target != "agent_runtime":
        print(f"SKIP {agent_key}: deployment_target={target!r}, not gateway-governed")
        continue

    runtime_id = meta.get("remote_agent_runtime_id", "")
    engine_id = runtime_id.rsplit("/", 1)[-1] if runtime_id else ""
    if not engine_id.isdigit():
        print(f"SKIP {agent_key}: no numeric engine id in {runtime_id!r}", file=sys.stderr)
        continue

    engine_ids[agent_key] = engine_id
    print(f"OK   {agent_key}: {engine_id}")

out.write_text(json.dumps({"agent_engine_ids": engine_ids}, indent=2) + "\n", encoding="utf-8")
print(f"\nWrote {out} with {len(engine_ids)} agent(s).")
PY
