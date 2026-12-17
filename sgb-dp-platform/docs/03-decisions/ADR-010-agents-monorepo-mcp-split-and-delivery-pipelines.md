---
type: ArchitectureDecision
title: "ADR-010: Agents Monorepo, MCP Split and Delivery Pipelines"
status: stable
---

# ADR-010: Agents Monorepo, MCP Split and Delivery Pipelines

## Status
Accepted - 2026-11 (amended 2026-12; `AB#57242`)

## Deciders
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Oliver Annau (`extern.oliver.annau@sgb-smit.group`)

## Category
Architecture & Governance / Agent Platform / CI/CD

## Context

[ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md) established `sgb-dp-agents` as the repository for pro-code ADK agents and their infrastructure, and a separate repository for MCP servers. Several forces now require a more precise structure:

1. **Multiple agent teams, one repository**: `sgb-dp-agents` will hold every pro-code agent (Legal, Controlling, SCM, DRY and later domain agents). Platform infrastructure for the agent runtime (gateway, registry, egress IAM, Gemini Enterprise apps, feedback sink) also belongs there, but must not be changed by agent teams and should stay out of their day-to-day view.
2. **No per-folder read restriction**: Azure Repos cannot restrict read access per folder. Azure Repos also does not evaluate `CODEOWNERS` files natively; the equivalent is a branch policy with path filters and automatically included reviewers.
3. **MCP code in two places**: `main` of `sgb-dp-agents` (PR 17229) moved MCP code out of the agents repository. The unmerged branch `origin/Gemini-Enteprise-&-Agent-Infrastructure` still contains `mcp/`, and the live docx MCP (`legal-agent-docx-templater-mcp`, Cloud Run, `ssg-prj-agents-dev`, `europe-west1`) is consumed by the live legal engine through `DOCX_MCP_URL`. The MCP repository exists as `sgb-dp-mcp`; ADR-007 and the OKF repository architecture concept name it `sgb-dp-mcp-servers`.
4. **Local, unmerged infrastructure**: The gateway and registry Terraform was applied locally from the unmerged branch. A legacy per-agent root (`agents/sgb_contract_agent/deployment/terraform/agents-project`) manages overlapping `iap.egressor` members; an `apps-project` root manages a single API. Scripts contain hardcoded local paths.
5. **No delivery pipeline**: There is no Azure DevOps pipeline for this Terraform or for agent deployments. The shared templates in `sgb-dp-pipeline-templates` have defects (`tf-checks.yml` uses an undefined `$(workingDirectory)`, has no `terraform validate`, uses Terraform `latest`, and produces an invalid plan artifact name when `backendPrefix` contains `/`).
6. **Directory convention**: The `infra-engineer` and `qa-release` personas prescribe `environments/dev` and `environments/prod` directories. Emerson's PR 17235 in `sgb-dp-data-modelling` already moved to single roots with `tfvars/<env>.tfvars`.

> **Update (2026-11)**: Sections 1, 2, 3 and 5 were aligned with the implemented repositories. The manifest schema is no longer embedded in this ADR (section 3). The consumer contract for MCP services is superseded by [ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md). The gateway posture is defined in [ADR-022](ADR-022-agent-gateway-posture.md); the rule that `gateway_attached: true` is mandatory in prod is retracted. Section 6 (delivery pipelines and branch model) has not been aligned with the templates-based pipelines yet and is tracked separately.

## Decision

### 1. Monorepo Layout

`sgb-dp-agents` is the agents monorepo:

```text
sgb-dp-agents/
  AGENTS.md                         # small; points to sgb-dp-platform/docs/index.md
  tasks.py                          # developer and CI harness (check, eval, new-agent, ...)
  infra/                            # platform-owned; path policy requires platform reviewer
    *.tf                            # one flat root, one state per agents project
    environments/{dev,prod}.tfvars
    terraform/modules/
      agent-gateway-egress/         # registry allowlist and egress destinations
      agent-ge-listing-iam/         # listing IAM (ADR-014)
      agent-registry/
      completions-storage/
      feedback-sink/                # log sink + BigQuery dataset (ADR-011)
      gemini-enterprise-app/        # search_engine (APP_TYPE_INTRANET) + assistant + features
      leanix-discovery-iam/
    scripts/  tests/
  agents/<name>/                    # team-owned
    agent.yaml                      # manifest consumed by the pipelines (schema_version 2)
    <adk package>/  tests/  deploy/ docs/
    infra/                          # agent-specific GCP resources, own state per agent and environment
  libs/                             # sgb_agent_auth, sgb_agent_monitoring, sgb_ge_connectors
  templates/agent/                  # scaffold for new agents (tasks.py new-agent)
  pipelines/{infra.yml,model-sync.yml}
  .azuredevops/azure-pipelines.yml  # CheckAndTest + DeployAgent via sgb-dp-pipeline-templates (agent-delivery)
```

