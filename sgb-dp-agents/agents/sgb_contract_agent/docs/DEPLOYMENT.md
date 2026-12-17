# Deploying the SGB legal contract review agent (External MCP variant)

Deployment and Gemini Enterprise registration for `sgb_contract_agent` run
through the Azure DevOps pipeline `sgb-dp-agents`
([`../../../.azuredevops/azure-pipelines.yml`](../../../.azuredevops/azure-pipelines.yml);
pipeline implementation in `sgb-dp-pipeline-templates`). Local `Makefile`
deployment targets are retired.

The DOCX MCP server is **not** in this repo: it lives in the **sgb-dp-mcp**
repo at `mcp/sgb-docx-templater-mcp/` and is deployed from there as the Cloud
Run service `sgb-docx-templater-mcp`.

Engine slots are declared in [`../agent.yaml`](../agent.yaml):
- `environments.dev.live`: primary dev engine in `ssg-prj-agents-dev`
- `environments.dev.canary`: protected legacy engine `6784369373424386048` (`protected: true`, `gateway_attached: true`)
- `environments.prod.live`: production engine in `ssg-prj-agents-prod`

## Prerequisites

- Local quality gates run from the repo root via `uv run tasks.py check sgb_contract_agent`
  and `uv run tasks.py eval sgb_contract_agent`.
- `gcloud` authenticated against `ssg-prj-agents-dev` only for read-only inspection
  or running `scripts/test_agent_runtime.py`.
- A checkout of `sgb-dp-mcp` if testing `sgb-docx-templater-mcp` locally.

## 1. Infrastructure (Terraform)

Per-agent infrastructure is managed in [`../infra/`](../infra/) and applied by
the `sgb-dp-agents` pipeline before runtime deployment. The Agent Gateway stays
**detached** for `dev.live` and `prod.live` per ADR-022 (see
[`../../../docs/01-agent-architecture/detached-gateway-posture.md`](../../../docs/01-agent-architecture/detached-gateway-posture.md)).
Do **not** `terraform apply` `deployment/terraform/` from this branch: that
historical directory managed the legacy gateway engine.

## 2. Pipeline Deployment & Registration

1. **MCP service (`sgb-dp-mcp` repo).** `sgb-docx-templater-mcp` is deployed via
   the `sgb-dp-mcp` CI/CD pipeline (`europe-west1`, `--no-allow-unauthenticated`).
   `agents/sgb_contract_agent/infra/main.tf` grants `roles/run.invoker` on the
   Cloud Run service to the `gcp-sa-discoveryengine` and `gcp-sa-aiplatform-re`
   service agents.
2. **Agent runtime & Gemini Enterprise (`sgb-dp-agents` pipeline).**
   - Open a Pull Request into `develop` to validate gates and deploy to **dev**
     (`deploy/dev.env`).
   - Promote via PR from `develop` to `main` (manual prod approval gate) to
     deploy to **prod** (`deploy/prod.env`).
   - The pipeline reads [`../agent.yaml`](../agent.yaml), configures Memory Bank
     and Vertex AI telemetry/FinOps env vars, deploys to Agent Engine, syncs
     Agent Registry, and updates Gemini Enterprise `listing_users`.

## Live acceptance test (manual — run this after every deploy)

Do not skip straight to Gemini Enterprise. Test in two steps so a failure
in one can never be confused with the other:

### Step 1 — Agent Runtime Playground

Immediately after the pipeline's `Deploy` stage completes:

- Open the engine in the Google Cloud console's Vertex AI → Agent Engine →
  your agent → **Test** tab (the Playground), or run
  `uv run python scripts/test_agent_runtime.py` (engine from
  `deployment_metadata.json`, or `REASONING_ENGINE=<resource path>`).
- Run one full Stage-1 contract-review turn (upload a test contract PDF,
  provide BU/Law) and confirm the `generate_review_reports` turn reaches
  `sgb-docx-templater-mcp` and a real `.docx` comes back.
- **If this fails**, the bug is in the MCP wiring or auth (`DOCX_MCP_URL` in
  the baked `.env`, `_GoogleIdTokenAuth`, or the `run.invoker` grant) — it has
  nothing to do with Gemini Enterprise yet. An "Error: could not reach the
  DOCX report service" result means connection/auth to the MCP, not GCS.
  Check the MCP's Cloud Run request logs for 401/403s.

### Step 2 — Gemini Enterprise Agent Gallery

Only after Step 1 passes:

- Ensure the test user's individual `@sgb-smit.group` email is listed in
  `environments.<env>.<slot>.listing_users` in [`../agent.yaml`](../agent.yaml)
  (per ADR-014, named individual users only — no groups).
- Sign in to Gemini Enterprise as that test account, find the agent in the
  **Agent Gallery**, and run the same Stage-1 turn through the real GE UI.
- Confirm (a) the account can open/invoke the agent at all (validates the
  `listing_users` gate), and (b) the MCP-backed turn still succeeds when
  routed through GE (validates that GE's routing doesn't change the
  identity the agent runs as, or break the Step-1-proven MCP auth).
- **If Step 1 passed but Step 2 fails**, the bug is specifically in GE
  registration/routing (`agent.yaml` slot config, pipeline `publish`, or the
  `listing_users` entry) — Step 1 already proved the MCP auth works.
