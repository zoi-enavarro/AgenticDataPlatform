# sgb-dp-pipeline-templates

Centralized, version-tagged Azure DevOps pipeline templates for the SGB-SMIT Agentic Data and AI Platform. This repository provides standardized CI/CD pipelines for Terraform infrastructure (`pipelines/terraform.yml`), Vertex AI Agent Engine workloads (`pipelines/agent-delivery.yml`), and Cloud Run v2 Model Context Protocol (MCP) servers (`pipelines/mcp-delivery.yml`) using keyless GCP Workload Identity Federation (WIF).

---

## 1. Repository Structure

```text
sgb-dp-pipeline-templates/
├── README.md                  # Template documentation & interface contract
├── pipelines/
│   ├── terraform.yml          # Master pipeline orchestrator for Terraform infrastructure (imported via extends)
│   ├── agent-delivery.yml     # sgb-dp-agents delivery pipeline (imported via extends, see section 8)
│   ├── mcp-delivery.yml       # sgb-dp-mcp delivery pipeline (imported via extends, see section 9)
│   └── platform-probe.yml     # Hourly prod agent and MCP check with Google Chat summary (see section 12)
├── agents/
│   ├── deploy.yml             # Deployment Job: check, eval gate, deploy, publish, verify, smoke one agent
│   ├── rollback.yml           # Deployment Job: repoint Gemini Enterprise listing to an earlier engine, verify, smoke
│   └── scripts/               # agent_deploy.py, agent_check.py, agent_manifest.py (the code the agent pipeline runs)
├── mcp/
│   ├── deploy.yml             # Deployment Job: check, build, Trivy scan, Cloud Run v2 deploy, /healthz verify, Agent Registry sync
│   ├── rollback.yml           # Deployment Job: shift 100% Cloud Run traffic to an earlier revision and verify /healthz
│   └── scripts/               # mcp_deploy.py, mcp_check.py, mcp_manifest.py (the code the MCP pipeline runs)
├── monitor/
│   └── scripts/               # platform_probe.py (the code the probe pipeline runs)
├── terraform/
│   ├── plan.yml               # Job: Terraform init, plan, show, and plan artifact staging
│   ├── apply.yml              # Deployment Job: Artifact restoration and auto-approve apply
│   └── checks.yml             # Job: terraform fmt, validate, and security checks
├── gcp/
│   ├── wif-auth.yml           # Step: ADO OIDC exchange -> GCP WIF authentication
│   └── pre-flight.yml         # Job: enable baseline APIs and ensure the Terraform state bucket
├── security/
│   ├── gitleaks.yml           # Step: Gitleaks secret scanning
│   └── checkov.yml            # Step: Checkov IaC security and compliance scanning
└── tests/
    └── test_mcp_scripts.py    # Unit tests for mcp/scripts/ and MCP pipeline templates
```

### Pipeline Orchestrators Overview

