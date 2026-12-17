---
type: ArchitectureChapter
title: "06. Runtime View"
---

# 06. Runtime View

## 6.1 Batch Ingestion Execution Flow

The batch ingestion runtime handles scheduled extraction from enterprise on-premises systems (e.g., SAP ECC) into BigQuery:

```mermaid
sequenceDiagram
    autonumber
    participant SCHED as Cloud Scheduler (CRON)
    participant CR_JOB as Cloud Run Job (Python Extractor)
    participant SEC as Google Secret Manager
    participant SAP as SAP System (Cloud VPN)
    participant GCS as GCS Landing Bucket (europe-west1)
    participant BQ as BigQuery Landing Dataset (EU)

    SCHED->>CR_JOB: POST /run (OIDC-Authenticated Trigger)
    CR_JOB->>SEC: Fetch SAP Technical User & Password
    SEC-->>CR_JOB: Return Encrypted Credentials
    CR_JOB->>SAP: Execute RFC/BAPI Read via Cloud VPN
    SAP-->>CR_JOB: Stream Raw Records (Batched)
    CR_JOB->>GCS: Write Snappy-Compressed Parquet<br>(gs://.../<table>/dt=YYYY-MM-DD/hh=HH/)
    CR_JOB->>BQ: Trigger BigQuery Load Job (Partition Overwrite)
    BQ-->>CR_JOB: Load Completed Successfully
    CR_JOB-->>SCHED: Exit 0 (HTTP 200 OK)
```

### Runtime Details
- **Idempotency**: Data is staged with Hive-style partition paths (`dt=YYYY-MM-DD/hh=HH/`). Reprocessing or retrying an ingestion run overwrites the specific target partition, ensuring zero duplicate records without requiring complex manual cleanup scripts.
- **Security**: Upstream SAP credentials reside in Secret Manager and are fetched dynamically at job launch using Cloud Run Service Account Application Default Credentials (ADC).

---

## 6.2 Dataform Transformation & Quality Pipeline

Data modeling runs serverless inside BigQuery, executing transformations and automated assertions:

```mermaid
sequenceDiagram
    autonumber
    participant RUNNER as Dataform Release Runner
    participant STAGING as BigQuery staging_*
    participant ASSERT as Dataform Assertion Engine
    participant MARTS as BigQuery mart_*
    participant SERVING as BigQuery serving_* (Authorized Views)
    participant CATALOG as Google Knowledge Catalog

    RUNNER->>STAGING: Compile SQLX & Materialize Staging Tables (Casting & Renaming)
    RUNNER->>ASSERT: Execute SQLX Assertions (Uniqueness, Non-null, Ranges)
    alt Assertion Fails
        ASSERT-->>RUNNER: Assertion Violated (e.g. negative margin count > 0)
        RUNNER->>RUNNER: Halt Execution Graph (Alert Cloud Monitoring)
    else Assertions Pass
        ASSERT-->>RUNNER: All Assertions Verified (0 Errors)
        RUNNER->>MARTS: Materialize Dimensional Data Marts
        RUNNER->>SERVING: Refresh Authorized Serving Views
        RUNNER->>CATALOG: Harvest Schema Lineage & Updated Metadata
    end
```

### Runtime Details
- **Quality Gates**: Assertions act as automated circuit breakers. If incoming raw data violates business rules (e.g., duplicate order line items or invalid currency codes), the pipeline halts before updating the domain marts, preventing corrupted data from entering consumer views or agent responses.

---

## 6.3 Conversational Agent Query Flow & User OAuth Delegation (ADR-016)

End users query analytical data and execute tool actions through Google Gemini Enterprise with fine-grained access control and end-user identity delegation:

