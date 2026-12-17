---
title: "Deploy and publish agent to Gemini Enterprise"
type: runbook
status: active
owner_role: "Release engineer"
skill: ".agents/skills/deploy-agent/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Deploy and publish agent to Gemini Enterprise

## 1. Outcome

The agent package is built, deployed as a Vertex AI Reasoning Engine in `europe-west1` (`ssg-prj-agents-dev` or `ssg-prj-agents-prod`), registered in the target Gemini Enterprise application, and authorized for named corporate users via individual Cloud Identity user bindings (`user:<email>`) per ADR-014 without manual console intervention.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `environment` | `dev` or `prod` | Deployment target environment |
| `slot` | `live` or `staging` | Agent publishing slot in Gemini Enterprise |
| `listing_users` | `["bernhard.kuehn@sgb-smit.group", "diana.zaruba@sgb-smit.group"]` | Named `@sgb-smit.group` corporate users in `agent.yaml` per ADR-014 (no group principals) |

Required access: Contributor role on `sgb-dp-agents` repository, Pipeline Execution permissions on `sgb-dp-agents`, and Approver permissions on Azure DevOps Environment `agentic-apps-prod` (four-eyes principle planned to be enforced with `requesterCannotBeApprover: true` pending final confirmation). Local execution uses developer Application Default Credentials (ADC) for dry-run simulation.

## 3. Steps

> [!IMPORTANT]
> **Production Promotion is Strictly Manual (No Auto-Deploy on Merge)**:
> Merging a feature Pull Request into `main` automatically triggers deployment to the **Development** environment (`ssg-prj-agents-dev`) only.
> Merging to `main` **NEVER** auto-deploys to Production (`ssg-prj-agents-prod`).
> Promoting an agent to production is strictly an intentional, manual operation triggered via the Azure DevOps UI ("Run pipeline") against branch `main`, followed by mandatory four-eyes approval at the `agentic-apps-prod` environment gate.

1. Verify local package integrity and dry-run deployment commands:

   ```bash
   uv run python tasks.py check <agent_name>
   uv run python tasks.py deploy <agent_name> --dry-run
   uv run python tasks.py publish <agent_name> --dry-run
   ```

   Expected result: All static checks pass and dry-run outputs validate Cloud Run / Reasoning Engine parameters.

2. Trigger automated development deployment via Azure DevOps:
   - Merge the approved feature Pull Request into `main`.
   - The CI/CD pipeline `pipelines/agent-delivery.yml` runs static analysis, executes `tasks.py eval <agent_name>`, builds the container, and deploys to `ssg-prj-agents-dev`.

   Expected result: Pipeline stage `DeployAgent` (dev) completes with green status, registers the agent in `gemini-enterprise-app-dev_1789459096736`, and prints the Reasoning Engine ID.

3. Promote agent to Production:
   - In Azure DevOps, navigate to **Pipelines** > **Pipelines** > select **sgb-dp-agents**.
   - Click **Run pipeline** (top right) to open the execution dialog.
   - Configure the pipeline parameters exactly as shown in the Azure DevOps dialog:
     - **Branch / Pipeline version**: Select `main`. *(Never deploy unmerged feature branches to production; only validated code on `main` is promoted).*
     - **Agent folder under agents/ (empty = the one agent this branch changed)**: Enter the agent folder name, e.g. `<agent_name>` (`sgb_contract_agent` or `sgb_order_confirmation_agent`). If left empty, the pipeline will auto-detect the agent only if the latest commit on `main` changed exactly one agent folder.
     - **Environment: dev = Agent Engine in ssg-prj-agents-dev + the DEV Gemini Enterprise app; prod needs approval**: Select **`prod`** from the dropdown.
     - **Engine slot from agent.yaml**: Select **`live`** (the default).
     - **Action: deploy, rollback (point back at rollbackEngine), or retire (delete listing, engine, and state)**: Select **`deploy`** (the default).
     - **Engine ID to serve again (rollback only; none = unused)**: Keep **`none`** (default; unused for deployments).
     - **Engine ID to delete (retire only; none = from engine state)**: Keep **`none`** (default; unused for deployments).
   - Click **Run**.
   - Pipeline execution and gatekeeper approval flow:
     - **Stage 1 (`CheckAndTest`)**: Executes skills check, layout check, manifest validation, environment isolation check, eval gates, telemetry checks, and unit tests.
     - **Stage 2 (`DeployAgent`)**: Targets Azure DevOps environment `agentic-apps-prod`. The pipeline automatically pauses with status: **"1 check needs review"**.
     - An authorized approver (e.g. Lead Architect or Release Gatekeeper; `requesterCannotBeApprover: true` prevents self-approval, planned for prod) reviews the deployment diff and approves the gate in the Azure DevOps UI.
     - Once approved, the job applies per-agent Terraform (`agents/<agent_name>/infra/environments/prod.tfvars` — provisioning any per-agent `google_storage_bucket` resource with **no** manual `engine_id` required), containerizes and deploys the Reasoning Engine to `ssg-prj-agents-prod` in `europe-west1`, persists the live engine ID to GCS state, automatically grants the engine's per-engine `principal://` identity `roles/storage.objectCreator` and `roles/storage.objectViewer` by default (or allowlisted `storage.roles` configured in `agent.yaml`, e.g., `roles/storage.objectUser` for versioned mutable state stores) when `infra/*.tf` declares `google_storage_bucket` and `output_bucket` / `GCS_BUCKET` are configured (`AB#56075`), grants `roles/iam.serviceAccountTokenCreator` when `GCS_REPORT_SIGNER_SA` is set in `deploy/<env>.env` (`AB#56960`), registers in Agent Registry, publishes to production Gemini Enterprise app `gemini-enterprise-app-prod`, binds `listing_users`, verifies output bucket and signer IAM bindings alongside registry/listing checks, and runs smoke verification.

   Expected result: Pipeline stage `DeployAgent` (prod) finishes with green status on the **first deploy** (no follow-up PR or second pipeline run to record `engine_id` for output bucket access), deploying to `ssg-prj-agents-prod` and registering in `gemini-enterprise-app-prod`.