| Template | Target Workloads | Consumer Repositories & Entry Paths | Deployment Target |
| :--- | :--- | :--- | :--- |
| `pipelines/terraform.yml` | Foundational GCP infrastructure, IAM, networking, shared runtime modules (`module.mcp_service`) | `sgb-dp-platform` (`azure-pipelines.yml`), `sgb-dp-agents` (`pipelines/infra.yml`), `sgb-dp-mcp` (`pipelines/infra.yml`), `sgb-dp-data-*` | GCP Estate (`ssg-prj-*`) via Terraform |
| `pipelines/agent-delivery.yml` | Pro-Code ADK Agents, Gemini Enterprise listings, Agent Registry sync, smoke & rollback | `sgb-dp-agents` (`.azuredevops/azure-pipelines.yml`, pipeline 140) | **Vertex AI Agent Engine** (`ssg-prj-agents-dev`, `ssg-prj-agents-prod`, `europe-west1`) via `agents/scripts/agent_deploy.py` |
| `pipelines/platform-probe.yml` | Scheduled check of deployed agents and MCP servers, results to Google Chat (AB#55099) | `sgb-dp-agents` (`pipelines/platform-probe.yml`, pipeline `sgb-dp-agents-probe`) | Read only: `ssg-prj-agents-prod` as `sa-ado-probe-prod`, deploys nothing |
| `pipelines/mcp-delivery.yml` | Containerized FastMCP tool servers (digest rollout, `/healthz` smoke, revision rollback) | `sgb-dp-mcp` (`.azuredevops/azure-pipelines.yml`, pipeline 147) | **Cloud Run v2 Services** (`ssg-prj-agents-dev`, `ssg-prj-agents-prod`, `europe-west1`) created by `pipelines/infra.yml` (`module.mcp_service`) |

> **Note**: Cloud Run Jobs are reserved strictly for batch data extraction in `sgb-dp-data-integrations` and are never used for Agent or MCP server workloads.

---

## 2. Architecture & Pipeline Stages (`pipelines/terraform.yml`)

This framework enforces a staged deployment lifecycle. Validation and
security scans run first, so malformed or insecure code never reaches GCP.
Pre-flight then ensures the target projects and state buckets are ready.
Pull requests preview their impact; merges to main deploy to Development,
generate a fresh Production plan, and pause at an Azure DevOps Environment
Approval Gate before applying to Production.

```text
[ Any build          ]  ──► Stage 0: Checks
                               └── fmt, validate, gitleaks, checkov

[ Pull Request       ]  ──► Stage 2: PR_Validation
                               └── Dev & Prod Plan Preview
                               (Pre_Flight is skipped: PRs never mutate GCP)

[ Code Merged to main]  ──► Stage 1: Pre_Flight
                               └── Enable APIs & ensure state buckets (dev + prod)
                                    │
                                    ▼
                             Stage 3: Deploy_Dev
                               ├── Dev Plan (publishes tfplan artifact)
                               └── Dev Apply (Sequential execution via dependsOn)
                                    │
                                    ▼
                             Stage 4: Plan_Prod
                               └── Prod Plan (Generates fresh plan against Prod state)
                                    │
                                    ▼
                             Stage 5: Apply_Prod
                               └── ADO Environment Gate (Manual Approval)
                                    │ (Upon Approval)
                                    ▼
                                   Prod Apply
```

> **Pre-flight and pull requests.** `Pre_Flight` enables APIs and creates the
> Terraform state bucket, so it is deliberately skipped for pull requests —
> unmerged code must not mutate GCP. A **brand-new project must therefore be
> bootstrapped by one `main` build** (or manually) before pull request plans
> can reach its state bucket.

> **Plan artifacts.** Only `tfplan` and `.terraform.lock.hcl` are published
> between the plan and apply jobs. The provider cache is intentionally not
> shipped: the apply job runs `terraform init` regardless, and the lockfile
> guarantees identical provider versions.

> **Checkov is enforcing.** Findings fail the build. Waive a specific finding
> with an inline `# checkov:skip=CKV_ID:reason` comment on the resource, or
> repository-wide via `checkovSkipChecks`. `checkovSoftFail: true` downgrades
> all findings to warnings and should only be a temporary exception.

### Stage Overview

| Stage Name | Trigger / Condition | Description | Dependencies |
| :---- | :---- | :---- | :---- |
| **PR\_Validation** | Pull Requests to main | Runs formatting, validation, secret scanning (gitleaks), security scanning (checkov), and generates a non-destructive Dev plan preview. | None |
| **Deploy\_Dev** | Merges to main | Plans and applies infrastructure changes to the Development environment. | dependsOn: \[\] (Starts immediately on merge) |
| **Plan\_Prod** | Merges to main | Generates a fresh execution plan against live Production state *after* Dev apply completes. | dependsOn: Deploy\_Dev |
| **Apply\_Prod** | Merges to main | Pauses for manual sign-off on the ADO prod Environment, then executes terraform apply. | dependsOn: Plan\_Prod |

## 3. Quickstart: Onboarding a New Infrastructure Repository

To use `pipelines/terraform.yml` in an infrastructure or application repository, create an entry pipeline (for example `azure-pipelines.yml` in pure infra repos, or `pipelines/infra.yml` in `sgb-dp-agents` and `sgb-dp-mcp` where `.azuredevops/azure-pipelines.yml` is the workload delivery pipeline) using the `extends` pattern.

### `pipelines/infra.yml` / `.azuredevops/azure-pipelines.yml` Example

```yml
# Pull Request validation on main is configured via Azure DevOps Branch Policies -> Build Validation
# (Azure Repos ignores YAML `pr:` blocks).
trigger:
  branches:
    include:
      - main
  paths:
    include:
      - infra/**
      - pipelines/infra.yml

resources:
  repositories:
    - repository: templates
      type: git
      name: SGBSMIT Agentic Data and AI Platform/sgb-dp-pipeline-templates
      ref: refs/tags/v1.1.0

extends:
  template: pipelines/terraform.yml@templates
  parameters:
    appName: 'sgb-dp-agents'                       # Used to isolate state files (e.g. sgb-dp-agents-dev)
    workingDirectory: '$(System.DefaultWorkingDirectory)/infra'
    enableDev: true
    devGcpProjectId: 'ssg-prj-agents-dev'
    devGcsBucket: 'ssg-tf-state-agents-dev'
    devVariableGroup: 'vg-gcp-agents-dev'
    devAdoEnvironment: 'agentic-apps-dev'          # Optional: defaults to 'platform-infra-dev'
    prodGcpProjectId: 'ssg-prj-agents-prod'
    prodGcsBucket: 'ssg-tf-state-agents-prod'
    prodVariableGroup: 'vg-gcp-agents-prod'
    prodAdoEnvironment: 'agentic-apps-prod'        # Optional: defaults to 'platform-infra-prod'
```

## 4. Parameter Reference

### `pipelines/terraform.yml` Parameters

| Parameter | Type | Default | Description |
| :---- | :---- | :---- | :---- |
| appName | string | **Required** | The logical name of your project/service. Used to derive GCS backend state prefixes (\${appName}-dev, \${appName}-prod). |
| enableDev | boolean | `true` | Set to `false` for production-only repositories (e.g. `sgb-dp-platform`). |
| devGcpProjectId | string | **Required** | Target GCP Project ID for Development. |
| prodGcpProjectId | string | **Required** | Target GCP Project ID for Production. |
| devGcsBucket | string | **Required** | GCS Bucket name storing Development Terraform state. |
| prodGcsBucket | string | **Required** | GCS Bucket name storing Production Terraform state. |
| workingDirectory | string | '\$(System.DefaultWorkingDirectory)/infra' | Relative path to the folder containing Terraform code and .tfvars. |
| devVariableGroup | string | Empty when `enableDev` is false; otherwise required | Workload-specific ADO Library Variable Group containing development WIF configuration. |
| prodVariableGroup | string | **Required** | Workload-specific ADO Library Variable Group containing production WIF configuration. |
| devAdoEnvironment | string | `'platform-infra-dev'` | Azure DevOps Environment targeted by `Deploy_Dev` (`terraform/apply.yml`). Override to `'agentic-apps-dev'` for agent/MCP app-level infrastructure. |
| prodAdoEnvironment | string | `'platform-infra-prod'` | Azure DevOps Environment targeted by `Apply_Prod` (`terraform/apply.yml`). Override to `'agentic-apps-prod'` for agent/MCP app-level infrastructure. |
| checkovSoftFail | boolean | `false` | When `true`, Checkov findings are reported as warnings instead of failing the build. Intended as a temporary, documented exception only. |
| checkovSkipChecks | string | `''` | Comma-separated Checkov check IDs to skip repository-wide (e.g. `CKV_GCP_81,CKV_SECRET_6`). Prefer inline `# checkov:skip=ID:reason` comments where possible. |
| useDevelopBranch | boolean | `false` | Set to `true` on dual-environment workload repos adopting the `working branch -> develop -> main` flow (`ADR-023`): working-branch pushes run `Checks` only, `PR -> develop` plans `dev`, `develop` merges auto-deploy `dev`, `PR -> main` plans `prod`, and `main` merges run `Plan_Prod -> Apply_Prod` without re-deploying `dev`. |
| devBranch | string | `'develop'` | Integration branch mapped to the `dev` environment when `useDevelopBranch: true` (also passed to `antigravity-pr-review.yml`). |
| devReviewMode | string | `'advisory'` | Automated PR review enforcement mode for PRs targeting `devBranch` (`off`, `advisory`, or `mandatory`). See Section 11. |
| prodReviewMode | string | `'mandatory'` | Automated PR review enforcement mode for PRs targeting `main` / non-dev branches (`off`, `advisory`, or `mandatory`). See Section 11. |

## 5. Security & Authentication Model

### Passwordless OIDC & Workload Identity Federation (WIF)

This repository uses short-lived tokens instead of permanent GCP Service Account key files:

> 1. `gcp/wif-auth.yml` requests an OIDC JWT token from Azure DevOps using `System.AccessToken` and `System.OidcRequestUri`.  
> 2. The pipeline exchanges this token with GCP Workload Identity Federation for temporary GCP credentials stored in `/tmp/gcp_wif_credentials.json`.  
> 3. Terraform, `gcloud`, and agent/MCP delivery scripts consume these short-lived credentials via `GOOGLE_APPLICATION_CREDENTIALS`.

### Job-Scoped Variable Groups

To prevent credential leaks across workloads and environments, each consumer explicitly passes its workload-specific variable groups. Development groups are attached only to development jobs, and production groups are attached only to production jobs. Each group contains `GCP_WIF_PROVIDER` and `GCP_SERVICE_ACCOUNT` (hosted in `ssg-prj-shared-services`):

| Variable Group | Target Environment | Impersonated WIF Service Account |
| :--- | :--- | :--- |
| `vg-gcp-platform-prod` | Platform Core (`ssg-prj-shared-services` / `ssg-prj-agent-apps-prod`) | `sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-agents-dev` | Agent Dev (`ssg-prj-agents-dev`) | `sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-agents-prod` | Agent Prod (`ssg-prj-agents-prod`) | `sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-mcp-dev` | MCP Dev (`ssg-prj-agents-dev`) | `sa-ado-mcp-dev@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-mcp-prod` | MCP Prod (`ssg-prj-agents-prod`) | `sa-ado-mcp-prod@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-data-dev` | Data Dev (`ssg-prj-data-dev`) | `sa-ado-data-dev@ssg-prj-shared-services.iam.gserviceaccount.com` |
| `vg-gcp-data-prod` | Data Prod (`ssg-prj-data-prod`) | `sa-ado-data-prod@ssg-prj-shared-services.iam.gserviceaccount.com` |

## 6. Prerequisites & One-Time Setup

### 1. Azure DevOps Library Variable Groups

Create the workload-specific Variable Groups required by each repository in **Pipelines** --> **Library**. Every group must contain:

* **GCP_WIF_PROVIDER**: `projects/<SHARED_SERVICES_PROJECT_NUMBER>/locations/global/workloadIdentityPools/<POOL>/providers/<PROVIDER>`
* **GCP_SERVICE_ACCOUNT**: `<workload-service-account>@ssg-prj-shared-services.iam.gserviceaccount.com`

> **Secret Manager Source of Truth (`AB#55648`, `AB#55698`)**: The canonical feedback pseudonymisation salt (`sgb-agent-feedback-salt` in `ssg-prj-agents-dev` and `ssg-prj-agents-prod`, ADR-011; duplicate `SGB_FEEDBACK_SALT` secret deleted per `AB#55698`) and the Gemini Enterprise OAuth client (`ge-oauth-client` in `ssg-prj-agent-apps-prod`, ADR-016) are read directly from GCP Secret Manager by `agent_deploy.py preflight` before evaluation and deployment start. `agents/deploy.yml` injects `SGB_FEEDBACK_SALT` directly from Secret Manager into the agent's `.env.<env>` and `.env` so it cannot drift from the Azure DevOps variable group.

> **Telemetry library name (`AB#56906`)**: the shared library in `sgb-dp-agents` is `libs/sgb_agent_monitoring` (formerly `sgb_agent_feedback`). `agent_check.py` accepts both import names for one release, and the library test step runs both paths. The runtime names (log `sgb-agent-feedback`, dataset `agent_feedback`, secret `sgb-agent-feedback-salt`) are unchanged.

Pass the selected groups through the `devVariableGroup` and `prodVariableGroup` template parameters.

### 2. Standardized Azure DevOps Environments & Production Approval Gates

Azure DevOps deployments are separated into four standardized environments by domain (`AB#55278`):

| ADO Environment | Domain Scope | Target Pipelines | Four-Eyes Approval Gate |
| :--- | :--- | :--- | :--- |
| `platform-infra-dev` | Baseline Platform & Data Infrastructure (Dev) | `sgb-dp-data-modelling`, `sgb-dp-data-integrations` | Automated CD on `main` |
| `platform-infra-prod` | Baseline Platform & Data Infrastructure (Prod) | `sgb-dp-platform`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations` | Required (`requesterCannotBeApprover: true`) |
| `agentic-apps-dev` | Agentic Apps, MCP Servers & App-Level Infra (Dev) | `sgb-dp-agents`, `sgb-dp-mcp` (workload + `pipelines/infra.yml`) | Automated CD on `main` / PR |
| `agentic-apps-prod` | Agentic Apps, MCP Servers & App-Level Infra (Prod) | `sgb-dp-agents`, `sgb-dp-mcp` (workload + `pipelines/infra.yml`) | Required (`requesterCannotBeApprover: true`) |

Production deployments pause automatically at `Apply_Prod` (or `prod` workload delivery) using ADO Environments:

> 1. Go to **Pipelines** > **Environments** in Azure DevOps.  
> 2. Select **`platform-infra-prod`** or **`agentic-apps-prod`**.  
> 3. Click the options menu (**...**) > **Approvals and checks**.  
> 4. Select **Approvals**, assign designated gatekeepers, and enable **Allow approvers to approve their own runs = false** (`requesterCannotBeApprover: true`).

## 7. Development & Versioning Strategy

* **Feature Branches**: Make changes to pipeline logic inside feature branches (e.g., `feat/add-cost-estimation`) within this repository.  
* **Consuming Test Branches**: Test changes in downstream project repos by temporarily updating `resources.repositories.ref`:  

```yml
  resources:  
    repositories:  
      - repository: templates  
        type: git  
        name: 'sgb-dp-pipeline-templates'  
        ref: refs/heads/feat/add-cost-estimation
```

* **Releases**: Tag stable releases on `main` (e.g., `v1.0.0`, `v1.1.0`, `v1.2.0`) so downstream repositories can lock onto reliable version tags instead of volatile branch heads.

---

## 8. Agent delivery pipeline (`pipelines/agent-delivery.yml`)

`pipelines/agent-delivery.yml` is the whole pipeline. The agents repository (`sgb-dp-agents`) only holds a short entry file
(`.azuredevops/azure-pipelines.yml`, pipeline 140) with the "Run pipeline" fields, which `extends` this template, so every stage and
the deploy code live here (while `sgb-dp-agents/pipelines/infra.yml` runs `pipelines/terraform.yml` for the Terraform baseline).
It deploys an ADK agent to Vertex AI Agent Runtime (`europe-west1` today; `europe-west3` is the Phase 2 target) and registers it in the Gemini
Enterprise app of the same environment. It is the only supported way to deploy an agent.

| When (`sgb-dp-agents`: `useDevelopBranch: false`, `autoDeployProdOnMain: true`, `prodReviewMode: 'advisory'`) | What happens |
| :---- | :---- |
| Working-branch push (`feat/*`, `fix/*`, `sales/*` != `main`) | Runs Stage 1 (`CheckAndTest`: deterministic gates + unit tests) only; zero AI review cost and zero deployments. |
| Pull request into `main` (Draft or Active) | Runs Stage 1 (`CheckAndTest` + advisory Antigravity PR Review), then automatically deploys the changed agent to **`dev`** (`ssg-prj-agents-dev`) and registers it in the **`[DEV]`** Gemini Enterprise app (`https://business.gemini.google/`). Pushing a new commit to the open PR redeploys to `dev`. A PR touching zero or multiple agents runs checks only (use a manual run with `agentName` for multi-agent changes). |
| Push / merge to `main` | Runs Stage 1 (`CheckAndTest`), runs `SyncDevInfra` (`agentic-apps-dev`: applies per-agent `agents/<name>/infra/` Terraform on `dev` that PR validation only planned, and reconciles output-bucket / signer IAM on the existing `dev` engine without rebuilding the runtime), then queues **`prod`** deployment (`ssg-prj-agents-prod`, `vg-gcp-agents-prod`) behind the **`agentic-apps-prod`** 4-eyes approval gate (or deploys to `dev` if `autoDeployProdOnMain: false`). |
| Manual run | Run pipeline with `agentName` (empty = the agent the branch changed), `environmentName` (`dev` or `prod`) and `slot`. `prod` waits at the `agentic-apps-prod` environment's approval check. |
| Manual run, `action: rollback` | No checks or deploy: the `agentName` listing in `environmentName` is pointed back at `rollbackEngine` (an engine ID that still exists), which becomes the slot's engine in the GCS engine state; then verify and smoke. Prod waits at the `agentic-apps-prod` approval. To undo a bad deploy of the current engine (deploys update it in place), run the pipeline on the last good commit instead. |
| Manual run, `action: retire` | Decommissions the agent: deletes the Gemini Enterprise listing, deletes the Vertex AI Reasoning Engine in `environmentName` (from `retireEngine` or GCS engine state), and cleans up the GCS engine state directory. Prod waits at the `agentic-apps-prod` approval. |

> **Per-agent Terraform (`agents/<name>/infra/`) & `dev` state in trunk mode (`autoDeployProdOnMain: true`)**:
> - **PR previews vs. post-merge infra**: On `PR -> main`, `agents/<name>/infra/` runs `--plan` only so unmerged PRs never mutate shared `dev` Terraform state (`agent_deploy.py` skips `404` on planned-only `dev` buckets/signer SAs per `AB#56075`; if live `dev` infra is needed *before* merge, trigger a manual run with `environmentName: dev`). On merge (`Push -> main`), `SyncDevInfra` automatically runs `terraform apply` + `--reconcile-iam` on `dev` before queuing `prod`.
> - **Dev runtime drift on abandoned PRs**: Because `Push -> main` promotes directly to `prod` without rebuilding the `dev` runtime, `dev` always reflects the latest green PR preview; if an unmerged PR is later abandoned after deploying to `dev`, the next active PR deploy or a manual `dev` run on `main` restores `dev` to `main`.
> - **Legacy default (`useDevelopBranch: false, autoDeployProdOnMain: false`)**: `PR -> main` evaluates against `prodReviewMode` (default `'mandatory'`, requiring `CLEAR_PASS` unless `prodReviewMode` is set to `'advisory'` or `'off'`), and `Push -> main` deploys to `dev`.

Job steps (`agents/deploy.yml`): checkout both repos, resolve the agent (`agents/scripts/agent_deploy.py detect`), WIF
login, `agent_check.py check` (verifies layout, manifest, tools, ADR-014 named `listing_users`, and cross-environment isolation),
prepare the environment file from the committed `.env.example`/`deploy/<env>.env`, `agent_check.py eval` (gate), check four-eyes
approval (`agent_deploy.py check-approval` for prod), then `agent_deploy.py deploy`, `publish` (sets per-environment listing IAM policy),
`verify` and `smoke` (one live `stream_query` to the engine; fails the run unless it answers HTTP 200). A failed deploy prints the engine and
container build logs. The job uses the standardized ADO environments `agentic-apps-dev`/`agentic-apps-prod` and the variable groups
`vg-gcp-agents-<env>` (WIF settings, plus the secret feedback salt `sgb-agent-feedback-salt`).

All the code the pipeline runs lives here, in `agents/scripts/` (standard library only): `agent_deploy.py` (deploy,
publish, verify, smoke, rollback, retire, check-approval, detect), `agent_check.py` (check, check-skills, eval) and `agent_manifest.py`
(the shared `agent.yaml` parser). It lives here so a developer's branch in `sgb-dp-agents` cannot change how deployment
works or the gates it is judged by. The scripts' tests live in `sgb-dp-agents` (`tests/pipeline_scripts/`) and load them from a checkout of this repo.
`sgb-dp-agents/tasks.py` keeps its own copy of the gates (`check`, `check-skills`, `eval`) for local use,
so change a gate in both places.

Gemini Enterprise: both apps live in `ssg-prj-agent-apps-prod` (`eu`). The dev listing title ends with `[DEV]`.

### A2A agents (`a2a: true`)

An agent that talks to Gemini Enterprise over A2A (for example to show A2UI screens) sets `a2a: true` on its slot in
`agent.yaml` (`environments.<env>.<slot>.a2a`, default `false`, so every other agent keeps the ADK path unchanged). The slot
must also set `user_authorization: true`, and the agent must use the container server (`<name>/fast_api_app.py`) that serves
its A2A routes under `/a2a/<name>` next to the ADK API. For such a slot the pipeline:

- deploys with the same pinned agents-cli and `--agent-identity`, with `is_a2a: true` in the generated agents-cli manifest;
- reads the agent's card at `https://<region>-aiplatform.googleapis.com/reasoningEngines/v1/projects/<number>/locations/<region>/reasoningEngines/<id>/api/a2a/<name>/.well-known/agent-card.json`
  and refuses to publish when its `url` does not point at this engine;
- registers it with `agents-cli publish gemini-enterprise --registration-type a2a --agent-card-url ...`, so the listing keeps the
  agent's own card (A2UI extension included), and binds the agent's own A2A authorization (`sgb-ge-user-auth-<agent>-a2a`, `cloud-platform` scope) as
  `agentAuthorization`, which Gemini Enterprise uses to call the Agent Runtime endpoint; sharing with `listing_users`,
  starter prompts and the Agent Registry sync work as for ADK listings;
- smokes it with one A2A `message/send` to the card's `url` instead of `stream_query`.

### `pipelines/agent-delivery.yml` Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `agentName` | `string` | `''` | Directory name of the agent under `agents/` (empty = auto-detect the agent changed by the branch/PR). |
| `environmentName` | `string` | `'dev'` | Target environment (`'dev'` or `'prod'`). `'prod'` runs only on manual trigger and pauses at the `agentic-apps-prod` ADO environment gate. |
| `slot` | `string` | `'live'` | Target engine slot (`'live'` or `'canary'`). |
| `action` | `string` | `'deploy'` | `'deploy'` (check, eval, deploy, publish, verify, smoke), `'rollback'` (`agents/rollback.yml`), or `'retire'` (`agents/retire.yml`). |
| `rollbackEngine` | `string` | `''` | Existing healthy Reasoning Engine ID to restore in Gemini Enterprise when `action: 'rollback'`. |
| `retireEngine` | `string` | `''` | Existing Reasoning Engine ID to delete when `action: 'retire'` (empty = resolved from GCS engine state). |
| `adoEnvironment` | `string` | `''` | Optional override for the Azure DevOps Environment name (defaults to `'agentic-apps-dev'` or `'agentic-apps-prod'`). |
| `ambiguousDeployTimeoutMinutes` | `number` | `1440` | Retained for backward compatibility (no-op since `AB#57098` removed `ManualValidation@1` for pre-merge `dev` previews). |
| `useDevelopBranch` | `boolean` | `false` | Set to `true` for `working branch -> develop -> main` (`ADR-023` / `AB#57098`): working-branch pushes run `CheckAndTest` only, `PR -> develop` auto-deploys `dev` preview when `CheckAndTest` succeeds in `advisory`/`off` mode (no `ManualValidation@1`), `develop` merges auto-deploy `dev`, `PR -> main` skips Stage 2, and `main` merges trigger gated `prod` delivery (`agentic-apps-prod`). |
| `autoDeployProdOnMain` | `boolean` | `false` | Set to `true` alongside `useDevelopBranch: false` for trunk-based agent delivery (`AB#57098`, used by `sgb-dp-agents`): `PR -> main` auto-deploys `dev` preview when `CheckAndTest` passes (`prodReviewMode: 'advisory'`, running `terraform plan` on `agents/<name>/infra/`), and `Push -> main` runs `SyncDevInfra` (applying per-agent `dev` Terraform & reconciling engine IAM) followed by gated `prod` delivery (`agentic-apps-prod` 4-eyes approval). |
| `devBranch` | `string` | `'develop'` | Integration branch mapped to `dev` (`ADR-023`). |
| `devReviewMode` | `string` | `'advisory'` | Automated PR review mode for PRs targeting `devBranch` (`off`, `advisory`, or `mandatory`). See Section 11. |
| `prodReviewMode` | `string` | `'mandatory'` | Automated PR review mode for PRs targeting `main` (`off`, `advisory`, or `mandatory`; set to `'advisory'` in `sgb-dp-agents` trunk-based mode). See Section 11. |

### Consumer Example (`sgb-dp-agents/.azuredevops/azure-pipelines.yml`)

```yaml
resources:
  repositories:
    - repository: templates
      type: git
      name: SGBSMIT Agentic Data and AI Platform/sgb-dp-pipeline-templates
      ref: refs/tags/v1.12.0

extends:
  template: pipelines/agent-delivery.yml@templates
  parameters:
    agentName: ${{ parameters.agentName }}
    environmentName: ${{ parameters.environmentName }}
    slot: ${{ parameters.slot }}
    action: ${{ parameters.action }}
    rollbackEngine: ${{ parameters.rollbackEngine }}
    retireEngine: ${{ parameters.retireEngine }}
    useDevelopBranch: false
    autoDeployProdOnMain: true
    prodReviewMode: 'advisory'
```

---

## 9. MCP Server Delivery Pipeline (`pipelines/mcp-delivery.yml` — AB#54693)

`pipelines/mcp-delivery.yml` follows the same pattern as `pipelines/agent-delivery.yml`: the MCP repository (`sgb-dp-mcp`) holds a short entry file at `.azuredevops/azure-pipelines.yml` (pipeline 147) that extends `pipelines/mcp-delivery.yml@templates` for container build, digest rollout, `/healthz` smoke test, and revision rollback, while `sgb-dp-mcp/pipelines/infra.yml` extends `pipelines/terraform.yml@templates` to provision the underlying Cloud Run v2 Services (`module.mcp_service`) and Secret Manager bindings.

> **Region Note**: Agent and MCP runtimes, Artifact Registry (`mcp-servers`), and Agent Gateway currently run in **`europe-west1`** (`europe-west3` is the Phase 2 target; Data Platform workloads remain in `europe-west3`).

### Stage Flow & Immutable Digest Promotion
1. **`CheckAndTest`**:
   - Validates `mcp/<mcpName>/mcp.yaml` schema and verifies the Dockerfile conforms to the **2-stage `python:3.12-slim` non-root (`UID 65532`) standard** on port `8080`.
   - Runs `ruff`, `pytest`, and Gitleaks.
2. **`DeployMcp` (`dev`)**:
   - Authenticates to `ssg-prj-agents-dev` via WIF (`vg-gcp-mcp-dev`).
   - **Build Once**: Builds and scans the container image once, pushing **`europe-west1-docker.pkg.dev/ssg-prj-agents-dev/mcp-servers/<mcpName>:<git-sha>`** (no mutable `latest` tag is deployed).
   - **Digest Rollout**: Deploys a new Cloud Run v2 Service revision in `ssg-prj-agents-dev` (`europe-west1`) pinned by `@sha256` digest. (The Cloud Run service resource itself is created by `pipelines/infra.yml` via `module.mcp_service` with `lifecycle { ignore_changes = [template[0].containers[0].image] }`.)
   - **Smoke & Auto-Rollback**: Executes a live `/healthz` probe against the newly deployed revision. If the smoke test fails, traffic is automatically shifted back to the previous healthy revision.
   - **Agent Registry Sync**: Registers the deployed Cloud Run v2 Service's exact FQDN (`<service>-<hash>-ew.a.run.app`) in the Dev Agent Registry.
3. **`DeployMcp` (`prod`, manual run gated by `agentic-apps-prod` Environment approval)**:
   - **Promote by Digest (No Rebuild)**: Copies the verified `<git-sha>` `@sha256` image digest from the Dev Artifact Registry (`ssg-prj-agents-dev`) to `europe-west1-docker.pkg.dev/ssg-prj-agents-prod/mcp-servers/<mcpName>@sha256:...` without rebuilding.
   - Rolls out the new Cloud Run v2 revision by digest in `ssg-prj-agents-prod` (`europe-west1`), runs the `/healthz` smoke check (with automatic traffic rollback on failure), and registers the exact FQDN in the Prod Agent Registry.
4. **`RollbackMcp` (manual run, `action: rollback`)**:
   - Shifts 100% of Cloud Run v2 Service traffic back to the specified `rollbackRevision` (or the previous healthy revision) and verifies `/healthz`.

### `pipelines/mcp-delivery.yml` Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `mcpName` | `string` | `''` | Directory name of the MCP server under `mcp/` (empty = auto-detect the MCP server changed by the branch/PR). |
| `environmentName` | `string` | `'dev'` | Target environment (`'dev'` or `'prod'`). `'prod'` runs only on manual trigger and waits at the `agentic-apps-prod` approval gate. |
| `action` | `string` | `'deploy'` | `'deploy'` (build/promote digest, rollout revision, `/healthz` smoke) or `'rollback'` (shift traffic to an earlier Cloud Run revision). |
| `rollbackRevision` | `string` | `''` | Target Cloud Run revision name when `action: 'rollback'` (empty = previous healthy revision). |
| `adoEnvironment` | `string` | `''` | Optional override for the Azure DevOps Environment name (defaults to `'agentic-apps-dev'` or `'agentic-apps-prod'`). |
| `ambiguousDeployTimeoutMinutes` | `number` | `1440` | Timeout in minutes for the `ManualValidation@1` confirmation prompt (`approve_ambiguous_dev_deploy`) when `PR -> develop` encounters advisory warnings (`NeedsHumanDevDeployConfirm == 'true'`) or scoped `AMBIGUOUS_ESCALATE_HUMAN`. |
| `useDevelopBranch` | `boolean` | `false` | Set to `true` for `working branch -> develop -> main` (`ADR-023` / `AB#56503`): working-branch pushes run `CheckAndTest` only, `PR -> develop` auto-deploys `dev` preview on `CLEAR_PASS`/`off` (or pauses at `ManualValidation@1` confirmation on `advisory` findings), `develop` merges auto-deploy `dev`, `PR -> main` skips Stage 2, and `main` merges trigger gated `prod` delivery (`agentic-apps-prod`). |
| `devBranch` | `string` | `'develop'` | Integration branch mapped to `dev` (`ADR-023`). |
| `devReviewMode` | `string` | `'advisory'` | Automated PR review mode for PRs targeting `devBranch` (`off`, `advisory`, or `mandatory`). See Section 11. |
| `prodReviewMode` | `string` | `'mandatory'` | Automated PR review mode for PRs targeting `main` (`off`, `advisory`, or `mandatory`). See Section 11. |

### Consumer Example (`sgb-dp-mcp/.azuredevops/azure-pipelines.yml`)

```yaml
resources:
  repositories:
    - repository: templates
      type: git
      name: SGBSMIT Agentic Data and AI Platform/sgb-dp-pipeline-templates
      ref: refs/tags/v1.1.0 # Or refs/tags/v1.2.0 once mcp-delivery.yml is tagged

extends:
  template: pipelines/mcp-delivery.yml@templates
  parameters:
    mcpName: ${{ parameters.mcpName }}
    environmentName: ${{ parameters.environmentName }}
    action: ${{ parameters.action }}
    rollbackRevision: ${{ parameters.rollbackRevision }}
```

---

## 10. Agent & MCP Deployment Contract (AB#54694)

### 10.1 Split Between Local `tasks.py` and Central Templates
- **Local Developer CLI (`tasks.py` in `sgb-dp-agents` and `sgb-dp-mcp`)**: Used for workstation scaffolding (`doctor`, `new-agent`, `new-mcp`) and running local quality gates (`check`, `check-skills`, `eval`, unit tests).
- **Central CI/CD (`sgb-dp-pipeline-templates`)**: Owns the authoritative CI gates (`agents/scripts/`), container builds, trajectory evaluation (`eval`), deployment (`deploy`), Gemini Enterprise publication (`publish`), Agent Registry registration (`verify`), live post-deploy probes (`smoke`), rollback (`rollback`), and decommissioning (`retire`).
- **No Laptop Deployments**: All deployments to `ssg-prj-agents-dev` and `ssg-prj-agents-prod` execute exclusively through Azure DevOps pipelines using WIF service accounts.

### 10.2 Secrets & Configuration Management
- **Azure DevOps Variable Groups (`vg-gcp-agents-dev`, `vg-gcp-agents-prod`, `vg-gcp-mcp-dev`, `vg-gcp-mcp-prod`)**: Store only CI/CD pipeline authentication and deployment target variables (`GCP_WIF_PROVIDER`, `GCP_SERVICE_ACCOUNT`, project IDs, build-time tokens, and in the agent groups the feedback salt `sgb-agent-feedback-salt`).
- **GCP Secret Manager**: Stores all runtime application secrets required by running Agents and MCP servers inside `ssg-prj-agents-dev` and `ssg-prj-agents-prod`, including the canonical `sgb-agent-feedback-salt` secret read by `sa-ado-agents-{dev,prod}` during pre-deploy preflight (`_preflight_secrets`) and verification (`_verify_prod_feedback_salt`).
- **Committed Per-Environment Config**: Non-secret environment configuration is declared in `agent.yaml` / `mcp.yaml` and committed `deploy/<env>.env` files.

### 10.3 Unified 2-Stage Non-Root Dockerfile Standard
Both MCP servers and Pro-Code Agents must use a **2-stage `python:3.12-slim` Dockerfile** running as non-root user `nonroot:nonroot` (`UID 65532`) on port `8080`:

```dockerfile
# Stage 1: Builder
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /code
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev

# Stage 2: Runtime
FROM python:3.12-slim AS runtime
ARG AGENT_GATEWAY_ROOT_CERTIFICATES=""
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && if [ -n "$AGENT_GATEWAY_ROOT_CERTIFICATES" ]; then \
         echo "$AGENT_GATEWAY_ROOT_CERTIFICATES" > /usr/local/share/ca-certificates/agent-gateway.crt \
         && update-ca-certificates; \
       fi \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 65532 nonroot && useradd -u 65532 -g nonroot -s /sbin/nologin -m nonroot

WORKDIR /code
COPY --from=builder --chown=nonroot:nonroot /code /code
ENV PATH="/code/.venv/bin:$PATH" \
    PORT=8080
USER nonroot:nonroot
EXPOSE 8080
CMD ["/code/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

### 10.4 Cloud Run & Agent Gateway Egress Policy
- **Discovery Engine Org Policy (`AB#53932`)**: Configured once at the GCP project level (`constraints/discoveryengine.managed.disableCustomMcpServerConnector = false` and `constraints/discoveryengine.managed.allowedEgressFqdns = ["d*.run.app", "*.a.run.app"]`).
- **Per-agent Terraform**: `agents/<name>/infra/` has its own state (`gs://ssg-tf-state-agents-<env>/agents/<name>`). Pull requests run Checkov and `terraform plan` only; the apply runs after merge, and `retire` destroys the resources and the state. `agent_check.py` enforces `terraform fmt`/`validate`, the exact `project_id`, the FinOps labels (`managed_by`, `cost_center`) and no `group:` IAM bindings (ADR-014). Terraform is pinned to 1.9.5 (`agents/install-terraform.yml`).
- **Agent Registry ownership (agents)**: `agent_deploy.py` owns the per-engine services `<slug>-<slot>` and `catalog-<slug>-<slot>` (created on `publish`, deleted on `retire`). Terraform in `sgb-dp-agents` owns the tool catalog services `catalog-<slug>-<tool>`; the script only patches those if they exist. `verify` requires a real read of the registry and fails when it cannot authenticate.
- **Agent Gateway Exact-FQDN Registration**: Because Google's Agent Gateway Secure Web Proxy (`240.0.0.2:443`) requires exact hostname matches (no wildcards), `pipelines/mcp-delivery.yml` automatically registers the deployed Cloud Run service's exact FQDN (`<service>-<hash>-ew.a.run.app`) in the Agent Registry after Dev and Prod deployments, and `pipelines/agent-delivery.yml` syncs `egress_hostnames` from `agent.yaml` into the Agent Registry.

---

## 11. Develop-to-Main Promotion Flow & Per-Environment PR Review Modes (`ADR-023` / `AB#56503`)

Starting in **`v1.7.0`**, all three pipeline orchestrators (`pipelines/terraform.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`) and the reusable review step template (`pipelines/steps/antigravity-pr-review.yml`) support per-environment automated PR review modes and the three-tier **`working branch -> develop -> main`** promotion flow.

### Per-Environment Review Modes (`devReviewMode` / `prodReviewMode`)

`agents/scripts/pr_review_agent.py` resolves `System.PullRequest.TargetBranch` at runtime (`develop` -> `dev`, `main` or any other branch -> `prod`) and enforces the configured mode:

| Mode | Default Environment | Behavior on `CLEAR_FAIL` | WIF / Vertex AI Cost | Human Override / Deploy Effect |
| :--- | :--- | :--- | :--- | :--- |
| **`off`** | Opt-in (`'off'`) | Skips review completely (`SKIPPED_OFF`, exit `0`, zero PR mutations) | **`$0`** (`SKIP_PR_REVIEW_WIF=true`) | PR checks pass; `agent-delivery.yml` / `mcp-delivery.yml` allow auto `dev` preview deploy on `PR -> develop`. |
| **`advisory`** | **`dev`** (`develop`), and **`sgb-dp-agents` trunk `PR -> main`** | Exits **`0`**, posts plain-English Advisory Mode summary + inline comments + non-blocking PR status `succeeded` | Runs AI review (`$0` on Draft PRs) | Human reviewer sees non-blocking AI review notes. Under `AB#57098`, `agent-delivery.yml` auto-deploys a `dev` preview whenever `CheckAndTest` passes (`HasDeployableChange == 'true'`) regardless of AI review verdict (`CLEAR_PASS`, `AMBIGUOUS_ESCALATE_HUMAN`, `CLEAR_FAIL`, or `SKIPPED_DRAFT`) without `ManualValidation@1` (both for `PR -> main` when `useDevelopBranch: false, prodReviewMode: 'advisory'` and for `PR -> develop` when `useDevelopBranch: true, devReviewMode: 'advisory'`). `mcp-delivery.yml` retains `ManualValidation@1` confirmation on `NeedsHumanDevDeployConfirm=true`. |
| **`mandatory`** | **`prod`** (`main`) | Exits **`1`**, posts ``(`prod` — Mandatory Mode)`` summary + inline comments + PR status `failed` | Runs AI review | Blocks merge into `main` (`NeedsHumanDevDeployConfirm=false`). |

- **Fail-Fast Validation**: Any unrecognized value for `devReviewMode`, `prodReviewMode`, `--review-mode`, or `--review-environment` exits immediately with code **`2`** before any Git, Azure DevOps, or WIF call.
- **Empty Promotion Diffs**: PRs with zero changed files relative to their target branch short-circuit at `$0` (`SKIPPED_EMPTY_DIFF`, exit `0`, zero PR mutations).

### Consumer Opt-In Example (`useDevelopBranch: true`)

```yaml
trigger:
  branches:
    include:
      - '*'   # Working branches run Stage 0/1 static & unit checks only (zero deploys)

resources:
  repositories:
    - repository: templates
      type: git
      name: 'sgb-dp-pipeline-templates'
      ref: refs/tags/v1.7.0

extends:
  template: pipelines/agent-delivery.yml@templates   # or terraform.yml / mcp-delivery.yml
  parameters:
    useDevelopBranch: true
    # Optional overrides (defaults shown):
    # devBranch: 'develop'
    # devReviewMode: 'advisory'   # off | advisory | mandatory
    # prodReviewMode: 'mandatory' # off | advisory | mandatory
```

---

## 12. Prod agent and MCP check (`pipelines/platform-probe.yml` — AB#55099)

`sgb-dp-agents/pipelines/platform-probe.yml` (ADO pipeline `sgb-dp-agents-probe`) runs every hour on `main` and
extends this template. One plain job, no ADO environment (no approval wait), signed in through WIF as the read-only
`sa-ado-probe-prod` (`sgb-dp-platform`, `infra/locals.tf`, `probe_prod`). The pipeline name must stay
`sgb-dp-agents-probe`: the WIF binding of that account trusts only this name.

| Checked | How | Pass | Failure | Remark |
| :--- | :--- | :--- | :--- | :--- |
| Every agent with an `environments.prod.live` slot | Engine ID from `gs://ssg-tf-state-agents-prod/agent-engines/<name>/live.json`; one `Hello` without a user token (`streamQuery` in a deleted probe session for ADK, or agent card + `message/send` for `a2a: true`) | HTTP 200 and the fixed "Authorization required" answer (ADR-016 sign-in gate, no model call) | HTTP error, timeout (120 s), stream/JSON-RPC error, empty answer, **any other answer** (gate not enforced) | Slow (> 30 s), no prod engine yet, not listed in the prod Gemini Enterprise app (ADK or A2A), listing without `agentAuthorization` |
| Every service in `sgb-dp-mcp/infra/environments/prod.tfvars` | Cloud Run `Ready` (its startup and liveness probes call `/healthz` inside the container; from outside Cloud Run reserves paths ending in `z` and answers 404), kill switch env, `tools/list` with an ID token; **no tool is called** | Ready and every tool of `mcp.yaml` listed | Not ready, kill switch on, 401/403, timeout, declared tool missing | Slow `tools/list` (> 30 s; a cold start takes about 15 s), tools not in `mcp.yaml` |

Answer text is never printed, stored or sent. The run fails when a check fails and ends *succeeded with issues* when
there are only remarks.

**Google Chat**: one text message to the space behind the secret variable `GCHAT_WEBHOOK_AGENTS_PROD`
(`vg-gcp-agents-prod`, set by hand, never in a file): on failure (with an `@all` mention only when the previous
scheduled run passed), on recovery, and one summary at 08:00 Europe/Berlin. A manual run with `notify: always` posts
the summary straight away; `never` posts nothing. Only `https://chat.googleapis.com/` URLs are accepted.

**One-time setup**: apply `probe_prod` in `sgb-dp-platform`; create the ADO pipeline `sgb-dp-agents-probe` from
`sgb-dp-agents/pipelines/platform-probe.yml` and allow it `vg-gcp-agents-prod` and the `sgb-dp-mcp` repository;
add the webhook as a secret variable. Unit tests: `tests/test_platform_probe.py`.

---

## 13. Daily FinOps cost anomaly check (`pipelines/finops-anomaly.yml` — AB#56678)

`sgb-dp-platform/pipelines/finops-anomaly.yml` (`sgb-dp-finops-anomaly`) runs daily under the read-only WIF service
account `sa-ado-finops-probe@ssg-prj-shared-services.iam.gserviceaccount.com` (`roles/bigquery.jobUser` on
`ssg-prj-data-{dev,prod}` plus `serving` dataset `roles/bigquery.dataViewer`, zero billing-account IAM). It queries
certified `<billingProjectId>.<servingDataset>.finops_daily_costs` in `EU` and posts `[DEV]` / `[PROD]` alerts to
`GCHAT_WEBHOOK_PLATFORM_ALERTS` (`https://chat.googleapis.com/` prefix enforced) when both `daily_cost_eur >= rolling_7d_avg * 1.50`
and `delta_eur >= EUR 20.00` breach, skipping cleanly when upstream daily billing export rows are delayed.
Unit tests: `tests/test_finops_anomaly_check.py`.

---

## 14. Pull Request review reminder (`pipelines/pr-review-notify.yml` — AB#56076 US5)

`sgb-dp-platform/pipelines/pr-review-notify.yml` queries active, non-draft Pull Requests awaiting peer review across
the 6 SGB repositories via `$(System.AccessToken)` (`$0` GCP/WIF cost, authorizing sibling repository read tokens via
`resources.repositories` + `repositoryResources` / `uses.repositories`) and posts concise summaries exclusively to
`GCHAT_WEBHOOK_PR_REVIEWS` (refusing to send if it matches `GCHAT_WEBHOOK_PLATFORM_ALERTS`).
Unit tests: `tests/test_pr_review_notify.py`.