```mermaid
sequenceDiagram
    autonumber
    actor USER as SGB Business User (@sgb-smit.group)
    participant GE as Google Gemini Enterprise (SSO)
    participant RE as Vertex AI Agent Engine (Reasoning Engine)
    participant AUTH as sgb_agent_auth (ADR-016 Delegated OAuth)
    participant MCP as Cloud Run v2 MCP Service (FastMCP)
    participant GCS as Cloud Storage / M365 Workspace
    participant BQ as BigQuery Authorized Serving View (serving)
    participant MASK as Dataplex Policy Tag Engine

    USER->>GE: Submit Natural Language Query
    GE->>RE: Dispatch Turn with session state (includes delegated OAuth auth_id)
    RE->>AUTH: Extract Delegated OAuth User Token (temp:auth_id)
    alt Token Missing or Expired
        AUTH-->>RE: Return AUTH_REQUIRED
        RE-->>GE: Prompt User with OAuth Consent Screen
        GE-->>USER: Render Authorization Prompt ("Autorisieren")
    else Valid Delegated Token Present
        AUTH-->>RE: Return Delegated Bearer Token
        opt Document / Workspace Action via Cloud Run MCP
            RE->>MCP: Call MCP Tool with X-Delegated-Authorization: Bearer token (+ Engine OIDC principal:// per ADR-018)
            MCP->>GCS: Read/write document or report artefact under Delegated User Identity
            MCP-->>RE: Return Tool Result Payload
        end
        opt Analytical Query via Direct Governed BigQuery Tool
            RE->>BQ: Execute Parameterized Query under Delegated User Identity
            BQ->>MASK: Evaluate Row-Level Access & Dataplex Policy Tags for User Identity
            alt User Has Restricted Tag Role
                MASK-->>BQ: Reveal Cleartext Values (e.g. Unit Margins, Purchase Costs)
            else Standard Domain Analyst
                MASK-->>BQ: Apply Data Masking (SHA-256 Hash or Null Mask)
            end
            BQ-->>RE: Return Authorized Dataset
        end
        RE->>RE: Synthesize Natural Language Answer
        RE-->>GE: Deliver Formatted Response
        GE-->>USER: Render Response in Gemini Enterprise Chat
    end
```

### Runtime Details & Dual-Path Authentication
- **Zero Service Account Fallback in Production**: Per [ADR-016](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md) (November 2026 Addendum), production Reasoning Engines enforce user identity delegation using per-agent, per-environment Discovery Engine Authorization resources (`sgb-ge-user-auth-<slug>` in dev and `sgb-ge-user-auth-<slug>-prod` in prod, with `sgb-ge-user-auth` retained only as the legacy dev exception for `sgb_contract_agent`). If the user has not completed the OAuth consent flow, the agent returns `AUTH_REQUIRED`, prompting Gemini Enterprise to present the authorization card. Downstream MCP services receive the user's token via `X-Delegated-Authorization: Bearer <token>` and operate within the user's data-plane entitlements.
- **Local Dev & CI Execution (`ADK_LOCAL_DEV`)**: In local development (`tasks.py eval`) and automated CI quality gates (`agent_check.py eval`), where no browser OAuth consent flow exists, `sgb_agent_auth` selects ADC / pipeline Service Account tokens at import time when `ADK_LOCAL_DEV=1`, exercising the live MCP client without bypassing security boundaries in production.

---

## 6.4 Deterministic CI/CD Deployment & WIF Token Exchange Flow (ADR-008)

### 6.4.1 Keyless Workload Identity Federation (WIF) Sequence

Traditional CI/CD pipelines store static service account keys in pipeline secret stores. The platform replaces static keys with **Workload Identity Federation (WIF)** over OpenID Connect (OIDC) implemented in `gcp/wif-auth.yml`:

```mermaid
sequenceDiagram
    autonumber
    participant ADO as Azure DevOps Agent
    participant OIDC as Azure DevOps OIDC Token Service
    participant STS as GCP Security Token Service (STS)
    participant IAM as GCP Workload Identity Pool (ado-pool)
    participant GCS as GCP Cloud Storage (Terraform State)

    ADO->>OIDC: Request OIDC JWT (System.AccessToken -> System.OidcRequestUri)
    OIDC-->>ADO: Return Ephemeral Azure DevOps JWT
    ADO->>STS: Exchange JWT via gcloud (WIF Credential Configuration)
    STS->>IAM: Validate Issuer, Subject, and Audience Claims
    IAM-->>STS: Issue Short-Lived GCP Federated Access Token
    STS-->>ADO: Authenticated GCP Identity Active (/tmp/gcp_wif_credentials.json)
    ADO->>GCS: Read/Write Terraform State via Authenticated Token
```

### 6.4.2 Six-Stage Pipeline Execution Sequence

All infrastructure and application code is deployed via the centralized Azure DevOps template:

```mermaid
sequenceDiagram
    autonumber
    actor DEV as Engineer
    participant PR as Azure DevOps PR Gates
    participant CHK as Stage 0: Checks (Checkov / Gitleaks)
    participant PRV as Stage 2: PR Validation (Speculative Plan)
    participant PRE as Stage 1: Pre-Flight (GCS State / APIs)
    participant DEV_STG as Stage 3: Deploy Dev
    participant PLN as Stage 4: Plan Prod (Encrypted tfplan)
    actor SEC as Architecture Approver
    participant APP as Stage 5: Apply Prod

    DEV->>PR: Open Pull Request to main
    PR->>CHK: Trigger Code Formatting, tflint, Gitleaks & Checkov
    CHK-->>PR: Security Checks Pass
    PR->>PRV: Generate Speculative Terraform Plan (Dev & Prod)
    PRV-->>PR: Post Plan Summary to PR Thread for Peer Review
    SEC->>PR: 4-Eyes Review & Merge PR to main
    PR->>PRE: Run Pre-Flight (Verify GCS State Buckets & APIs)
    PRE->>DEV_STG: Plan & Auto-Apply Infrastructure to Dev Projects
    DEV_STG->>PLN: Generate Authoritative Prod Execution Plan
    PLN->>PLN: Stage Plan Artifact: tfplan-prod-attempt-1
    PLN->>SEC: Request Azure DevOps Environment Sign-off
    SEC->>APP: Grant Manual Deployment Approval
    APP->>APP: Execute: terraform apply tfplan-prod-attempt-1
    APP-->>DEV: Production Successfully Updated
```

| Stage | Identifier | Trigger Condition | Key Tasks | Gate / Output |
| :--- | :--- | :--- | :--- | :--- |
| **Stage 0** | `Checks` | All PRs and commits to `main` | `fmt`, `tflint`, Gitleaks, Checkov SAST | Fast-fail blocking on policy failures. |
| **Stage 1** | `Pre_Flight` | Depends on Stage 0 (`main` branch) | Branch verification, API & GCS state bucket bootstrap | Validation token passed to downstream stages. |
| **Stage 2** | `PR_Validation` | Pull Requests only (`System.PullRequest.PullRequestId`) | Speculative `terraform plan` | Plan markdown summary attached to PR. |
| **Stage 3** | `Deploy_Dev` | `main` branch push (`enableDev: true`) | Dynamic init, automated `terraform apply` (`platform-infra-dev` / `agentic-apps-dev`) | Development environment updated immediately. |
| **Stage 4** | `Plan_Prod` | `main` branch push (following dev or standalone) | Production plan, Checkov JSON plan scan | Encrypted binary artifact: `tfplan-prod-attempt-N`. |
| **Stage 5** | `Apply_Prod` | Depends on Stage 4 | Manual 4-eyes approval gate (`platform-infra-prod` / `agentic-apps-prod`), deterministic apply | Production state updated strictly from staged artifact. |

### 6.4.3 Agent Deployment Pipeline Sequence (`pipelines/agent-delivery.yml`)

Pro-Code Agents in `sgb-dp-agents` are validated, evaluated, deployed to Vertex AI Agent Engine, granted per-engine WIF IAM bindings ([ADR-018](../03-decisions/ADR-018-agent-identity-gateway-mcp-iam.md)), verified, and published to Gemini Enterprise through the centralized `pipelines/agent-delivery.yml` template. The consumer entry is `sgb-dp-agents/.azuredevops/azure-pipelines.yml` (pipeline 140) with the run fields `agentName`, `environmentName` (`dev` | `prod`), `slot`, `action` (`deploy` | `rollback` | `retire`), `rollbackEngine` (default `'none'`), and `retireEngine` (default `'none'`):