## 4. Verification

- Verify the Reasoning Engine resource exists and is active:

  ```bash
  gcloud ai reasoning-engines list \
    --project="ssg-prj-agents-prod" \
    --region="europe-west1" \
    --filter="displayName:<agent_name>"
  ```

- Confirm the agent is registered and accessible in Gemini Enterprise:
  Log into Gemini Enterprise console (`https://gemini.google.com/`) with an authorized `@sgb-smit.group` account and verify the agent is listed and responds to benchmark test prompts.

- Verify output bucket & signer IAM (for agents whose `infra/*.tf` declares `google_storage_bucket` with `output_bucket` / `GCS_BUCKET` configured): `agent_deploy.py verify` confirms the active engine's `principal://` identity holds its expected `storage.roles` (`roles/storage.objectCreator` + `roles/storage.objectViewer` by default, or allowlisted `storage.roles` in `agent.yaml`) on `gs://<output_bucket>` and `roles/iam.serviceAccountTokenCreator` on `GCS_REPORT_SIGNER_SA` when set. Re-running the pipeline produces zero Terraform or IAM drift.

- Headless End-to-End Verification:
  Run the automated verification script to validate Gemini Enterprise gateway binding, per-engine IAM (`principal://`), and MCP reachability:
  ```bash
  ./infra/scripts/verify_ge_prod_app_gateway.sh --env prod
  ./infra/scripts/verify_ge_prod_app_gateway.sh --env dev
  ```

## 5. Rollback

1. In case of unexpected production failure, trigger emergency rollback via Azure DevOps:
   - In Azure DevOps, navigate to **Pipelines** > **Pipelines** > **sgb-dp-agents** > click **Run pipeline**.
   - Configure rollback parameters:
     - **Branch**: `main`.
     - **Agent folder under agents/**: `<agent_name>`.
     - **Environment**: `prod`.
     - **Action**: `rollback`.
     - **Engine ID to serve again (rollback only; none = unused)**: Enter the previous known-good Reasoning Engine ID (`<previous_engine_id>`).
   - Click **Run** and approve the `agentic-apps-prod` environment gate. This safely repoints the Gemini Enterprise listing and Agent Registry back to the previous Reasoning Engine without redeploying code, and re-asserts per-engine runtime, configured output bucket (`storage.roles`), and optional `GCS_REPORT_SIGNER_SA` (`roles/iam.serviceAccountTokenCreator`) IAM bindings for the restored engine. For `action: retire`, `agent_deploy.py retire` cleanly revokes the retired engine's output bucket and signer IAM bindings prior to `terraform destroy`.
   - Alternatively, for local simulation or emergency CLI rollback by an authorized platform administrator:

   ```bash
   uv run python tasks.py rollback <agent_name> --env=prod
   ```

## 6. Used by

- Playbooks: [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md), [Model armor guardrail breach response](../04-playbooks/model-armor-guardrail-breach-response.md)
- Architecture: [Declarative agent lifecycle](../01-agent-architecture/declarative-lifecycle.md), [Authentication and tokens](../01-agent-architecture/authentication-and-tokens.md)
