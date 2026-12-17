---
type: ArchitectureDecision
title: "ADR-016: Gemini Enterprise User OAuth Delegation, Dual-Path Authentication, and Mandatory MCP Authorization"
status: stable
---

# ADR-016: Gemini Enterprise User OAuth Delegation, Dual-Path Authentication, and Mandatory MCP Authorization

## Status
Accepted - 2026-10 (AB#54694)

## Deciders
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)
- Emerson Navarro (`extern.emerson.navarro@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)

## Category
Security & AI Architecture / Agent Platform / Access Control

## Related Decisions
- **ADR-010**: Agents Monorepo, MCP Repository Split, and Delivery Pipelines (§3 Agent Manifest `schema_version: 1.2`, §10 End-User Identity Delegation)
- **docs/02-architecture/08_crosscutting_concepts.md**: §8.6.2 Declarative Agent Manifest (`agent.yaml`)
- **ADR-014**: Named-User Sharing Model for Gemini Enterprise Agent Listings

---

## 1. Context and Problem Statement

Pro-code agents built in the SGB Agent Factory (`sgb-dp-agents`) and published to Gemini Enterprise (`ssg-prj-agent-apps-prod`) invoke downstream Model Context Protocol (MCP) services hosted on Cloud Run (`sgb-dp-mcp`, e.g., `sgb-docx-templater-mcp`) as well as Google Cloud APIs (Cloud Storage, BigQuery, Discovery Engine).

Per **ADR-010 §10**, MCP services that read or write user-scoped artefacts (such as generated Word contract review reports in Cloud Storage) must execute data-plane operations under the **signed-in human user's delegated OAuth identity** (`X-Delegated-Authorization: Bearer <access_token>`), never silently under the Reasoning Engine's ambient service account.

However, two operational problems emerged when deploying pro-code agents to Gemini Enterprise:

1. **Missing Gemini Enterprise OAuth Consent Flow in Production/Dev Listings**:
   - While `sgb_agent_auth` (`libs/sgb_agent_auth`) and `sgb_contract_agent` enforced fail-closed token extraction (`AUTH_REQUIRED`), the shared Discovery Engine `Authorization` resource was not yet provisioned and wired into `GE_USER_AUTHORIZATION` (`agent_deploy.py`), and `user_authorization: true` was not enforced for agents wrapping MCP servers. Consequently, Gemini Enterprise never prompted users with an `"Authorize"` / `"Autorisieren"` consent screen and never injected `temp:<auth_id>` into the ADK session state.
2. **Automated CI Pipeline Evaluation & Local Development Execution**:
   - In local development (`adk run` / `tasks.py eval`) and in the Azure DevOps CI delivery pipeline (`agent_check.py eval`), there is no interactive Gemini Enterprise UI to perform a browser OAuth consent flow or inject `temp:<auth_id>` into session state.
   - Evals and local runs still need to exercise the real end-to-end tool and MCP client path (passing a valid Bearer token through `X-Delegated-Authorization` to the MCP service so the service account or developer ADC goes through the MCP client and writes to the dev bucket).

We need a standardized, platform-wide architecture across the entire Agent Factory (`sgb-dp-agents` and `sgb-dp-pipeline-templates`) that:
- Provisions and binds the shared Google OAuth 2.0 Web Client and Discovery Engine `Authorization` resource (`sgb-ge-user-auth`).
- Implements **two explicit authentication paths** selected at import time via a single environment flag (`ADK_LOCAL_DEV`), ensuring local/CI runs use ADC / pipeline Service Account tokens while deployed Reasoning Engines strictly enforce human-in-the-loop Gemini Enterprise OAuth consent with zero service-account fallback.
- Enforces via static CI gates (`tasks.py check` / `agent_check.py`) that **every pro-code agent must enable `user_authorization: true`** across all configured deployment slots.

---

## 2. Decision

### 2.1 Shared OAuth 2.0 Client & Discovery Engine Authorization Resource

The platform provisions a single shared Google OAuth 2.0 Web Client in `ssg-prj-agent-apps-prod` (`111908506219`) for Gemini Enterprise user delegation across all Agent Factory agents:

| Component | Identifier / Location | Purpose |
|---|---|---|
| **OAuth 2.0 Web Client ID** | `111908506219-77gali5130qm85vvvkcj47b1mng9qiu4.apps.googleusercontent.com` | Google OAuth client registered with redirect URI `https://vertexaisearch.cloud.google.com/oauth-redirect` |
| **Secret Manager Secret** | `projects/111908506219/secrets/ge-oauth-client` | Stores the Google OAuth Web Client JSON (`client_id`, `client_secret`, `auth_uri`, `token_uri`, `redirect_uris`). Readable by `sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com` and `sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com` (`roles/secretmanager.secretAccessor`, codified via authoritative `google_secret_manager_secret_iam_binding` in `sgb-dp-platform/infra/service_accounts.tf`, `AB#55648`) |
| **Discovery Engine Authorization** | `projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth` | Regional (`eu`) Discovery Engine `serverSideOauth2` authorization resource bound to Gemini Enterprise agent listings via `--authorization-id` |
| **Authorized Scopes (`GE_USER_SCOPES`)** | `openid`, `email`, `profile`, `https://www.googleapis.com/auth/cloud-platform`, `https://www.googleapis.com/auth/devstorage.read_write` | Requested with `access_type=offline&prompt=consent&response_type=code` so Gemini Enterprise holds a refreshable token on the user's behalf |

During CI publish (`agent_deploy.py publish --run`) or via `scripts/ensure_ge_authorization.py`, the pipeline idempotently synchronizes `projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth` from `projects/111908506219/secrets/ge-oauth-client` (`GET` -> `404 POST ?authorizationId=sgb-ge-user-auth` or `200 PATCH ?updateMask=serverSideOauth2`) before registering the agent in Gemini Enterprise.

#### Rationale & Security Guardrails for `GE_USER_SCOPES` (`cloud-platform` + `devstorage.read_write`)
1. **Why `cloud-platform` is included alongside `devstorage.read_write`**:
   - While `sgb-docx-templater-mcp` only requires `devstorage.read_write` to write generated `.docx` artefacts to Cloud Storage, the single platform-wide Discovery Engine `Authorization` resource (`sgb-ge-user-auth`) is shared across all Agent Factory agents, including agents that invoke Discovery Engine (`vertexaisearch`), BigQuery (`bigquery`), and Vertex AI RAG APIs under the end user's identity, which require `https://www.googleapis.com/auth/cloud-platform`.
2. **Mandatory Downstream MCP Server Guardrails**:
   - Because an `X-Delegated-Authorization` Bearer token from a privileged user (e.g., a member of `grp-sgb-platform-engineers@sgb-smit.group` or `grp-sgb-data-engineers@sgb-smit.group`) carries their GCP IAM permissions under the `cloud-platform` scope, **all MCP servers receiving `X-Delegated-Authorization` must be first-party governed services deployed from `sgb-dp-mcp`**.
   - Downstream MCP servers must **never** log, persist to disk/database, or forward raw `X-Delegated-Authorization` Bearer tokens to external or third-party endpoints, and must scope data-plane operations strictly to their configured target resource (e.g., `OUTPUT_BUCKET_NAME`).

---

### 2.2 Structural Import-Time Split Between Local Dev (`ADK_LOCAL_DEV=1`) and Gemini Enterprise Production

There is **zero in-band runtime fallback** inside `libs/sgb_agent_auth` (`ge_authorized_tool.py`) or inside any production tool function:

- `GeminiEnterpriseUserAuthorizedTool.run_async()`, `get_delegated_access_token()`, `DelegatedUserCredentials`, and `require_user_oauth_before_model_callback()` **never** call `get_local_bearer_token()` or `google.auth.default()`. If no delegated OAuth token is present in session state, they immediately return `None` / `response_for_auth_required` (or raise `RefreshError` on `DelegatedUserCredentials`).
- Instead, each agent's `agent.py` selects its `_llm`, `_tools`, and `before_model_callback` **once at module import time** based on `is_adk_local_dev()`:

```python
_ADK_LOCAL_DEV = is_adk_local_dev()

if _ADK_LOCAL_DEV:
    _llm = Gemini(model=_MODEL, base_url=_BASE_URL)
    _tools = [do_x_local, build_docx_mcp_toolset_local(), ...]
else:
    _llm = Gemini(
        model=_MODEL,
        base_url=_BASE_URL,
        client_kwargs={"credentials": DelegatedUserCredentials()},
    )
    _tools = [
        GeminiEnterpriseUserAuthorizedTool(func=_do_x_ge, ...),
        build_docx_mcp_toolset(),
        ...,
    ]
```

```mermaid
flowchart TD
    ImportTime["Module Import Time (agent.py)"] --> CheckFlag{"is_adk_local_dev()?"}
    CheckFlag -- "True (Local Dev / CI Eval Only)" --> RegisterLocal["Register Local Toolset & Default Gemini Client (Uses Developer ADC / WIF SA)"]
    CheckFlag -- "False (Deployed Reasoning Engine in GE)" --> RegisterGE["Register GeminiEnterpriseUserAuthorizedTool(_ge) & DelegatedUserCredentials"]
    RegisterGE --> RuntimeTurn["Runtime Turn in Gemini Enterprise"]
    RuntimeTurn --> CheckToken{"Delegated Token in Session State (temp:sgb-ge-user-auth)?"}
    CheckToken -- "Present" --> ExecuteAsUser["Execute Vertex AI LLM + Tools/MCP Strictly as End User (Zero SA Fallback)"]
    CheckToken -- "Missing" --> FailClosed["Block Immediately: Return Authorization Required Prompt (Never Reaches ADC/SA)"]
```

#### Path 1 — Local Development & CI Pipeline Evaluation (`ADK_LOCAL_DEV=1` at Import Time)
- **When active**:
  - Automatically injected by `tasks.py eval` and `agent_check.py eval` into the `adk eval` subprocess environment (`ADK_LOCAL_DEV=1`).
  - Optionally set by developers in their local shell or local `.env` during `adk run` / `adk web`.
  - **Explicitly forbidden in `deploy/*.env`** (`_check_env_files` in `agent_check.py`) and **explicitly stripped** when staging `.env` for Vertex AI Agent Runtime deployment (`_stage_for_agents_cli` in `agent_deploy.py`), guaranteeing that deployed Reasoning Engines never import the `_local` branch.
- **How it works**:
  - Local-dev tool functions (e.g., `generate_contract_review_reports_local`, `build_docx_mcp_toolset_local`) call `local_dev_auth_headers()` -> `get_local_bearer_token()`, which mints a token via `google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])` (or `gcloud auth`).
  - In Azure DevOps CI (`agent_check.py eval`), `google.auth.default()` resolves to the Workload Identity Federation pipeline service account (`sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com`). Its OAuth access token is passed through the agent's MCP client (`X-Delegated-Authorization: Bearer <sa_token>`) to the Cloud Run MCP server (`sgb-docx-templater-mcp`) to write test artefacts to the dev output bucket.
- **Evaluation Standard Alignment**: Path 1 serves as the authoritative execution path for both fast pre-deploy gating (`tasks.py eval <name>`) and full multi-turn benchmark evaluations (`tasks.py eval <name> --full`) defined in **ADR-017**.

#### Path 2 — Production & Dev Gemini Enterprise Runtime (`ADK_LOCAL_DEV` Unset)
- **Registration time**:
  - Every agent declares `user_authorization: true` unconditionally on every configured slot (`dev.live`, `prod.live`) in `agent.yaml` (`schema_version: 1.2`, ADR-010 §3), and `templates/agent/agent.yaml` defaults `user_authorization: true` on all slots.
  - During `deploy`, `_stage_for_agents_cli` injects `AUTH_ID=sgb-ge-user-auth` into the container's `.env` (and strips any `ADK_LOCAL_DEV` entry).
  - During `publish`, `agent_deploy.py` passes `--authorization-id projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth` to `agents-cli publish gemini-enterprise`, and then explicitly `PATCH`es `authorizationConfig` on the Discovery Engine agent listing (`_set_listing_agent_authorization`) to set **both** `agentAuthorization` and `toolAuthorizations`.
- **Consent time (Human-in-the-Loop on First Turn)**:
  - Because `agentAuthorization` is bound on the listing alongside `toolAuthorizations`, Gemini Enterprise prompts the user for OAuth consent (`"Authorize"` / `"Autorisieren"`) **immediately when opening the agent / sending the first message (e.g., `"Hello"`)**, before any LLM or tool invocation executes. Once the user grants consent, Gemini Enterprise stores and refreshes the user's OAuth token.
- **Runtime (Both Vertex AI `Gemini` LLM Calls & Tool Calls Bound to User, Zero Service-Account Fallback)**:
  - On every turn, Gemini Enterprise injects the user's fresh access token into ADK session state under `temp:sgb-ge-user-auth` and into the Reasoning Engine invocation payload (`authorizations` / `request_json`, captured by `reasoning_engine_adapter.py`).
  - **LLM Invocation (`DelegatedUserCredentials` + `require_user_oauth_before_model_callback`)**:
    - In the production branch (`not _ADK_LOCAL_DEV`), every agent initializes `Gemini(..., client_kwargs={"credentials": DelegatedUserCredentials()})` and wires `require_user_oauth_before_model_callback` in `before_model_callback`.
    - Before every Vertex AI `generateContent` request, `require_user_oauth_before_model_callback` resolves the user's delegated OAuth token and activates it in the request's async `ContextVar` (`_CURRENT_USER_ACCESS_TOKEN`). `DelegatedUserCredentials` attaches `Authorization: Bearer <user_token>` to the Vertex AI model call so LLM usage and audit logs are attributed to the human user rather than the Reasoning Engine's ambient service account.
    - If no user token is present, `require_user_oauth_before_model_callback` blocks the model call and returns an immediate authorization prompt.
  - **Tool & MCP Invocation (`GeminiEnterpriseUserAuthorizedTool` / `get_delegated_access_token`)**:
    - Production tools are wrapped in `GeminiEnterpriseUserAuthorizedTool(func=_do_x_ge)` or call `get_delegated_access_token()`. Neither has any code path to `get_local_bearer_token()` or ADC. If no delegated token is in session state, `GeminiEnterpriseUserAuthorizedTool.run_async()` returns `response_for_auth_required` and never calls the underlying function.
- **Workload Project IAM (`sgb-dp-platform/infra/iam_groups.tf` & Per-Agent Service Accounts)**:
  - `grp-sgb-gemini-enterprise-users@sgb-smit.group` is granted `roles/aiplatform.user` and `roles/serviceusage.serviceUsageConsumer` on the prod agent workload project (`ssg-prj-agents-prod`) via `external_project_roles` so user-delegated OAuth tokens are authorized to invoke Vertex AI Gemini models directly.
  - **Amendment (AB#56274, ADR-009 environment isolation)**: the original text granted these two roles on `ssg-prj-agents-dev` as well. That grant is removed for the main users group, because it let every business user call dev Reasoning Engines and consume dev Vertex AI quota directly. Engineers keep the same roles on `ssg-prj-agents-dev` through `grp-sgb-gemini-enterprise-dev-users@sgb-smit.group` (`gemini_enterprise_dev_user_workload_roles`, AB#54784). User-delegated model calls in dev therefore work for members of the dev group only.
  - Per-agent Reasoning Engine service accounts (`sa-<agent>`) hold only minimal hosting permissions (`roles/aiplatform.user`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/cloudtrace.agent`) and **zero** roles on business data (BigQuery datasets or GCS output buckets), enforced by the `zero_data_role` check in `infra/terraform/modules/agent-runtime-iam`.

---

### 2.3 Unconditional `user_authorization: true` & Static Anti-Fallback Enforcement

Every pro-code agent in the Agent Factory **must** require explicit human-in-the-loop user authorization on every configured environment slot, without exception:

1. **Unconditional Slot Requirement (`tasks.py check` & `agent_check.py`)**:
   - `_check_user_authorization(agent_dir, manifest)` requires `user_authorization: true` in **every** configured environment slot (`dev.live`, `prod.live`; and any transitional legacy slot if present) of **every** agent unconditionally—regardless of whether the agent declares `tools.mcp`, `tools.google`, `tools.apis`, or only `tools.own`.
   - `templates/agent/agent.yaml` defaults `user_authorization: true` on all slots for every newly scaffolded agent.
2. **AST Anti-Fallback Gate (`_find_mixed_auth_fallback_functions`)**:
   - `_check_user_authorization` parses every Python file under `<agent_name>/**/*.py` with `ast` and rejects any function (`def` / `async def`) that mixes delegated OAuth auth (`get_delegated_access_token`, `delegated_auth_headers`, `ge_authorized_tool`, `GeminiEnterpriseUserAuthorizedTool`, or a `credential` parameter) with local ADC/gcloud fallback (`get_local_bearer_token`, `local_dev_auth_headers`, `is_adk_local_dev`, `google.auth.default`, `gcloud`) in the same function body.
3. **Container & Environment File Safety (`agent_check.py` & `agent_deploy.py`)**:
   - `_check_env_files` rejects `ADK_LOCAL_DEV` in `deploy/*.env`.
   - `_stage_for_agents_cli` always strips `ADK_LOCAL_DEV` from the staged `.env` before deploying to Vertex AI Agent Runtime so deployed Reasoning Engines never enter the local-dev import branch.

---

## 3. Alternatives Considered

### Option A: Ambient Service Account Fallback on the MCP Server (`Rejected`)
- **Description**: Allow `sgb-docx-templater-mcp` (and other MCP servers) to fall back to the Cloud Run runtime service account when `X-Delegated-Authorization` is absent.
- **Reason for Rejection**: Violates ADR-010 §10 (zero ambient privilege for user-scoped data operations) and eliminates per-user audit trails in Cloud Storage Data Access audit logs.

### Option B: In-Band Runtime `is_adk_local_dev()` Fallback Inside Shared Tool Functions (`Rejected`)
- **Description**: Have `get_delegated_access_token()`, `GeminiEnterpriseUserAuthorizedTool.run_async()`, or a single shared tool function fall back at runtime to `get_local_bearer_token()` when `ADK_LOCAL_DEV=1`.
- **Reason for Rejection**: Leaves a reachable service-account fallback code path inside the production-registered tool functions. Splitting `_local` and `_ge` functions and selecting the tool list once at module import time guarantees that deployed Reasoning Engines have no code path capable of minting a service-account token.

### Option C: Shared Platform OAuth Client (`sgb-ge-user-auth`) with Import-Time Local/GE Split and Unconditional `user_authorization: true` (`Chosen Option`)
- **Description**: Provision one shared Discovery Engine `Authorization` resource (`sgb-ge-user-auth`) backed by `projects/111908506219/secrets/ge-oauth-client`, require `user_authorization: true` unconditionally on every slot of every agent, bind both `agentAuthorization` and `toolAuthorizations` on Gemini Enterprise listings, execute both `Gemini` LLM calls (`DelegatedUserCredentials`) and tool calls strictly under the user's OAuth token with zero fallback in `sgb_agent_auth`, and select local vs. GE toolsets once at import time via `is_adk_local_dev()`.
- **Reason for Selection**: Guarantees that deployed agents are structurally incapable of acting as anything other than the authorized human user, while local dev and CI evaluations remain seamless.

---

## 4. Consequences

### Positive
- **Structural Zero-Fallback Guarantee**: Deployed Reasoning Engines register only `DelegatedUserCredentials` and `_ge` tools (`GeminiEnterpriseUserAuthorizedTool` / `get_delegated_access_token`), which contain zero fallback to ADC or service-account credentials.
- **True Human-in-the-Loop Governance (LLM + Tools)**: Every pro-code agent prompts for OAuth consent on the very first turn (`agentAuthorization` + `toolAuthorizations`) and executes both Vertex AI `Gemini` model calls (`DelegatedUserCredentials`) and MCP tool calls under the user's OAuth token (`sgb-ge-user-auth`).
- **Fleet-Wide Static Enforcement**: Every agent slot must set `user_authorization: true` unconditionally, and the AST check in `tasks.py check` / `agent_check.py` blocks any function that mixes delegated auth with a local ADC fallback.

### Negative / Trade-offs
- **Shared Scope Surface**: Because all agents share the platform's `sgb-ge-user-auth` authorization resource, the OAuth consent screen requests the union of platform scopes (`openid`, `email`, `profile`, `cloud-platform`, `devstorage.read_write`). Fine-grained access control remains enforced by IAM on each underlying GCP resource (e.g., `roles/aiplatform.user` and `roles/serviceusage.serviceUsageConsumer` on `ssg-prj-agents-dev` / `ssg-prj-agents-prod`, and bucket-level `roles/storage.objectCreator` and `roles/storage.objectViewer` for authorized user groups/principals), and only governed first-party MCP servers from `sgb-dp-mcp` may receive `X-Delegated-Authorization`.

---

## Addendum (November 2026): Per-Agent and Per-Environment Authorization Resources

**Reference**: AB#53495, `sgb-dp-pipeline-templates` commits `243fe78` and `ea51392` (2026-10-28)

Sections 2.1, 2.2 and Option C above describe a **single** Discovery Engine `Authorization` resource, `sgb-ge-user-auth`, shared by all agents and environments. The implementation moved to one resource per agent and environment. The decision of this ADR (user-delegated OAuth, dual-path authentication, `user_authorization: true` on every slot) is unchanged. Only the number of Authorization resources changed.

1. **Authorization ID rule** (`agent_deploy.py` in `sgb-dp-pipeline-templates`):
   - Dev: `sgb-ge-user-auth-<agent name with hyphens>`, for example `sgb-ge-user-auth-sgb-order-confirmation-agent`.
   - Prod and any other non-dev environment: the same ID with the environment as suffix, for example `sgb-ge-user-auth-sgb-order-confirmation-agent-prod`.
   - IDs longer than 63 characters are shortened with a hash.
   - The resource lives in `projects/111908506219/locations/eu/authorizations/<id>` and is created or patched idempotently by the pipeline before the listing is published.
2. **Legacy exception**: The contract agent (`sgb_contract_agent`) keeps the original ID `sgb-ge-user-auth` in dev, because its existing dev listing is bound to it. Its prod authorization follows the suffix rule. The mapping is `GE_LEGACY_AUTHORIZATION_IDS` in `agent_deploy.py`.
3. **Shared OAuth client**: The Google OAuth 2.0 Web Client and its secret (`ge-oauth-client`) stay shared by all Authorization resources, with the same canonical parameters and scopes (section 2.1). Consequently the consent screen and the union of requested scopes are unchanged.
4. **Rationale (inferred, to be confirmed by the deciders)**: The change appears to isolate consent and token binding per agent and to keep dev and prod listings from sharing one resource, so that re-consent, deletion or patching of one Authorization cannot affect another agent or the prod listing. The commit messages record the change (environment suffix for all agents, legacy ID limited to dev) but not the reason; the reason given here is derived from them.
5. **Consequences**: More Discovery Engine Authorization resources, and a user is asked for consent once per agent and environment instead of once per platform. The shared scope surface described under Negative Consequences is unchanged.

Where the sections above name `sgb-ge-user-auth` (including `AUTH_ID` and `--authorization-id`), read: the Authorization ID of the agent and environment according to this addendum.

A2A listings use their own authorization `sgb-ge-user-auth-<agent>-a2a[-<env>]`; see [ADR-024](ADR-024-a2a-agents-on-agent-runtime.md).

---

## Addendum (2026-12, `AB#57242`): Static Gate Parity & Split-Executor Enforcement

1. **Inter-Procedural Split Enforcement (`_find_mixed_auth_fallback_functions`)**: Static AST analysis inspects `agent.py` and `tools/*.py` across helper boundaries (such as `execute_*` vs. `*_local` splits) and rejects any non-`*_local` function that references `ADK_LOCAL_DEV` or local fallback identifiers alongside delegated-auth identifiers (`access_token`, `credential`, `_DELEGATED_AUTH_IDENTIFIERS`).
2. **Unconditional `_USES_USER_AUTH` Wiring**: Whenever `user_authorization: true` is declared in `agent.yaml`, `_check_user_authorization` requires `_USES_USER_AUTH` wiring in `agent.py` / `tools/*.py` even when `tools.mcp` is empty.
3. **Zero-Slot Prod Topology (`environments.prod: {}`)**: An empty `environments.prod: {}` declaration indicates zero configured prod slots; `user_authorization: true` remains required on all configured slots while `ARCH-PROD-TOPOLOGY` emits an advisory finding only rather than a hard violation.