```mermaid
sequenceDiagram
    autonumber
    actor DEV as Agent Developer
    participant ADO as Azure DevOps (pipelines/agent-delivery.yml)
    participant RE as Vertex AI Agent Engine (dev / prod)
    participant MCP as Cloud Run MCP & Gateway IAM
    participant GE as Gemini Enterprise App (dev / prod)
    participant REG as Google Cloud Agent Registry
    actor APP as Prod Approver

    DEV->>ADO: Open PR or Merge to main (agents/<name>/**)
    ADO->>ADO: Stage 1 (Validate): Check agent.yaml, env isolation, 2-stage non-root Dockerfile, ruff, pytest, Gitleaks, eval_scorecard.py static checks (ADR-017)
    ADO->>ADO: Stage 2 (Eval): Run trajectory & scorecard evaluations (tests/eval/<agent_name>.evalset.json via WIF in ssg-prj-agents-dev)
    alt CLEAR_PASS on PR or Merge to main (Deploy Dev)
        ADO->>RE: Stage 3 (Deploy_Dev): Build image & deploy to Vertex AI Agent Engine (agents-cli --agent-identity)
        ADO->>MCP: Grant engine WIF principal:// runtime roles, roles/iap.egressor (ssg-prj-agent-apps-prod) & roles/run.invoker (declared MCPs)
        ADO->>GE: Publish/update agent listing in Dev Gemini Enterprise App & sync OAuth
        ADO->>REG: Register agent metadata & sync egress_hostnames from agent.yaml
        ADO->>MCP: Verify gateway attachment (only if gateway_attached: true) & live JSON-RPC 2.0 tools/list probe
        ADO->>RE: Smoke test: one live stream_query to the deployed engine
        ADO->>APP: Pause at Stage 4 (Deploy_Prod) Environment Approval Gate (agentic-apps-prod)
        APP->>ADO: Approve Production Release (4-eyes check verified via check-approval)
        ADO->>RE: Deploy to Prod Vertex AI Agent Engine (ssg-prj-agents-prod, gateway_attached per manifest, ADR-022)
        ADO->>MCP: Grant Prod engine WIF principal:// runtime roles, roles/iap.egressor & roles/run.invoker
        ADO->>GE: Publish/update agent listing in Prod Gemini Enterprise App (bound to listing_users)
        ADO->>REG: Register Prod agent metadata & sync egress_hostnames
        ADO->>MCP: Verify Prod gateway attachment (only if gateway_attached: true), live MCP tools/list probe & prod feedback salt
        ADO->>RE: Smoke test: one live stream_query to the deployed engine
    else Manual Emergency Rollback (action: rollback, rollbackEngine != 'none')
        DEV->>ADO: Trigger pipeline with action=rollback, environmentName, rollbackEngine
        ADO->>MCP: Re-assert WIF principal:// runtime roles, roles/iap.egressor & roles/run.invoker on target engine
        ADO->>GE: Repoint Gemini Enterprise listing to the named healthy Engine ID (recorded as the slot's engine in GCS state)
        ADO->>RE: Verify gateway/MCP readiness and smoke-test the restored engine
    end
```

### 6.4.3a Rollback note (agents)

Deploys update a slot's engine in place; the engine ID is kept in `gs://ssg-tf-state-agents-<env>/agent-engines/<agent>/<slot>.json`. `action: rollback` therefore only applies when an earlier engine still exists. A bad deploy of the current engine is undone by running the pipeline on the last good commit.

### 6.4.4 MCP Server Deployment Pipeline Sequence (`pipelines/mcp-delivery.yml`)

Remote MCP servers in `sgb-dp-mcp` are tested, packaged once as non-root containers, rolled out to Cloud Run v2 Services, health-checked and registered in the Agent Registry through `pipelines/mcp-delivery.yml`. The consumer entry is `sgb-dp-mcp/.azuredevops/azure-pipelines.yml` (pipeline 147). The Cloud Run service itself (service account, IAM, PSC, Secret Manager references, scaling) is owned by the infrastructure pipeline (`sgb-dp-mcp/pipelines/infra.yml` → `pipelines/terraform.yml`, `module.mcp_service`); the delivery pipeline owns only the running image. `module.mcp_service` ignores changes to the container image, so an infrastructure apply never reverts a rollout.