There is no `agent-manifests` or `agent-runtime-iam` Terraform module and no separate `agent-runtime` / `gemini-enterprise` roots. Manifests are validated by `agent_check.py` ([section 3](#3-agent-manifest-contract--reusable-mcp-products)). Per-engine IAM (`roles/iap.egressor`, `roles/run.invoker`, bucket access) is granted by the delivery pipeline (`agent_deploy.py`) to each engine's `principal://` identity, as defined in [ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md) and section 10.

### 2. Infrastructure Isolation and Per-Agent Resources

Infrastructure is protected and hidden from day-to-day view rather than made unreadable:

- **Branch policy**: Path filter `infra/**` with a required reviewer from the platform / agent-engineering group (dependency D3).
- **Path-triggered pipelines**: Changes under `agents/<name>/**` never run the platform pipeline.
- **Sparse checkout**: A scoped `git sparse-checkout` setup for agent teams (`agents/<name>`, `libs/`, `templates/`) was planned and is **not implemented**. The per-agent `AGENTS.md` files describe the agent plane.
- **Declarative requests**: Teams request infrastructure through `agent.yaml`, not Terraform. Self-service on dev; prod manifest changes require platform review.
- **Upgrade path**: If hard read restriction becomes a requirement, `infra/` moves to its own repository without changing the manifest contract.
- **Per-Agent Infrastructure (`agents/<name>/infra/`)**: Agent-specific GCP resources (such as dedicated output buckets, custom datasets, or secret bindings) live with the agent in `sgb-dp-agents/agents/<name>/infra/` (`main.tf`, `variables.tf`, `terraform.tf`, `environments/{dev,prod}.tfvars`) with isolated state per agent and environment (`gs://ssg-tf-state-agents-<env>/agents/<name>`). The delivery pipeline applies it (`agent_deploy.py infra <name> --env <env>`) before the agent runtime is deployed, so an agent's infrastructure change never touches the shared root `infra/` (`T31`, AB#53557).

### 3. Agent Manifest Contract & Reusable MCP Products

Each agent declares its runtime needs in `agents/<name>/agent.yaml`. The manifest is versioned by `schema_version` (currently `2`). This ADR fixes the principles of the contract. The field-level schema, the allowed values and the validation rules are **not** part of this ADR, so that schema changes do not make it stale. They live in the versioned manifest specification `sgb-dp-agents/docs/02-agent-development-guide/agent-manifest-spec.md`. The validator `agent_check.py` in `sgb-dp-pipeline-templates` (mirrored by `tasks.py check` in `sgb-dp-agents`) is the source of truth if the specification and the code ever differ.

Principles of the contract (schema version 2):

1. **Declarative self-service**: Teams request runtime needs through the manifest, not through Terraform. The same manifest drives validation, deployment, the Gemini Enterprise listing and per-engine IAM.
2. **Fail-closed validation**: A manifest that violates a rule is rejected in the check stage of the pipeline, before any deployment. A gate that exists only in documentation does not count as a rule.
3. **Technical identity**: `name` equals the agent directory; `display_name` is a lowercase kebab-case technical identifier derived from it. Ownership is a named individual (`owner`), not a group.
4. **Deployments keyed by environment and slot**: `dev` and `prod`, one `live` slot per environment ([ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md) section 3). The `canary` slot of the contract agent is a documented exception that ends with its production release. Each slot declares its engine, region, `protected`, `gateway_attached`, `user_authorization` and its listings.
5. **Gateway posture is declared, not mandated**: `gateway_attached` records the posture of an engine. The validator does not require `true` in any environment ([ADR-022](ADR-022-agent-gateway-posture.md)).
6. **User authorization on every slot**: `user_authorization: true` is mandatory ([ADR-016](ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)).
7. **Access by named users**: Listing access (`listing_users` per slot) and feedback row access (`feedback_readers`) are named `@sgb-smit.group` users ([ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)).
8. **Declared tools and egress**: Tools (own functions, MCP services, Google APIs), extra egress hostnames, the output bucket and the feedback dataset are declared in the manifest ([ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md)).
9. **Quality gate in the manifest**: Evaluation thresholds and floors are declared under `quality` and `eval` and cannot be set below the platform minimum ([ADR-017](ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)).
10. **Versioned evolution**: A change to the schema bumps `schema_version` and updates the manifest specification in the same change. Only a change to these principles needs a new or amended ADR.

**APIs as Reusable MCP Products**: Individual agent packages do not implement ad-hoc custom API integrations (`tools.apis`). External APIs (such as Eurostat, ECB, CBAM, or SAP endpoints) are built once as reusable MCP servers in `sgb-dp-mcp` and registered in Agent Registry (`T23`), exposing standardized tools to both ADK agents and Skills.

**Listing Access per ADR-014**: Legacy Google Group sharing (`user_group`) and top-level `listing_users` are retired. Listing access is controlled via per-environment named user lists (`environments.<env>.<slot>.listing_users`) restricted to valid `@sgb-smit.group` identities.

### 4. Legacy Cleanup

- The per-agent root `agents/sgb_contract_agent/deployment/terraform/agents-project` is detached with `removed { lifecycle { destroy = false } }`, ending the double management of `iap.egressor`.
- The `apps-project` root (single `agentregistry` API) is folded into the shared `infra/` root or removed the same way. It still exists in `infra/terraform/environments/apps-project`; verifying its use and removing it is on the cleanup list.
- The per-agent gateway `sgb-contract-agent-gateway` is deleted only after confirming that nothing references it.

### 5. MCP Split into `sgb-dp-mcp`

```text
sgb-dp-mcp/
  mcp/<name>/            # FastMCP code, Dockerfile, tests, mcp.yaml (schema version 1)
  libs/sgb_mcp_core/     # shared runtime library (auth, rate limiting, telemetry)
  templates/mcp/         # scaffold for new MCP services
  infra/                 # one root: Cloud Run services + one SA per server (modules/mcp-runtime), environments/{dev,prod}.tfvars
  pipelines/infra.yml
  .azuredevops/azure-pipelines.yml   # delivery via sgb-dp-pipeline-templates (mcp-delivery)
```

The same Terraform conventions as in ADR-009 apply. Each service is a self-contained deployable unit; shared runtime logic belongs in `libs/sgb_mcp_core/`. `mcp.yaml` (schema version 1) declares the service (runtime, owner, LeanIX application ID, data product, rate limiting), its visibility and invoker entitlements and its tools with access level and risk tier. Visibility is a named-user list per [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md). The manifest is validated by `mcp_check.py` in `sgb-dp-pipeline-templates`, which is the source of truth for its fields.

**Live MCP services**: `sgb-docx-templater-mcp` (the former `legal-agent-docx-templater-mcp`, renamed during the move; its registry hostname and the `tools.mcp` entries of the consuming agents follow the new Cloud Run service) and `sgb-onedrive-mcp`.

**Rollout**: `mcp_deploy.py` deploys a new Cloud Run revision and supports rollback to a named revision. The earlier plan to deploy new MCP versions as a tagged revision with 0% traffic for a canary engine, followed by a canary smoke test and a traffic shift, is **not implemented** and has no owner. The canary engine it depended on is being retired ([ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md) section 8).

**Consumer contract**: Superseded by [ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md). The MCP repository owns the service. Agents declare consumption in `tools.mcp` (service name, version, `env_var`, `fqdn`) in `agent.yaml`. The delivery pipeline grants `roles/run.invoker` on the declared Cloud Run service to the engine's own `principal://` identity (and `roles/iap.egressor` where the engine needs the gateway). The MCP Terraform module deliberately grants no invoker role. The earlier plan to resolve MCP services through a Terraform data source in a shared `agent-runtime` root and to keep a broad invoker grant for the shared Vertex AI service agent no longer applies.

**Local development**: `vendor_mcp_wheel.sh` is retired. Developers run MCP services locally inside `sgb-dp-mcp` via `uv run python src/<pkg>/server.py` with `DOCX_MCP_URL=http://localhost:8080/mcp`.

### 6. Delivery Pipelines

All pipelines consume `sgb-dp-pipeline-templates` pinned by tag (`v1.1.0`, created after the template fixes).

**Branch model** (`infra-engineer`): Commits to `develop` run the dev stages; merges to `main` run the prod stages behind manual approval gates. A prod release is the merge of an already-tested `develop` commit into `main`, so prod deploys the exact code that passed dev. Path filters decide which pipeline runs; the branch decides which environment it targets.

**Checks stage** (`qa-release` gates), mandatory in all three pipelines:

- `terraform fmt -check -recursive` and `terraform validate` for every root and tfvars instance.
- FinOps label verification over the plan JSON: every labelable resource carries `environment`, `managed_by`, `cost_center`, `team`; the stage fails otherwise.
- Secret hygiene: Checkov secret checks plus a scan for key files and `.env` content; no service account keys anywhere (WIF and ADC only).
- IAM check: project and dataset IAM only via `grp-sgb-*` groups; no `user:` members there. Application-level entitlements (Gemini Enterprise listings, feedback row access, MCP visibility, object roles on an agent's own bucket read with the user's token) are named users per [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md).
- Clean working tree before any release stage.

| Pipeline | Trigger | Stages (phase 0) |
| :--- | :--- | :--- |
| `sgb-dp-agents/pipelines/infra.yml` | `infra/**` | checks -> plan all -> apply `agent-runtime` dev -> apply app `dev` -> legal smoke tests -> apply app `prod` (ADO environment with manual approval). `agent-runtime` prod: plan only. Scheduled plan for drift |
| `sgb-dp-agents/pipelines/agent.yml` (per agent) | `agents/<name>/**`, `libs/**` | test (incl. feedback-installed test) -> deploy canary engine -> canary smoke -> approval on ADO environment `legal-live` for protected agents -> deploy live engine -> live smoke -> `agents-cli publish` listings |
| `sgb-dp-mcp/pipelines/mcp.yml` | `servers/<name>/**` | test -> build image -> tagged 0% revision -> canary smoke -> traffic shift |

```mermaid
flowchart TD
  CH["Checks: fmt, validate, labels, Checkov, IAM, clean tree"] --> PL["Plan all roots"]
  PL --> ARD["Apply agent-runtime dev"]
  ARD --> DVA["Apply app dev"]
  DVA --> SMK["Legal smoke tests: direct and through dev app"]
  SMK --> APR{"Approval on agent-apps-prod"}
  APR --> PRA["Apply app prod"]
  PL --> ARP["agent-runtime prod: plan only"]
```

**Target-state changes** (phase 2, ADR-009):

- `infra.yml`: Apps are applied `dev` then `prod` (approval); `agent-runtime` prod is applied, not plan only.
- `agent.yml`: Build once -> deploy dev -> tests, smoke, ADK evaluation on dev -> approval on the ADO prod environment (business sign-off from the owner group, ServiceNow change number) -> deploy the same artifact to prod -> prod smoke -> publish prod listing. The canary and `legal-live` stages are removed.
- `mcp.yml`: Same pattern, dev service first, then prod with approval; revision tags remain available for staged rollouts in prod.

**Authentication & ADO Environments (`AB#55278`)**: Azure DevOps WIF authentication impersonating domain-scoped runner service accounts (`sa-ado-agents-dev`, `sa-ado-agents-prod`, `sa-ado-mcp-dev`, `sa-ado-mcp-prod`, `sa-ado-agent-apps-prod`). All pipelines standardize on four domain-separated Azure DevOps environments: `platform-infra-dev` and `platform-infra-prod` (approval) for baseline platform and data infrastructure (`sgb-dp-platform`, `sgb-dp-data-modelling`, `sgb-dp-data-integrations`), and `agentic-apps-dev` and `agentic-apps-prod` (approval) for agent and MCP delivery and app-level infrastructure (`sgb-dp-agents`, `sgb-dp-mcp`). Production environments enforce a mandatory 4-eyes approval check (`requesterCannotBeApprover: true`), verified at runtime by `agent_deploy.py check-approval`.

### 7. Template Fixes in `sgb-dp-pipeline-templates`

- `tf-checks.yml`: Replace the undefined `$(workingDirectory)` with the template parameter; add `terraform validate`.
- Pin the Terraform version instead of `latest`.
- Sanitize the plan artifact name (`backendPrefix` contains `/`).

### 8. Migration off the Unmerged Branch

Rule: zero unintended diff on any live resource.

1. Freeze applies from the old roots.
2. New branch from `main`. Port modules into `infra/` and the legal agent into `agents/sgb_contract_agent/` with `agent.yaml`. Drop `mcp/`. Consolidate scripts. Remove hardcoded local paths and `CLOUDSDK_CONFIG` overrides.
3. Migrate central state to the new prefix (`terraform init -migrate-state`). Detach the legacy root with `removed` blocks. Merge only when `plan` shows nothing but intended label updates, confirmed as in-place.
4. Deliver in five pull requests:
   - PR1: Repository foundation and zero-diff migration.
   - PR2: Gemini Enterprise apps (import dev, create prod).
   - PR3: MCP split.
   - PR4: Feedback library and sink, canary first.
   - PR5: Pipelines and template fixes (once service connections exist).

PR2, PR3 and PR4 are independent of each other once PR1 is merged.

### 9. Deviation: `tfvars/<env>` Roots Instead of `environments/<env>`

Each concern has one Terraform root with per-instance `tfvars/<instance>.tfvars` files and an injected backend prefix, instead of separate `environments/dev` and `environments/prod` directories. This follows Emerson's PR 17235 refactor in `sgb-dp-data-modelling`, keeps dev and prod on identical code by construction, and supports the three app instances of phase 0 without duplicating directories. The `infra-engineer` and `qa-release` personas are to be updated accordingly, and the agents repository is added as a target of both personas (open point O6).

### 10. Zero-Data-Role Security Invariant on Runtime Service Accounts (Fail-Closed Hybrid Hopping)

To eliminate the critical vulnerability of indirect prompt injection and unauthorized data exfiltration across agent boundaries:
- **Zero Data Roles on Runtime Service Accounts**: Agent runtime service accounts (`sa-sgb-<agent-name>` or central runtime identities) must hold strictly **ZERO** BigQuery or Cloud Storage data read/write roles (`roles/bigquery.dataViewer`, `roles/bigquery.user`, `roles/storage.objectViewer` are strictly prohibited on the agent's service identity).
- **Delegated Identity Hopping**: All queries against BigQuery tables, Cloud Storage buckets containing user-scoped data, or downstream APIs executed by agent tools must use the delegated OAuth access token of the interactive caller (provided by Gemini Enterprise via the auth context).
- **Fail-Closed Enforcement**: If an agent tool cannot extract a valid end-user delegated token, the tool must immediately fail closed and return an explicit re-authentication requirement to the user rather than falling back to the service account's Ambient Application Default Credentials (ADC).
- **Empirical Spike Results & Agent Identity Decision (Spike T32 / #55095 - Accepted)**:
  - Live GCP inspection and empirical probing in `ssg-prj-agents-dev` (`203848094741`, `europe-west1`) across reasoning engines `9007894146089746432` and `6784369373424386048` verified that Vertex AI Reasoning Engine's per-engine workload identity:
    `principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/<project_num>/locations/<region>/reasoningEngines/<engine_id>`
    can successfully authenticate to dedicated GCS output buckets (e.g. `gs://agents-legal_agent-output`) with `roles/storage.objectAdmin` and Vertex AI RAG corpora (`/ragCorpora`) without granting any data access roles to the runtime service account (`sa-sgb-<agent-name>`), preserving the Zero-Data-Role invariant.
  - **mTLS DNS Trap Resolution**: Deploying engines with `--agent-identity` injects certificate-bound credentials that cause Google client libraries to redirect to `*.rep.mtls.googleapis.com` (which fails off the Agent Gateway with `ClientConnectorDNSError`). Live verification confirmed that configuring `GOOGLE_API_USE_MTLS_ENDPOINT=never` and `GOOGLE_API_USE_CLIENT_CERTIFICATE=false` in the container deployment environment suppresses mTLS redirection entirely, allowing outbound HTTPS calls to standard endpoints while retaining workload identity authentication.
  - **Directives for T31 and T34**:
    - **T31 (Per-Agent Infrastructure)**: Dedicated output buckets provisioned under `agents/<name>/infra/` must bind `roles/storage.objectAdmin` exclusively to the per-engine principal (`principal://agents.global.org-800773337081.system.id.goog/...`). Runtime service accounts must remain free of all data roles. Deployment configuration must mandate `GOOGLE_API_USE_MTLS_ENDPOINT=never`.
    - **T34 (Agent Tool Authentication & RAG)**: Tools accessing shared knowledge corpora (Vertex AI RAG / Discovery Engine) and writing to the engine's dedicated output bucket use the per-engine Agent Identity. Tools querying user-scoped corporate systems (SAP, user-restricted BigQuery views, personal files) must enforce fail-closed User-Delegated OAuth hopping (`ge_authorized_tool`).

### 11. Automated Gemini Enterprise Authorization CI/CD Task (`ensure_ge_authorization.py`)

To prevent manual drift and ensure that every agent's OAuth integration is correctly configured:
- In `sgb-dp-agents/pipelines/agent.yml`, before executing `agents-cli publish gemini-enterprise`, the pipeline executes an automated script (`scripts/ensure_ge_authorization.py`).
- The script retrieves the OAuth Client ID and Client Secret from Secret Manager, connects to the regional Discovery Engine endpoint (`eu-discoveryengine.googleapis.com`), and verifies or patches the agent's `serverSideOauth2` authorization resource with the canonical OAuth configuration (`access_type=offline`, `prompt=consent`, `response_type=code`).

## Alternatives Considered

### Alternative 1: Separate Platform Repository for Agent Infrastructure
- **Advantages**: Hard read and write separation between platform infrastructure and agent code; the platform pipeline cannot be triggered by agent changes at all.
- **Disadvantages**: The manifest contract then spans two repositories: the platform root must read `agent.yaml` files from another repository (checkout of a second repository in every plan, or a published manifest artifact), and a change that needs both a manifest and an infrastructure change requires coordinated pull requests. Adds one more repository, pipeline and service connection set while only one agent team exists.
- **Rejection Rationale**: Hard read restriction is not a current requirement. Path policies, path-triggered pipelines and sparse checkout give the needed protection. The manifest contract is designed so that `infra/` can move to its own repository later without changes for agent teams.

### Alternative 2: Template Repository per Agent Team
- **Advantages**: Each team owns a complete repository with its own permissions and pipeline; maximum team autonomy.
- **Disadvantages**: Platform infrastructure (central gateway, registry allowlist, egress IAM, app listings) is shared, so it would either be duplicated per repository or require cross-repository manifest collection. Templates drift after instantiation; fixes to the shared feedback library and the standard checks must be propagated to every repository. Contradicts ADR-007, which places all pro-code agents in `sgb-dp-agents`.
- **Rejection Rationale**: Shared platform concerns and mandatory shared libraries favour one repository with clear ownership boundaries.

### Alternative 3: `environments/<env>` Directories per Persona Standard
- **Advantages**: Matches the current `infra-engineer` and `qa-release` persona text without change.
- **Disadvantages**: Duplicates root code per environment (three copies for the app root in phase 0), allows dev and prod code to diverge, and is inconsistent with the direction already taken in `sgb-dp-data-modelling` (PR 17235).
- **Rejection Rationale**: Presented for explicit architect decision; recommended against.

## Consequences

### Positive
- **One place for all pro-code agents**: Shared library, standard checks and starter template apply to every agent without propagation.
- **Declarative self-service**: Agent teams request egress, MCP access and listings through a validated manifest instead of Terraform.
- **Reproducible delivery**: Checks, plans and applies run the same way locally and in Azure DevOps; prod receives only code that passed dev.
- **Recoverable MCP evolution**: MCP changes deploy as Cloud Run revisions with rollback to a named revision. A staged 0% canary rollout is not implemented.
- **Clean state ownership**: One root per concern, double management of `iap.egressor` removed.

### Negative
- **Visibility, not secrecy**: Agent teams can still read `infra/`; protection relies on review policies.
- **Cross-repository coordination**: MCP and agent changes that depend on each other need ordered merges (MCP first, then manifest).
- **External dependencies**: Pipelines cannot run until D2 to D4 are delivered; until then applies stay local through the wrapper.
- **Persona drift**: Until O6 is resolved, the persona text and the implemented layout disagree.

### Neutral
- The stdio MCP branch in the legal agent remains until a later canary change.

## Compliance with Platform Standards

| Source | Rule | How this decision complies |
| :--- | :--- | :--- |
| `architect-governance` | Google-native only; no GKE, no Apigee | Cloud Run for MCP, Agent Runtime for agents, Azure DevOps for CI/CD as established |
| `architect-governance` | IAM only to `grp-sgb-*` groups | Project and dataset IAM stays group-based, enforced by the pipeline IAM check; app-level entitlements are named users per [ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md); MCP and agent identities are service accounts or agent principals |
| `architect-governance` | Zero static keys, WIF + ADC | WIF service connections; local runs via ADC; secret scan in checks |
| `architect-governance` | arc42, MADR, Mermaid, no emojis | This ADR |
| `analytics-engineer` guardrail 3 | Agents are thin orchestrators | Manifest and shared libraries carry no business logic |
| `infra-engineer` | Modules under `infra/modules/` | `sgb-dp-agents/infra/terraform/modules/`, `sgb-dp-mcp/infra/modules/` |
| `infra-engineer` | `environments/dev`, `environments/prod` | Deviation: `tfvars/<env>` roots (Decision 9); personas to be updated (O6) |
| `infra-engineer` | Mandatory FinOps labels | Provider `default_labels` plus label check on plan JSON |
| `infra-engineer` | `develop` -> dev, `main` -> prod with approval | Branch model in Decision 6 |
| `qa-release` | fmt, validate, labels, secret hygiene, clean tree | Checks stage in Decision 6 |
| `qa-release` | Conventional Commits referencing work items; no `Co-Authored-By` lines | Applies to every commit in PR1 to PR5 |
| `qa-release` | Stop at `In Review` for human sign-off | Work items move to `In Review` after gates pass; closing to `Done` is a human decision |
| `AGENTS.md` rule 11, OKF | Progressive disclosure via `docs/index.md` | `sgb-dp-agents/AGENTS.md` stays small and points to `sgb-dp-platform/docs/index.md`; the scoped `AGENTS.md` for agent teams covers only the agent plane |

## Related Decisions

- **[ADR-007](ADR-007-open-knowledge-format-and-repository-architecture.md)**: This ADR refines ADR-007 and does not supersede it. It clarifies that `sgb-dp-agents` holds all pro-code agents as a monorepo with platform-owned infrastructure under `infra/`. Because Azure Repos cannot restrict read access per folder and does not evaluate `CODEOWNERS` natively, the ownership boundaries of ADR-007 are implemented as branch policies with path filters and required reviewers, path-triggered pipelines and sparse checkout. The MCP repository is `sgb-dp-mcp` (named `sgb-dp-mcp-servers` in ADR-007 and in the OKF repository architecture concept; a one-line correction is proposed).
- **[ADR-022](ADR-022-agent-gateway-posture.md)**: `gateway_attached` and `protected` in the manifest implement the gateway posture per engine (supersedes [ADR-013](ADR-013-detached-agent-gateway-posture.md)). The earlier rule that `gateway_attached: true` is mandatory in prod is retracted.
- **[ADR-018](ADR-018-agent-identity-gateway-mcp-iam.md)**: Supersedes the consumer contract of section 5 and defines per-engine IAM.
- **[ADR-024](ADR-024-a2a-agents-on-agent-runtime.md)**: A2A and A2UI agents use this pipeline (`a2a: true` per slot) and the Agent Identity data access of section 10, not Cloud Run.
- **[ADR-009](ADR-009-agent-platform-environments-isolation-and-promotion.md)**: Defines the environments, lifecycle phases and promotion gate that these pipelines implement.
- **[ADR-011](ADR-011-standard-agent-feedback-and-telemetry.md)**: Defines `libs/sgb_agent_monitoring` (formerly `sgb_agent_feedback`), the feedback sink module and the feedback-installed test run by `agent.yml`.
- **[ADR-014](ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)**: Replaces group-based sharing with per-environment `listing_users` named user lists.
- **[ADR-015](ADR-015-skills-first-architecture-and-continuous-evaluation.md)**: Establishes skills-first hierarchy and continuous evaluation principles for agent workloads.

## Sign-Off Requirements

This ADR is **Accepted** (`AB#57242`).

### Addendum (2026-12): Repo & Pipeline Reconciliation
- **Manifests (`§3`)**: `agent.yaml` schema v2 is enforced by `agent_check.py`/`tasks.py` (no separate `agent-manifest-spec.md`) and includes `agent_id`, `tools.connectors`, and `storage.roles`.
- **Apps & MCP (`§4–§5`)**: `apps-project` holds Gemini Enterprise apps and `ssg-agent-gateway-{dev,prod}`; live MCP services include `sgb-weld-inspection-report-mcp`.
- **Pipelines & Layout (`§6, §9, §10`)**: `pipelines/agent-delivery.yml`, `mcp-delivery.yml`, `model-sync.yml`, and `platform-probe.yml` (`v1.7.0+`/`v1.9.0`, [ADR-023](ADR-023-per-environment-pr-review-modes-and-human-override.md) `develop -> main`) supersede §6 Phase 0; Terraform uses `infra/environments/{dev,prod}.tfvars`; `agent_deploy.py` grants per-engine `principal://` bucket IAM dynamically (`AB#56075`).
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)