```mermaid
sequenceDiagram
    autonumber
    actor DEV as MCP Developer
    participant ADO as Azure DevOps (pipelines/mcp-delivery.yml)
    participant AR as GCP Artifact Registry (europe-west1)
    participant CR as Cloud Run v2 Service (dev / prod)
    participant REG as Google Cloud Agent Registry
    actor APP as Prod Approver

    DEV->>ADO: Open PR or Merge to main (mcp/<name>/**)
    ADO->>ADO: Stage 1 (Validate): Check mcp.yaml (incl. Gate 1b named-user IAM per ADR-014), 2-stage non-root Dockerfile (UID 65532), ruff, pytest, schema diff, Gitleaks
    ADO->>ADO: Stage 2 (Build): Build image once, Trivy scan (PRs stop here)
    alt Merge to main
        ADO->>AR: Push image tagged <git-sha> to ssg-prj-agents-dev/mcp-servers (no mutable latest)
        ADO->>CR: Stage 3 (Deploy_Dev): Deploy new revision with the image digest (gcloud run deploy)
        ADO->>CR: Probe /healthz; on failure shift traffic back to the previous revision and fail
        CR-->>ADO: Return exact Cloud Run FQDN (<service>-<hash>-ew.a.run.app)
        ADO->>REG: Register MCP server & exact FQDN in Dev Agent Registry
        ADO->>APP: Pause at Stage 4 (Deploy_Prod) approval on ADO environment agentic-apps-prod
        APP->>ADO: Approve Production Release (4-eyes check verified via check-approval)
        ADO->>AR: Copy the same digest to ssg-prj-agents-prod/mcp-servers (no rebuild)
        ADO->>CR: Deploy prod revision with that digest, probe /healthz, auto traffic-back on failure
        ADO->>REG: Register Prod MCP server & exact FQDN in Prod Agent Registry
    else Manual rollback (action: rollback)
        DEV->>ADO: Run with action=rollback, environmentName, optional revision
        ADO->>CR: Shift 100% traffic to the previous (or named) revision, probe /healthz
    end
```

### 6.4.5 Autonomous Two-Axis Antigravity PR Review Agent & Evaluation Quality Gates (AB#55772 / ADR-017 / ADR-023)

Every Pull Request across the 6 platform repositories undergoes an automated two-axis review executed by the Autonomous Antigravity PR Review Agent (`pipelines/steps/antigravity-pr-review.yml` and `agents/scripts/pr_review_agent.py`), governed by per-environment review modes ([ADR-023](../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md)), and by the [ADR-017](../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md) 3-pillar evaluation scorecard (`eval_scorecard.py`), which is part of the agent repository quality gate and not of the PR review. Both are summarized as crosscutting concepts in §8.7.

```mermaid
sequenceDiagram
    autonumber
    actor DEV as Platform / Agent Engineer
    participant ADO as Azure DevOps CI (Build Validation)
    participant PRE as Pre-Flight Gate ($0 Stdlib)
    participant WIF as GCP WIF (sa-ado-pr-reviewer)
    participant REV as Antigravity Review Agent (Vertex AI)
    participant REST as Azure DevOps REST API
    actor HUMAN as Escalation Reviewer

    DEV->>ADO: Submit Pull Request with AB#ID work item link
    ADO->>PRE: Run Phase 1 Pre-Flight Check (under 2s, $0 AI cost)
    alt Review Mode off / Draft PR / Superseded Commit / Missing AB# / Noise Diff
        PRE-->>ADO: Set SKIP_PR_REVIEW_WIF=true (Short-circuit)
    else Bounded Non-Trivial Pull Request Diff
        ADO->>WIF: Phase 2 Authenticate via Keyless WIF (Vertex AI in eu)
        ADO->>REV: Launch Single-Pass Review (google-antigravity==0.1.23, gemini-3.5-flash)
        REV->>REST: Fetch AB#ID Work Item (Business Need, To Do, DoD)
        REV->>REV: Single bounded pass: standards axis (diff vs .agents/skills/code-review/custom/rules.md) and spec axis (acceptance criteria of AB#ID)
        Note over ADO,REV: Background loop refreshes the Azure DevOps OIDC token during the run
        REV->>REV: Evaluate Deterministic Clarity Matrix Verdict
        alt CLEAR_PASS (0 violations, spec satisfied, no protected paths)
            REV->>REST: Post closed summary thread & vote APPROVED (+10)
            REV-->>ADO: Publish verdict & allow Dev Auto-Deploy
        else CLEAR_FAIL (hard_violation or spec_defect)
            REV->>REST: Post active inline threads & summary (vote reset to 0)
            REV-->>ADO: Mandatory (prod): fail CI (exit 1); Advisory (dev): pass CI (exit 0, override via resolved thread)
        else AMBIGUOUS_ESCALATE_HUMAN (protected paths / ambiguity)
            REV->>REST: Post Human Escalation Brief, assign reviewer (vote 0)
            REV-->>ADO: Gate auto-deploy (NeedsHumanDevDeployConfirm), require human sign-off
            HUMAN->>ADO: Review and approve escalation
        end
    end
```

#### Clarity Matrix Triage & Quality Gate Details
1. **Two-Axis Autonomous Review Architecture**:
   - **Standards Reviewer**: Statically and semantically analyzes git diffs against platform engineering rules (`no-workarounds`, pre-review `deslop`, behavioral test oracles, zero-trust security, and FinOps labeling). Violations are categorized as deterministic `hard_violation` (blocks build in `mandatory` mode) or `judgement_call` (triggers escalation).
   - **Spec Reviewer**: Retrieves the backing Azure DevOps work item (`AB#<id>`) via REST API, validating completeness across `Business Need`, `To Do`, and `Definition of Done`. Tickets missing required sections are classified as `underspecified`, triggering mandatory human escalation.
2. **Deterministic Clarity Matrix & Per-Environment Modes ([ADR-023](../03-decisions/ADR-023-per-environment-pr-review-modes-and-human-override.md))**:
   - **Modes**: `off` skips review at `$0` (`SKIPPED_OFF`), `advisory` (default on `develop` / `dev` PRs) posts findings with `exit 0` and PR status `succeeded` so human reviewers can override by resolving threads with a short one-line rationale, and `mandatory` (default on `main` / `prod` PRs) fails CI (`exit 1`) on `CLEAR_FAIL`.
   - `CLEAR_PASS`: Diff introduces zero standards violations, satisfies the work item specification, and modifies no protected governance files. The agent automatically casts an approving vote (`10`), posts a closed summary markdown thread, and allows dev auto-deployment.
   - `CLEAR_FAIL`: Hard violation detected or core specification unmet. The agent posts active inline diff comments and a failure summary (resetting its vote to `0`). In `mandatory` mode, it fails the CI step (exit code `1`) and sets PR status `failed`; in `advisory` mode, it keeps CI green (`exit 0`, PR status `succeeded`) and sets `NeedsHumanDevDeployConfirm=true` for dev preview deploys.
   - `AMBIGUOUS_ESCALATE_HUMAN`: Triggered when protected governance paths are modified (`infra/locals.tf`, `infra/workload_identity.tf`, `docs/adrs/**` / `docs/03-decisions/**`, `.azuredevops/**`, `pipelines/**`, `.agents/skills/code-review/**`), when the work item is underspecified, or when trade-offs require human judgment. The agent posts a structured Human Escalation Brief, gates automated dev deployment (`NeedsHumanDevDeployConfirm`), and assigns a designated reviewer.
3. **Execution Runtime & Cost Optimization**:
   - Phase 1 pre-flight evaluation executes in standard Python 3.12 without external packages (< 2 seconds), short-circuiting `off` mode, draft PRs, superseded commits, missing/blank work items, and noise commits before WIF authentication or Vertex AI model calls.
   - Phase 2 runs in a bounded single-pass execution (`model: gemini-3.5-flash`, `timeoutSeconds: 300`, `maxDiffChars: 32000`, `maxFileDiffLines: 300`, `maxToolCalls: 5`, `ModelAPIRetryConfig(max_retries=2)`) using `google-antigravity==0.1.23` and `pydantic==2.10.6` backed by `sa-ado-pr-reviewer@ssg-prj-agent-apps-prod.iam.gserviceaccount.com` on Vertex AI (`eu` / `ssg-prj-agents-dev`) with automatic OIDC token refresh and sensitive token redaction.
4. **ADR-017 Three-Pillar Evaluation Scorecard (`eval_scorecard.py`)**: Part of the agent repository quality gate (`agent_check.py`), not of the PR review. The headline pillars and platform default floors are:
   - **Pillar 1: Factual Correctness & Groundedness** (default floor `0.85`).
   - **Pillar 2: Tool Calling & Extraction Precision** (default floor `0.90`).
   - **Pillar 3: Semantic Completeness & Policy Compliance** (default floor `0.80`).
   - Backed by `safety_floor` `1.00`, `composite_score` of at least `0.85`, deterministic `expect` invariants and a baseline regression tolerance of `-0.05` (`REGRESSION_TOLERANCE`). See §8.7.2.

---

### 6.4.6 Platform Alerting, Scheduled Availability Probes & FinOps Anomaly Detection (AB#56076 / ADR-028)

Operational observability runs strictly out-of-band so live user queries and batch transformations incur zero added latency ([ADR-028](../03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md), [`runbooks/platform-alerts.md`](../04-governance-operating-model/runbooks/platform-alerts.md)):

1. **Cloud Monitoring Log Metrics & Policies**: Workload Terraform configurations in `sgb-dp-agents` (`agent_reasoning_engine_errors`), `sgb-dp-mcp` (`mcp_cloud_run_5xx`, `mcp_probe_and_readiness_failures`), `sgb-dp-data-modelling` (`dataform_workflow_invocation_failures`, `dataform_assertion_action_failures`), and `sgb-dp-data-integrations` evaluate metadata-only log/request metrics (`0` prompt, response, or row payloads) and route real-time incidents to corporate group email channels (`grp-sgb-platform-engineers@sgb-smit.group` / `grp-sgb-data-engineers@sgb-smit.group`).
2. **Scheduled Keyless Webhook Probes**: Azure DevOps cron pipelines authenticate via 1-to-1 read-only WIF identities to post `[DEV]` and `[PROD]` alerts to the `SGB Platform Alerts` Google Chat space (`spaces/AAQAcJVsT5g`):
   - `sgb-dp-agents-probe` (`prod`, `sa-ado-probe-prod`) and `sgb-dp-agents-probe-dev` (`dev`, `sa-ado-probe-dev`) verify Reasoning Engine OAuth-gate responses without user tokens and Cloud Run MCP `Ready`, kill-switch, and `tools/list` contracts every hour (`08:00` daily summary).
   - `sgb-dp-finops-anomaly` (`09:00 UTC`, `sa-ado-finops-probe`) queries `serving.finops_daily_costs` (`EU`) across all 7 platform projects using a dual-guard threshold (`+50%` over 7-day rolling average AND `+EUR 20.00` floor, skipping delayed export dates).
3. **Isolated PR Review Reminders**: `sgb-dp-pr-review-notify` queries active non-draft Azure DevOps PRs across the 6 repositories (`job.uses.repositories`) and posts exclusively to `GCHAT_WEBHOOK_PR_REVIEWS` (failing closed if equal to `GCHAT_WEBHOOK_PLATFORM_ALERTS`).

---

## 6.5 Error Handling & Recovery

| Failure Mode | Detection Mechanism | Automated Recovery Action | Manual Escalation Procedure |
| :--- | :--- | :--- | :--- |
| **SAP Extraction Timeout / Failure** | Cloud Run Job non-zero exit code; `dlt` `cardsV2` table webhook and scheduled `sgb-dp-data-probe`. | Cloud Scheduler retries with exponential backoff; watermark prevents partial overwrite. | On-call engineer inspects Cloud Run execution logs, `prelanding_sap._table_refresh_status`, and SAP Datasphere connectivity (`runbooks/platform-alerts.md`). |
| **Dataform Assertion Failure** | `dataform_assertion_action_failures` / `dataform_workflow_invocation_failures` metric and scheduled Dataform probe; execution halted. | Downstream mart tables are not updated; existing marts remain live and uncorrupted. | Data engineer inspects `staging_assertions` anomalies and coordinates upstream corrections with ERP operations. |
| **Terraform Apply Drift / Failure** | Azure DevOps pipeline stage failure; exit code 1. | Pipeline aborts immediately; state locks are preserved in GCS. Plan artifact prevents partial drift. | Engineer inspects Azure DevOps execution logs, remediates underlying IAM or resource conflict, and retries pipeline. |
| **Agent / MCP Unavailability or 5xx** | Hourly `sgb-dp-agents-probe(-dev)` Google Chat alert and Cloud Monitoring `agent_reasoning_engine_errors` / `mcp_cloud_run_5xx` email alert. | Cloud Run v2 and Vertex AI Agent Engine autoscale healthy revisions; `mcp-delivery.yml` auto-shifts traffic back on failed rollout. | Follow [`runbooks/platform-alerts.md`](../04-governance-operating-model/runbooks/platform-alerts.md): inspect Cloud Logging metadata filter or use `rollback` action in the delivery pipeline. |
| **Daily Project Spend Spike** | `sgb-dp-finops-anomaly` (`09:00 UTC`) dual-guard breach (`+50%` vs. 7d avg and `>= EUR 20` delta) on `serving.finops_daily_costs`. | Delayed billing exports skip cleanly (`skipped_missing_export`) without false positives. | Inspect project/SKU breakdown in `serving.finops_daily_costs` and Looker Studio FinOps report ([ADR-005](../03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)). |
