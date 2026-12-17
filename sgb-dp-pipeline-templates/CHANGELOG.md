# CHANGELOG

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

# v1.12.0 - 2026-12-11

## Added
- `monitor/scripts/data_pipeline_probe.py`, `pipelines/data-probe.yml` & `tests/test_data_pipeline_probe.py`: Add scheduled read-only SAP Datasphere and Dataform health probe (`sa-ado-data-probe`) checking Cloud Run v2 `job-sap-datasphere-dlt-ingest` execution status/freshness, BigQuery `prelanding_sap._table_refresh_status` (`EU`) table failures/staleness/volume anomalies, and Dataform `sgb-data-model` (`europe-west3`) failed workflow assertions, posting formatted `[DEV]` / `[PROD]` alerts to Google Chat incoming webhooks (`AB#57302`).

## Fixed
- `pipelines/agent-delivery.yml`, `agents/deploy.yml` & `tests/test_agent_delivery_triggers.py`: Rename `env: AGENT_NAME: $(AGENT)` to `TARGET_AGENT: $(AGENT)` in `SyncDevInfra` (`Checkov scan` and `Per-agent Terraform: apply on merge & reconcile dev engine IAM`) and in `Output deployment status & preview URL summary` so Azure Pipelines' predefined `Agent.Name` (`AGENT_NAME`, e.g. `Azure Pipelines 2`) cannot overwrite the detected ADK agent name (`AB#57098`).
- `agents/scripts/pr_review_agent.py`, `agents/scripts/agent_check.py`, `agents/skills/code-review/SKILL.md` & `agents/scripts/test_pr_review_agent_rsi.py`: Exclude PR authors from required escalation reviewer assignment with peer fallback (and single-request PR lookup + `KNOWN_REVIEWER_IDS` alias parity), sanitize PR status descriptions and stacked-branch `##vso[task.logissue]` warnings via `_sanitize_vso_single_line`, un-exclude `tests/eval/test_config.json` & `baseline_scorecard.json` while injecting `<= 40`-line `*.evalset.json` diff summaries (including evalset-only PRs), warn on non-`main`/`develop` stacked target branches, and enforce cross-module `ADK_LOCAL_DEV` fallback, `*LOCAL_TOOLS`/`*USER_TOOLS` splat registration, `user_authorization: true` wiring, and `fact_sheet*.yaml` `.docx` freshness checks in `agent_check.py` (`AB#57256`).

# v1.11.0 - 2026-12-11

## Added
- `monitor/scripts/finops_anomaly_check.py`, `pipelines/finops-anomaly.yml` & `tests/test_finops_anomaly_check.py`: Add daily FinOps cost anomaly evaluator and scheduled pipeline template querying certified `serving.finops_daily_costs` (`EU`) under the read-only `sa-ado-finops-probe` identity with dual-guard threshold evaluation (`+50%` over 7-day rolling average AND `+EUR 20.00` floor, per-project overrides, graceful `skipped_missing_export` handling on delayed billing exports) and `[DEV]` / `[PROD]` Google Chat alerting (`AB#56678`).
- `monitor/scripts/pr_review_notify.py`, `pipelines/pr-review-notify.yml` & `tests/test_pr_review_notify.py`: Add scheduled Azure DevOps Pull Request review reminder notifier querying active non-draft PRs awaiting peer review across the 6 platform repositories via `SYSTEM_ACCESSTOKEN` and posting exclusively to `GCHAT_WEBHOOK_PR_REVIEWS` with enforced webhook isolation from `GCHAT_WEBHOOK_PLATFORM_ALERTS` (`AB#56076`).

## Fixed
- `pipelines/pr-review-notify.yml`, `tests/test_pr_review_notify.py` & `README.md`: Add `repositoryResources` (`object`, default `[]`) wired into `job.uses.repositories` so `$(System.AccessToken)` receives read authorization for declared sibling Azure Repos Git repositories when *Protect access to repositories in YAML pipelines* is enabled, without cloning their source trees (`AB#56076`).

# v1.10.0 - 2026-12-10

## Added
- `pipelines/agent-delivery.yml`, `agents/scripts/agent_deploy.py`, `README.md` & `tests/test_agent_delivery_triggers.py`: Add `autoDeployProdOnMain` (`boolean`, default `false`) to support trunk-based agent delivery (`useDevelopBranch: false, autoDeployProdOnMain: true, prodReviewMode: 'advisory'`): every open or updated Pull Request (Draft or Active) targeting `main` with a deployable agent change (`HasDeployableChange == 'true'`) runs `CheckAndTest` with advisory AI review and automatically deploys to `dev` (`ssg-prj-agents-dev` + `[DEV]` Gemini Enterprise app, planning `agents/<name>/infra/`), while completing the PR (`Push -> main`) runs `SyncDevInfra` (`agent_deploy.py infra --env dev --reconcile-iam --run` to apply per-agent `dev` Terraform and bind engine IAM without rebuilding the `dev` runtime) and promotes directly to gated `prod` (`agentic-apps-prod` 4-eyes approval) (`AB#57098`).
- `agents/deploy.yml`: Add non-blocking (`continueOnError: true`) `Output deployment status & preview URL summary` step passing pipeline/template values safely via `env:` and printing deployment status, agent name, target environment/slot, `Gemini Enterprise` URL (`https://business.gemini.google/`), verified listing line, and Reasoning Engine reference to stdout and `##vso[task.uploadsummary]` (`AB#57098`).

## Changed
- `monitor/scripts/platform_probe.py`, `pipelines/platform-probe.yml` & `tests/test_platform_probe.py`: Standardize `[DEV]` / `[PROD]` environment prefixes in `format_message()` Google Chat notifications (keeping `<users/all>` restricted to `prod`) and expand `pipelines/platform-probe.yml` `environmentName` to `['dev', 'prod']` resolving `probeServiceAccount` and `chatWebhookVariable` via `coalesce(..., format(..., parameters.environmentName))` (`AB#56677`).

## Fixed
- `pipelines/agent-delivery.yml`: Remove the `approve_ambiguous_dev_deploy` (`ManualValidation@1`) pause from pre-merge `dev` preview deployments in `advisory`/`off` modes, skip superseded PR commits (`SKIPPED_SUPERSEDED`), and evaluate the target branch's effective review mode (`prodReviewMode` on `main`, `devReviewMode` on `devBranch`) (`AB#57098`).

# v1.9.0 - 2026-12-04

## Added
- `agents/scripts/agent_manifest.py`, `agents/scripts/agent_deploy.py`, `agents/scripts/agent_check.py` & `tests/test_agent_output_bucket_iam.py`: Automatically manage per-engine GCS output bucket IAM (`roles/storage.objectCreator` and `roles/storage.objectViewer` by default; optional `storage.roles` allowlisting `roles/storage.objectUser` for overwrite-store agents) and optional `GCS_REPORT_SIGNER_SA` token-creator IAM (`roles/iam.serviceAccountTokenCreator`) during `deploy`, `verify`, `rollback`, and `retire` without requiring a manual two-deploy `engine_id` cycle (`AB#56075`):
  - `resolve_output_bucket` requires both a `google_storage_bucket` resource in `infra/*.tf` and `output_bucket` in `infra/environments/<env>.tfvars` so bucketless agents and scaffolded templates carrying default `output_bucket`/`GCS_BUCKET` values remain untouched, while enforcing `output_bucket == GCS_BUCKET` consistency whenever a bucket is provisioned.
  - `_grant_output_bucket_iam` and `_grant_report_signer_iam` bind roles fail-closed right after persisting engine state (and clean up `404`-deleted prior engines); `verify_agent` checks expected roles idempotently; `dev` `PullRequest` builds (`BUILD_REASON=PullRequest`) skip `404` on planned-only buckets/signer SAs while failing closed on `403`s and post-merge `main`/`prod` `404`s; `rollback_agent` re-grants restored engine roles; `retire_agent` idempotently revokes bucket and signer roles prior to `terraform destroy`.
  - `_check_env_isolation` and `_check_manifest` enforce `output_bucket == GCS_BUCKET`, validate `storage.roles` and `GCS_REPORT_SIGNER_SA`, and forbid manual `engine_id` variables/values and per-engine `google_storage_bucket_iam_*` / `google_service_account_iam_*` resources in per-agent Terraform.
- `pipelines/platform-probe.yml`, `monitor/scripts/platform_probe.py` & `tests/test_platform_probe.py`: Hourly check of the prod agents and MCP servers for the new `sgb-dp-agents-probe` pipeline, run as the read-only `sa-ado-probe-prod`. Each agent (ADK or A2A) gets one message without a user token and must answer the fixed "Authorization required" text; each MCP service must be Ready with the kill switch off and list every tool in `mcp.yaml` (no tool is called; `/healthz` is not reachable from outside because Cloud Run reserves paths ending in `z`). Results go to Google Chat through the secret webhook variable `GCHAT_WEBHOOK_AGENTS_PROD`: failures, recoveries and one summary at 08:00 (`AB#55099`).

## Fixed
- `agents/scripts/agent_deploy.py` & `tests/test_agent_output_bucket_iam.py`:
  - Pass `--condition=None` on non-interactive `gcloud storage buckets {add,remove}-iam-policy-binding`, `gcloud iam service-accounts remove-iam-policy-binding`, and `gcloud run services add-iam-policy-binding` calls so binding updates succeed on policies that contain IAM conditions (`AB#56075`).
  - Ignore conditional IAM policy entries (`entry.get("condition")`) in `_parse_iam_policy_bindings` so `verify_agent` and `_revoke_*` match unconditional `--condition=None` grants only.
  - Fail closed in `_deploy_with_agents_cli`, `deploy_agent`, and `rollback_agent` when `_grant_mcp_egress` returns `False`.

# v1.8.4 - Unreleased

## Added
- `agents/scripts/agent_check.py` & `tests/test_agent_check_tools.py`: new check `registered tools declared`: every tool function from `<agent>/tools/` that an agent registers must be listed in `tools.own` in `agent.yaml` (the forward check only covered declared-but-undefined tools). The check reads `tools=[...]` literals, `tools=_tools` variables (all branches) and wrappers that take the function as `func=`, in every agent module below the package except `tools/` and `tests/`; `<name>_local` variants wired for local development do not need declaring. Entries it cannot resolve statically (star-imports, comprehensions, private wrapper functions) are skipped (`AB#56980`).

## Fixed
- `agents/scripts/agent_check.py` & `tests/test_agent_check_tools.py`: the tool-guardrail check (agents with more than five tools) now finds `async def` tools; the lookup matched only `def`, so an async tool was reported as missing its guardrail line and the end of a sync tool's docstring ran into the next async one. The definition check and the guardrail check share one pattern helper (`AB#56980`).

# v1.8.3 - Unreleased

## Fixed
- `pipelines/steps/antigravity-pr-review.yml`, `agents/scripts/pr_review_agent.py` & `agents/scripts/test_pr_review_agent.py`: Switch the default PR review model from `gemini-3.8-flash` to `gemini-3.5-flash` in `eu` (with an explicit `model` step parameter and `--model` CLI flag) to avoid `gemini-3.8-flash` `429`/`504` stalls, bound SDK API retries (`ModelAPIRetryConfig(max_retries=2)`), lower default `maxToolCalls` from `8` to `5`, raise default `timeoutSeconds` from `180` to `300`, preserve linked `AB#<id>` work items in diagnostics/PR comments when AI execution fails instead of printing `Work Item: None linked`, and surface tool-call progress plus captured SDK warnings on `TimeoutError` (`AB#56912`).

# v1.8.2 - Unreleased

## Changed
- `agents/scripts/agent_check.py` & `pipelines/agent-delivery.yml`: the shared telemetry library is renamed from `sgb_agent_feedback` to `sgb_agent_monitoring` in `sgb-dp-agents` (it now holds feedback and FinOps telemetry). The ADR-011 check accepts either import name; the legacy name is accepted for one release (it will be removed from `_MONITORING_LIBS` and the library test loop in `v1.9.0`) and its messages name the new library. The library test loop also runs `libs/sgb_agent_monitoring` (a missing directory is still skipped). Runtime names (log name, sink, dataset, table, salt secret) do not change (`AB#56906`).

# v1.8.1 - Unreleased

## Fixed
- `agents/deploy.yml` & `tests/test_eval_gate_oidc.py`: the evaluation gate keeps the Azure DevOps OIDC token file fresh while the eval runs (the same background refresher as the PR review step, every 240 s). An eval longer than the token lifetime (judge calls retrying on 429, 15 minutes for Deal Desk) made Entra answer `ID Token ... is stale to sign-in`; the judge results were then "not evaluated" and the gate failed although every test had passed. The eval itself runs with `SYSTEM_ACCESSTOKEN` and `SYSTEM_OIDCREQUESTURI` removed from its environment, because it executes the branch's code (`AB#56806`).

# v1.8.0 - Unreleased

## Added
- `agents/scripts/agent_deploy.py`, `agents/scripts/agent_check.py`, `tests/test_agent_deploy_a2a.py` & `README.md`: A2A agents on Agent Runtime. An agent opts in per slot with `a2a: true` in `agent.yaml` (default `false`; every other agent keeps the ADK path unchanged). For such a slot `deploy` writes `is_a2a: true` into the agents-cli manifest (same pinned agents-cli `1.9.0`, same `--agent-identity`) and refuses the legacy `adk deploy` path; `publish` reads the agent's card through the engine's `/api/a2a/<name>` passthrough, refuses it when its `url` does not point at the engine, registers it with `agents-cli publish gemini-enterprise --registration-type a2a --agent-card-url ...` (the listing keeps the agent's own card, A2UI extension included) and binds only `agentAuthorization` (`cloud-platform` scope), so Gemini Enterprise can call the Agent Runtime endpoint; an A2A slot uses its own authorization `sgb-ge-user-auth-<agent>-a2a[-<env>]` (same OAuth client), because Gemini Enterprise does not free an authorization when its listing is deleted; an ADK listing the engine still has is only reported, never deleted; `_find_listing` (verify, rollback, retire) also matches A2A listings by their card URL and can be limited to one registration type; the Agent Registry entries point at the A2A JSON-RPC endpoint; `smoke` sends one A2A `message/send` instead of `stream_query` and fails on a failed task; the card url must be the engine's own passthrough on the regional Vertex AI host (the smoke test posts to it with the pipeline's token); the engine keeps the ADK `AUTH_ID`, so an ADK listing that still exists during the switch keeps working; `retire` deletes every listing of the engine (ADK and A2A). `agent_check.py` accepts the optional `a2a` slot key (must be a bool, and needs `user_authorization: true`); `sgb-dp-agents/tasks.py` gets the same gate (`AB#56642`).

# v1.7.0 - 2026-11-24

## Added
- `agents/scripts/pr_review_agent.py`, `pipelines/steps/antigravity-pr-review.yml`, `pipelines/terraform.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`, `gcp/pre-flight.yml`, `terraform/plan.yml`, `agents/scripts/test_pr_review_agent.py`, `tests/test_pr_review_agent_runner.py` & `tests/test_mcp_scripts.py`: Introduce the `working branch -> develop -> main` promotion topology (`useDevelopBranch`, `devBranch`) and per-environment automated PR review modes (`devReviewMode` default `advisory`, `prodReviewMode` default `mandatory`; valid values `off`, `advisory`, `mandatory`) per `ADR-023` (`AB#56503`):
  - **Dynamic Target-Branch Policy Resolution & Fail-Fast Validation**: Resolve `System.PullRequest.TargetBranch` (`develop` -> `dev`, `main`/other -> `prod`) inside `pr_review_agent.py` with strict enum validation (exiting `2` before any Git/ADO/WIF calls on invalid values) and emit `ReviewEnvironment`, `ReviewMode`, and `NeedsHumanDevDeployConfirm` VSO output variables plus matching `--output-json` fields.
  - **`off`, `advisory`, and `mandatory` Modes**: Short-circuit `off` (`EXEC_MODE_POLICY_OFF` / `SKIPPED_OFF`) at `$0` WIF/AI/Git/ADO cost (`SKIP_PR_REVIEW_WIF=true`), run `advisory` mode non-blocking (`exit 0` and PR status `succeeded` on `CLEAR_FAIL` with plain-English ``(`dev` — Advisory Mode)`` header + one-line human thread-resolution override guidance while pausing Stage 2 preview deploys at `ManualValidation@1` via `NeedsHumanDevDeployConfirm=true`), enforce blocking `mandatory` mode (`exit 1` and PR status `failed` on `CLEAR_FAIL`), and short-circuit empty promotion diffs (`EXEC_MODE_EMPTY_DIFF` / `SKIPPED_EMPTY_DIFF`) at `$0`.
  - **Three-Tier Branch Gating Across Terraform, Agent & MCP Templates**: Gate working-branch pushes (`feat/*`, `fix/*`, etc.) to static/unit checks only (zero deploys/GCP mutations), filter `PR_Validation` Terraform plans by target branch (`Terraform_Plan_dev` on `develop`, `Terraform_Plan_prod` on `main`), auto-deploy `dev` on merge to `develop` (while preserving pre-merge `dev` preview confirmation on `agent-delivery.yml` / `mcp-delivery.yml`), route post-merge `main` builds directly to gated `prod` delivery without re-deploying `dev`, and dynamically fetch `origin/${TARGET_BRANCH#refs/heads/}` in `mcp-delivery.yml` Gate 4 (`diff-schema`).

## Changed
- `agents/scripts/agent_check.py` & `pipelines/agent-delivery.yml`: `.claude/skills` in `sgb-dp-agents` is now a relative symlink to `../.agents/skills` instead of a generated copy, so `check-skills` also fails when it is not that symlink, and `sync-skills` and the copy-parity helpers (`_output_files`, `_normalized`) are removed; `README.md` no longer lists `sync-skills` (`AB#56447`).
- `agents/scripts/pr_review_agent.py`: Use defensive `status_label.get(verdict, verdict)` in `apply_verdict_actions()` (`AB#56503`).
- `pipelines/terraform.yml`, `pipelines/agent-delivery.yml` & `pipelines/mcp-delivery.yml`: Even when `useDevelopBranch: false` (the default), non-PR `dev` deployments now explicitly require `Build.SourceBranch == 'refs/heads/main'` so working-branch pushes (`feat/*`, etc.) never trigger deployments if a consumer enables `trigger.branches.include: ['*']` (`AB#56503`).

# v1.6.1 - 2026-11-19

## Changed
- `agents/scripts/pr_review_agent.py`, `agents/skills/code-review/SKILL.md` & `agents/scripts/test_pr_review_agent.py`: Redesign Pull Request review comments, inline violation threads, console diagnostics, `ReviewSummary` output, and AI prompt/schema instructions to use concise, coherent, plain everyday English with zero internal enum/academic jargon (`PR Review: Approved` / `Needs Human Review` / `Changes Requested`), eliminate duplicated finding/trigger sections in `format_summary_markdown()`, stop instructing the model to emit redundant findings for protected files already routed deterministically by the runner, and retain backwards-compatible thread cleanup across legacy and plain-English inline comment prefixes (`AB#56256`).

## Fixed
- `agents/scripts/pr_review_agent.py` & `agents/scripts/test_pr_review_agent.py`: Return `google.antigravity.types.HookResult(allow=..., message=...)` from `ToolExplorationBudget` (`@hooks.pre_tool_call_decide`), exempt the Antigravity SDK `finish` structured-output completion pseudo-tool (and block `skill_lookup` on `code-review`) from the read-only exploration tool budget so `PreToolCallDecideHook` never aborts `StepType.FINISH` (`EmptyStructuredOutput`), and fall back to `await response.text()` / streamed chunks when `response.structured_output()` returns `None` (`AB#56256`).
- `agents/scripts/test_pr_review_agent.py`: Isolate all `pr_review_agent.py` unit test cases from ambient Azure Pipelines Pull Request and review environment variables (`SYSTEM_PULLREQUEST_*`, `BUILD_REPOSITORY_*`, `SYSTEM_TEAM*`, `SYSTEM_ACCESSTOKEN`, `SGB_PR_REVIEW_*`, `VERTEX_*`) via `_IsolatedPrEnvTestCase` so consumer repository PR validation builds do not leak `SYSTEM_PULLREQUEST_PULLREQUESTID` (`enforce_pr_gates=True`) into local CLI/dry-run unit tests (`AB#56256`).

# v1.6.0 - 2026-11-18

## Added
- `agents/scripts/pr_review_agent.py` & `agents/scripts/test_pr_review_agent.py`: Emit structured `ANTIGRAVITY PR REVIEW DIAGNOSTICS` directly to `stdout` on every Pull Request review run (`CLEAR_PASS`, `AMBIGUOUS_ESCALATE_HUMAN`, and `CLEAR_FAIL`), enumerating all active triggers across all 6 escalation categories plus blocking defects via `collect_escalation_triggers(...)` without short-circuiting, distinguishing `[CONTRIBUTOR_REMEDIABLE]` clear-pass edits from `[POLICY_MANDATORY_HUMAN]` protected-path escalations and `[TECHNICAL_EXECUTION_FAILURE]` errors, redacting credential substrings, exporting a sanitized single-line `ReviewSummary` (`<= 350` chars) VSO output variable, and maintaining 100% parity with the Pull Request summary thread (`AB#56256`).
- `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`, `agents/deploy.yml`, `mcp/deploy.yml`, `gcp/wif-auth.yml`, `agents/scripts/agent_deploy.py`, `mcp/scripts/mcp_deploy.py`, `tests/test_agent_deploy_detect.py` & `tests/test_mcp_scripts.py`: Add `detect_target` (`HasDeployableChange`), an agentless `pool: server` `ManualValidation@1` approval job (`approve_ambiguous_dev_deploy`, `allowApproversToApproveTheirOwnRuns: true`, `continueOnError: true`, `onTimeout: 'reject'`, `ambiguousDeployTimeoutMinutes: 1440`) displaying `$(reviewSummary)` before `dev` deployment on `AMBIGUOUS_ESCALATE_HUMAN` Pull Requests, a pre-WIF fail-closed `check-pr-freshness` guard (`agent_deploy.py check-pr-freshness`) preventing abandoned or superseded PR commits from deploying to `dev`, opt-in `skipOnSkipDeploy` WIF gating in `gcp/wif-auth.yml`, and `AB#55695` multi-service / docs-only graceful skip parity in `mcp_deploy.py detect`, while preserving four-eyes `main` PR merge and `prod` approval gates (`AB#56256`).
- `agents/scripts/pr_review_agent.py`, `agents/skills/code-review/SKILL.md`, `pipelines/steps/antigravity-pr-review.yml`, `gcp/wif-auth.yml`, `pipelines/mcp-delivery.yml`, `agents/scripts/test_pr_review_agent.py` & `tests/test_pr_review_agent_runner.py`: Reduce autonomous Pull Request review cost by `>= 80%` (`~$0.33` -> `<= $0.06/PR`) without relaxing any `FR-011` governance invariant (`AB#56256`):
  - **Consolidated Single-Pass Two-Axis Review (`CONSOLIDATED_SINGLE_PASS_AI`)**: Disable subagent delegation (`enable_subagents=False`, removing `BuiltinTools.INVOKE_SUBAGENT`), bind `skills_paths` exclusively to the central template `SKILL.md` while pre-loading `<repo_root>/.agents/skills/code-review/custom/rules.md` and inline `system_instructions`, forbid output diff/rule/work-item regeneration, attach `@hooks.pre_tool_call_decide` (`ToolExplorationBudget`) capping read-only exploration at `<= 8` tool calls, and lower default `timeoutSeconds` from `480s` to `180s`.
  - **Pre-WIF `$0` Stdlib Short-Circuits (`< 5s`) & Fast-Fail Static Ordering**: Run pure Python 3.12 stdlib `pr_review_preflight` before `gcp/wif-auth.yml` (`skipWhenVariableTrue: 'SKIP_PR_REVIEW_WIF'`) and wheel downloads to short-circuit Draft PRs (`SKIPPED_DRAFT`, resetting stale automated `vote > 0` to `0` and silently skipping Stage 2 `dev` deploy), superseded/non-active PRs (`SKIPPED_SUPERSEDED`, paired with `SIGTERM`/`SIGINT` immediate `agy` sidecar shutdown), missing or blank-body `AB#<id>` work items (`MISSING_WORK_ITEM_SPEC` / `UNDERSPECIFIED_WORK_ITEM`), and noise-only diffs (`NOISE_ONLY_DIFF`); remove `continueOnError: true` from `Terraform Format Check (infra/)` in `pipelines/mcp-delivery.yml`.
  - **Diff Noise Filtering, `32k`/`300`-Line Budgets & Deterministic Truncation Gate**: Strip lockfiles, `.evalset.json` / snapshot fixtures, and binary/rendered exports from prompt diffs while preserving 100% of `changed_files` for `PROTECTED_PATHS`, cap diffs at `300` lines/file and `32,000` chars (`-60%`), and deterministically block `CLEAR_PASS` (`DIFF_TRUNCATED`) whenever `source_diff_truncated == True`.
  - **Mandatory FinOps Efficiency Telemetry**: Emit `ANTIGRAVITY PR REVIEW EFFICIENCY TELEMETRY` to `stdout` and `telemetry` metadata in `--output-json` across 100% of AI-evaluated and `$0` short-circuited runs.
  - **PR Review Gate Hardening (`--no-renames`, Protected Paths, Excluded Artifacts & `AllowAmbiguousDevDeploy`)**: Pass `--no-renames` to all `git diff` invocations so files moved out of protected paths remain matched; expand `PROTECTED_GOVERNANCE_GLOBS` to cover `agents/skills/code-review/**`, `agents/scripts/**`, `agents/*.yml`, `gcp/**`, `mcp/*.yml`, `mcp/scripts/**`, `security/**`, `terraform/**`, and `azure-pipelines.yml` without blocking workload directories (`agents/<agent>/**`, `mcp/<service>/**`); force `AMBIGUOUS_ESCALATE_HUMAN` (`UNINSPECTED_EXCLUDED_FILES`) when mixed PRs include lockfiles, `.whl`/archives, `*.evalset.json`, fixtures/snapshots, or minified bundles alongside clean code; and emit `AllowAmbiguousDevDeploy=true|false` so `approve_ambiguous_dev_deploy` opens strictly for judgement/spec/review-scope escalations (`spec_status=found_clear`, zero technical failures, zero protected paths, zero blocking defects, and zero unreviewed binary packages) (`AB#56256`).

# v1.5.6 - 2026-11-18

## Changed
- `agents/scripts/agent_check.py`: Retire the `.okf/` layout requirement (`.okf/index.md`, `.okf/log.md`, `.okf/concepts/`) from `_required_paths()`. `fact_sheet.yaml` is a non-blocking transition gate: `_check_layout()` only prints an informational note when it is missing, so fleet tooling PRs can land before the per-agent fact sheets, and agents that still have `.okf/` keep passing (`AB#55639`).

## Added
- `agents/scripts/agent_check.py`, `agents/scripts/agent_deploy.py` & `tests/test_agent_deploy_authorization.py`: Support Discovery Engine starter prompts (`starter_prompts`, max 5) and custom placeholder text (`placeholder_text`) in `agent.yaml`, validate them in `agent_check.py`, and patch the listing UI attributes (`customPlaceholderText`, `starterPrompts`) in `agent_deploy.py` during `publish`. The patch runs after the listing is shared with `listing_users`, and a failure only prints a warning, so it cannot block access (`AB#55639`).

# v1.5.5 - 2026-11-18

## Fixed
- `mcp/scripts/mcp_deploy.py` & `tests/test_mcp_scripts.py`: Ignore `mcp/<service>/docs/**` and the service-root `README.md` / `CHANGELOG.md` in `changed_mcps()` so a docs-only change no longer fails the "several MCP services" check in `detect_mcp()` and is skipped as "nothing to deploy". The Dockerfile and other files still count as a change. Added tests for `detect_mcp()` with docs-only changes (`AB#55674`).

# v1.5.3 - 2026-11-13

## Changed
- `agents/scripts/pr_review_agent.py`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml` & `agents/scripts/test_pr_review_agent.py`: Map `AMBIGUOUS_ESCALATE_HUMAN` to `"succeeded"` (`Human Review Required: <summary>`) in `post_pr_status()` instead of `"pending"` to eliminate stuck `"Running"` optional status badges after PR completion, suppress `assign_required_human_reviewer()` on Draft PRs (`isDraft == True`) and when an individual human reviewer is already assigned on the PR, auto-close resolved agent-authored inline violation threads on subsequent clean runs without touching human review comments, and pin `UV_PYTHON: '3.12'` in `agent-delivery.yml` and `mcp-delivery.yml` (`AB#55921`).

## Fixed
- `pipelines/steps/antigravity-pr-review.yml`, `agents/scripts/pr_review_agent.py`, `agents/skills/code-review/SKILL.md`, `agents/scripts/test_pr_review_agent.py` & `tests/test_pr_review_agent_runner.py`: Prevent `HTTP 400 invalid_grant` stale Azure DevOps OIDC token failures on multi-file PR reviews exceeding 10 minutes by atomically refreshing `/tmp/ado_oidc_token.jwt` (`0600` mode) every 240 seconds in the outer pipeline shell (cleaning up temporary `/tmp/ado_oidc_token.$$.*.jwt` files on exit and scrubbing `SYSTEM_OIDCREQUESTURI` and package index credentials from the `agy` child environment), accelerate dependency installation from ~28s to ~3s via `UV_EXTRA_INDEX_URL` / `PIP_EXTRA_INDEX_URL` environment variables instead of `--extra-index-url` CLI flags, reuse a single `GET /threads` snapshot and symmetric `_extract_inline_violation_key()` matching across summary/inline thread updates, pre-load `.agents/skills/code-review/custom/rules.md` into `build_review_prompt()` with Turn-1 parallel subagent dispatch and diff-first bounded file exploration, enforce `--timeout-seconds` via canonical `SGB_PR_REVIEW_TIMEOUT_SECONDS` (default `480s`), capture Antigravity SDK sidecar `System step error` log events so technical failures surface explicit `execution_error` diagnostics, and rename the `tests/` discovery wrapper to `test_pr_review_agent_runner.py` (`AB#56165`).

# v1.5.2 - 2026-11-11

## Fixed
- `pipelines/steps/antigravity-pr-review.yml`, `agents/scripts/pr_review_agent.py` & `agents/scripts/test_pr_review_agent.py`: Add `UsePythonVersion@0` (`versionSpec: '3.12'`) directly inside `pipelines/steps/antigravity-pr-review.yml` so standalone jobs such as `PR_Code_Review` in `pipelines/terraform.yml` on `ubuntu-26.04` runners use pre-cached Python 3.12 instead of system CPython 3.14, and update the default `vertexLocation` (`--vertex-location`) from `europe-west1` to the EU multi-region endpoint `eu` where `gemini-3.8-flash` is published (`AB#55921`).

# v1.5.1 - 2026-11-11

## Changed
- `agents/scripts/pr_review_agent.py` & `agents/scripts/test_pr_review_agent.py`: Replace `BuiltinTools.RUN_COMMAND` and `_is_readonly_git_command` shell/flag blocklists with read-only Python function tools (`git_diff` and `git_log` bound to `repo_root` with `shell=False` and `--` path separation) and `BuiltinTools.read_only()`, remove inline `BaseModel` / `google.antigravity` fallback shims and `/tmp` skill Markdown concatenation (`build_effective_skill_dir`) in favor of `resolve_skill_dir` and `unittest.mock`, invoke the `google-antigravity==0.1.23` `Agent(config)` / `agent.chat(prompt)` / `response.structured_output()` contract directly, raise on non-zero `git diff` exit codes so merge-base diff failures force `AMBIGUOUS_ESCALATE_HUMAN`, fall back to the Azure DevOps Project Teams API and known SGB-DP reviewer map when `vssps.dev.azure.com` returns HTTP 401/403, and render matched protected governance paths, `standards_findings`, `spec_findings` (including fileless `spec_defect` items), and technical execution failures in the PR summary thread (`AB#55772`, `AB#55774`, `AB#55921`).
- `gcp/wif-auth.yml`, `pipelines/steps/antigravity-pr-review.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`, `agents/skills/code-review/SKILL.md`, `agents/scripts/agent_check.py` & `tests/test_pr_review_agent.py`: Isolate `WIF_PROVIDER` and `WIF_SERVICE_ACCOUNT` step environment variables in `gcp/wif-auth.yml` so job-level variable group `GCP_SERVICE_ACCOUNT` values do not override `parameters.serviceAccount`, authenticate `git fetch` via `SYSTEM_ACCESSTOKEN` HTTP extraheader, fail fast on `git fetch` and `google-antigravity==0.1.23` (`pydantic==2.10.6`) installation, resolve `escalationReviewer` fallback (`parameters.escalationReviewer` -> `SGB_PR_ESCALATION_REVIEWER` -> `EXT-Naraya@sgb-trafo.de`), allow `europe-west3` for Data Platform workloads in `agents/skills/code-review/SKILL.md`, wire `test_pr_review_agent.py` into CI test suites, and update `check-skills` descriptions to reference `.agents/skills/` (`AB#55772`, `AB#55774`, `AB#55921`).

# v1.5.0 - 2026-11-11

## Added
- `agents/scripts/pr_review_agent.py`, `agents/scripts/test_pr_review_agent.py`, `agents/skills/code-review/SKILL.md`, `pipelines/steps/antigravity-pr-review.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml` & `pipelines/terraform.yml`: Introduce the autonomous Antigravity SDK Two-Axis Pull Request Review Agent (`AB#55772`, `AB#55774`).

# v1.4.13 - 2026-11-10

## Changed
- `terraform/checks.yml`, `terraform/plan.yml`, `terraform/apply.yml`, `gcp/pre-flight.yml`, `pipelines/agent-delivery.yml`, `pipelines/mcp-delivery.yml`, `agents/deploy.yml`, `agents/rollback.yml`, `agents/retire.yml`, `mcp/deploy.yml` & `mcp/rollback.yml`: Explicitly pin `vmImage: 'ubuntu-26.04'` across all Microsoft-hosted ephemeral pipeline jobs instead of the floating `ubuntu-latest` label to adopt Ubuntu 26.04 LTS deterministically and eliminate `actions/runner-images#14748` remote machine provider migration warnings (`AB#55897`).

# v1.4.10 - 2026-11-03

## Fixed
- `agents/scripts/agent_deploy.py`: Implemented `_mint_id_token` helper using IAM Credentials `generateIdToken` REST API and gcloud impersonation to mint genuine OIDC ID tokens (`eyJ...`) with the Cloud Run audience under WIF external account credentials for `_probe_mcp_tools_list`, resolving HTTP 401 Unauthorized (`AB#55648`).
- `agents/scripts/agent_deploy.py`: Updated `detect_agent()` to ignore secondary `deploy/*.env`-only modifications when a single agent has functional code changes, preventing multi-agent pipeline failures during repository-wide environment alignment (`AB#55648`).

# Unreleased

## Changed
- `agents/deploy.yml` & `agents/scripts/agent_deploy.py`: Make GCP Secret Manager (`sgb-agent-feedback-salt` in `ssg-prj-agents-<env>`) the single source of truth for `SGB_FEEDBACK_SALT` and add a pre-flight secret check (`agent_deploy.py preflight`) that verifies every Secret Manager secret the run needs (`sgb-agent-feedback-salt` when feedback is enabled, and `ge-oauth-client` in `ssg-prj-agent-apps-prod` when `user_authorization: true`) before evaluation and Reasoning Engine deployment start (`AB#55648`).
- `agents/rollback.yml` & `pipelines/agent-delivery.yml`: A new `check_rollback_params` job runs before the rollback deployment job, so a rollback without an engine ID (empty or `none`) fails at once with a clear error instead of after the environment approval. The rollback stage is no longer skipped silently in that case (`AB#55691`).
- `agents/scripts/agent_deploy.py` (`detect`): A run whose change touches several agents no longer fails. It logs a warning, sets `SKIP_DEPLOY=true` and stays green; the checks still run for every agent, and one agent is deployed by a manual run with `agentName`. This unblocks repo-wide changes (shared gates, env files) that cannot be split per agent. Added `tests/test_agent_deploy_detect.py`.

## Added
- `agents/scripts/agent_check.py`, `agents/scripts/eval_scorecard.py`, `agents/scripts/eval_report/` & `agents/deploy.yml`: Implement ADR-017 Agent Evaluation Metrics & Baseline Quality Reporting Standard (`AB#55138`). Added `_check_eval_config` and hardened `_check_evals` to validate optional `eval.ignore_tools` and `eval.floors`, require at least 3 gate cases covering `tools.own` in production agents, and validate inline per-case `expect` block assertions (`required_tools`, `forbidden_tools`, `expected_fields` supporting lists and mappings with word-boundary matching, `forbidden_substrings`, and `side_effects.gcs_outputs` supporting glob patterns and dict schema). Extracted centralized standard-library `eval_scorecard.py` module to compute the fail-closed ADR-017 three-pillar scorecard and weighted composite score, enforce critical failure capping on Pillars 2 and 3, enforce `eval.floors` and `-0.05` baseline non-regression tolerance, and publish JUnit XML test results in `agents/deploy.yml`.

# v1.4.7 - 2026-10-29

## Added
- `gcp/wif-auth.yml`: Export `GCP_SERVICE_ACCOUNT` to downstream pipeline steps (`AB#55370`).

# v1.4.6 - 2026-10-29

## Fixed
- `agents/scripts/agent_deploy.py`: Scope Gemini Enterprise user authorizations by environment (`AB#53495`). Because both the `dev` and `prod` Gemini Enterprise apps live in `ssg-prj-agent-apps-prod` (`111908506219`) where Discovery Engine binds each authorization resource to a single agent listing, `ge_authorization_id(name, env)` now keeps `GE_LEGACY_AUTHORIZATION_IDS` (`"sgb-ge-user-auth"` for `sgb_contract_agent`) and `sgb-ge-user-auth-<slug>` on `dev` (preserving existing `[DEV]` listings) while resolving `prod` to `sgb-ge-user-auth-<slug>-prod` for `AUTH_ID`, `ensure_ge_authorization.py --auth-id`, and `--authorization-id` on publish.

# v1.4.5 - 2026-10-28

## Changed
- `agents/scripts/agent_check.py`: Retired mandatory `feedback.table` (ignored if present), added validation for `feedback_readers` (named `@sgb-smit.group` emails, no groups, no duplicates), and reject custom feedback log names for the unified BigQuery feedback table (`AB#55354`).

# v1.4.4 - 2026-10-26

## Changed
- `pipelines/mcp-delivery.yml` & `mcp/scripts/mcp_check.py`: Renamed the stale "Group-Only IAM" wording to "Named-User IAM" in the check job name, the "Gates 1 & 3" step name and the pass message. Label change only, no behavior change (`AB#55274`).

# v1.4.3 - 2026-10-26

## Changed
- `pipelines/terraform.yml` & `terraform/apply.yml`: Added `devAdoEnvironment` (default `'platform-infra-dev'`) and `prodAdoEnvironment` (default `'platform-infra-prod'`) parameters to decouple Azure DevOps deployment gate environments from the GCP logical environment name (`dev` / `prod`) (`AB#55278`).
- `pipelines/agent-delivery.yml` & `pipelines/mcp-delivery.yml`: Standardized default Azure DevOps deployment environments for Agent and MCP workloads to `agentic-apps-dev` and `agentic-apps-prod` (`format('agentic-apps-{0}', parameters.environmentName)`) with optional `adoEnvironment` override (`AB#55278`).
- `mcp/deploy.yml`: Added the automated four-eyes gatekeeper approval check (`agent_deploy.py check-approval --ado-env`) on production MCP deployments (`AB#55278`).

## Fixed
- `agents/scripts/agent_deploy.py`: Fixed fallback `collection_uri` in `verify_ado_approval_check` from `https://dev.azure.com/sgb-smit` to `https://dev.azure.com/SGBSMIT` and removed unsafe first-element environment ID fallback when querying Azure DevOps Environments (`AB#55278`).

## Added
- Per-agent Terraform (`AB#53557`), `agents/scripts/agent_deploy.py` / `agents/deploy.yml` / `agents/retire.yml` / `agents/install-terraform.yml`: Terraform is installed pinned (1.9.5, as in `terraform/apply.yml`); `deploy.yml` runs Checkov on `agents/<name>/infra/`, then `infra --plan` (read-only `terraform plan`) on pull requests and `infra` (apply) after merge. `retire` runs `terraform destroy` on `agents/<name>/infra/` and removes both `agent-engines/<name>/` and `agents/<name>/` state prefixes. `infra` validates the agent name (`[a-z][a-z0-9_]{0,62}`). `agent_check.py` runs `terraform fmt -check` and `validate`, parses `project_id` exactly, requires the FinOps labels `managed_by = "terraform"` and `cost_center`, and rejects `group:` IAM bindings (ADR-014).
- `agents/scripts/agent_deploy.py`: Agent Registry surfacing (`AB#53557`). `publish`/`register` upsert `<slug>-<slot>` (A2A agent card) and `catalog-<slug>-<slot>` services; `verify` checks the engine is surfaced under `agents`; `retire` deletes those two services. Tool catalog entries (`catalog-<slug>-<tool>`) are owned by Terraform (`google_agent_registry_service.catalog` in `sgb-dp-agents`): the script only patches them when they exist and never creates them (no 409 on `terraform apply`). MCP tool URLs are read from `agents/<name>/<name>/.env.<env>`, the file `deploy` uses. `verify` no longer returns a synthetic success when unauthenticated; it fails like any other registry read error. `publish` catches only `RuntimeError`/`OSError` from the registry sync and fails the run on them. Entries without a resolved URL are skipped, never registered with a placeholder. Query parameters are URL-encoded and services are matched by their interface URLs, not by substring. New `register` subcommand documented.
- `agents/deploy.yml`: a step after the evaluation gate builds the Word evaluation report of the agent and puts it in the run's artifact (`eval-report/`), and adds a short Markdown summary (result, scores against thresholds, failure reasons; no questions or replies) to the run page. It runs with `always()` so a failed eval gets a report too, never fails the run (`continueOnError`), and commits nothing. The builder is `agents/scripts/eval_report/` in this repo (a copy of the `eval-report` skill of sgb-dp-agents, with `eval_summary.py`), so the branch under test cannot change what the report says.

## Changed
- `mcp/scripts/mcp_check.py`: Gate 1b is now `check_named_users_only` (ADR-014, `AB#55274`). `entitlements.visibility.allowed_users` must be a non-empty list of named users matching `<name>@sgb-smit.group`; Google groups, `user:` entries and other domains are rejected. The retired `allowed_user_groups` and `allowed_agent_groups` fields are rejected. This is a breaking change for MCP manifests: replace both fields with `allowed_users`. `sgb-dp-mcp` must adopt the new tag together with its manifest change.

## Fixed
- `mcp/deploy.yml` & `mcp/scripts/mcp_deploy.py`: Align `terraform init` GCS backend prefix (`prefix=sgb-dp-mcp`) with `pipelines/terraform.yml` so Stage 2 (`DeployMcp`) attaches to the shared per-environment Terraform state rather than failing with HTTP 409 `alreadyExists` on existing service accounts; pass `--audiences` when minting WIF identity tokens in `verify_mcp` and verify Cloud Run `Ready=True` status when direct public runner HTTP calls are restricted by IAM or internal LB ingress (`AB#54696`).
- `pipelines/mcp-delivery.yml` & `mcp/deploy.yml`: Install Terraform CLI (v1.9.5) explicitly before running `terraform fmt` (Stage 1) and `terraform init/apply` (Stage 2) to fix `command not found` exit code 127 on Ubuntu 26 (`ubuntu-latest`) runners (AB#55181).
- `agents/scripts/agent_deploy.py`: one Gemini Enterprise authorization per agent (`AB#54694`). Discovery Engine binds an authorization to a single agent, so the shared `sgb-ge-user-auth` made every second `user_authorization: true` agent fail at `publish` with "is used by another agent". `ge_authorization_id(name)` now derives `sgb-ge-user-auth-<agent-name>` (hyphens, hash-shortened past 63 characters) and uses it for the `AUTH_ID` injected into the engine, for `ensure_ge_authorization.py --auth-id` and for `--authorization-id` on publish. All authorizations still use the one OAuth client `ge-oauth-client`. `sgb_contract_agent` keeps `sgb-ge-user-auth` on dev (`GE_LEGACY_AUTHORIZATION_IDS`) so its existing binding is not orphaned.

---

# v1.2.1 - 2026-10-20

## Added
- `agents/scripts/agent_deploy.py` & `agents/scripts/agent_check.py`: Implemented ADR-016 Gemini Enterprise user OAuth delegation and dual-path authentication (`AB#54694`). Enforces `user_authorization: true` across all configured slots when `tools.mcp` is non-empty or `ge_authorized_tool` / `GeminiEnterpriseUserAuthorizedTool` / `get_delegated_access_token` is referenced, synchronizes the shared Discovery Engine `Authorization` resource (`GE_USER_AUTHORIZATION` / `sgb-ge-user-auth`) via `scripts/ensure_ge_authorization.py`, passes `--authorization-id` during `publish`, injects `AUTH_ID` and strips `ADK_LOCAL_DEV` in `_stage_for_agents_cli()`, rejects `ADK_LOCAL_DEV` in `deploy/*.env`, and injects `ADK_LOCAL_DEV=1` into the `adk eval` subprocess in `eval_agent()` so CI evaluations authenticate with the WIF service account bearer token while deployed Reasoning Engines strictly enforce end-user OAuth consent.

## Fixed
- `agents/deploy.yml`: the "Prepare environment configuration" step injects the feedback salt (ADR-011) from the variable group variable `sgb-agent-feedback-salt` into the agent's `.env.<env>` and `.env` before the eval gate and the deploy read them (`AB#55100`). The salt stays out of git (the committed file keeps it empty); the value is never printed; an unset variable fails the step with a clear error unless the agent has `SGB_FEEDBACK_DISABLED=true`. The variable group contract is documented in the README.
- `pipelines/agent-delivery.yml`: the repo unit-test step also installs `python-docx`, so tests that use `pytest.importorskip("docx")` run in CI instead of being skipped. Without it, any agent with feedback enabled crashed at startup in the eval step (`SGB_FEEDBACK_SALT is not set`).

---

# v1.2.0 - 2026-10-19

## Added
- `pipelines/agent-delivery.yml`, `agents/retire.yml`, and `agents/scripts/agent_deploy.py`: Added idempotent `action: retire` parameter and workflow (`retireEngine`) to decommission Vertex AI Reasoning Engines, delete Gemini Enterprise assistant listings, and purge GCS engine state (`AB#55096`).
- `agents/scripts/agent_check.py` and `agents/scripts/agent_deploy.py`: Implemented ADR-014 per-environment `listing_users` validation and publish-time IAM policy enforcement (`roles/discoveryengine.agentUser` bound exclusively to named `@sgb-smit.group` user accounts, forbidding broad groups or cross-environment leakage) (`AB#55096`).
- `agents/scripts/agent_check.py`: Added `_check_env_isolation` gate to enforce strict project ID and GCS bucket separation between development and production environments (`AB#55090`).
- `agents/deploy.yml` and `agents/scripts/agent_deploy.py`: Added automated four-eyes gatekeeper approval check pre-flight gate (`check-approval`) querying Azure DevOps REST API to ensure production deployments are approved by an independent engineer (`AB#55089`).

## Changed
- `agents/scripts/agent_check.py` and `agents/scripts/agent_deploy.py`: Removed `.eval-pass.json` stamp generation and pre-deploy stamp verification in favor of executing trajectory evaluations directly within the pipeline flow (`AB#55093`).

---

# v1.1.0 - 2026-10-16

## Added
- `gcp/pre-flight.yml` (`Pre_Flight` stage in `pipelines/terraform.yml`): verifies target GCP project existence, ensures Terraform GCS state buckets (`devGcsBucket`, `prodGcsBucket`) exist with versioning enabled, and enables baseline APIs (`serviceusage.googleapis.com`, `cloudresourcemanager.googleapis.com`, `iam.googleapis.com`, `storage.googleapis.com`) on `main` builds (skipped on pull requests so unmerged code never mutates GCP).
- Conditional `enableDev` boolean parameter (default `true`) in `pipelines/terraform.yml` to support both dual-environment (`dev` + `prod`) and production-only (`sgb-dp-platform`) repositories.
- Workload-specific Azure DevOps Variable Group parameters (`devVariableGroup`, `prodVariableGroup`) and environment name parameters in `pipelines/terraform.yml`, `terraform/plan.yml`, and `terraform/apply.yml`.
- Enforced Checkov IaC static analysis (`checkovSoftFail: false` by default) with configurable `checkovSkipChecks` parameter across `pipelines/terraform.yml`, `terraform/checks.yml`, and `security/checkov.yml`.
- Custom Gitleaks configuration support in `security/gitleaks.yml`: automatically detects and applies repository-root `.gitleaks.toml` (`--config`) and `.gitleaksignore` (`--gitleaks-ignore-path`) when present (`v1.1.0-rc.6`).
- Automated Dataform compilation check (`npx @dataform/cli compile`) in `terraform/checks.yml` when `workflow_settings.yaml` is present in the consumer repository (`v1.1.0-rc.6`).
- `debugClaims` boolean parameter (default `false`) in `gcp/wif-auth.yml` for inspecting Azure DevOps OIDC token claims during Workload Identity Federation troubleshooting.
- `pipelines/agent-delivery.yml`, `agents/deploy.yml`, `agents/rollback.yml`, and `agents/scripts/agent_deploy.py`: centralized `sgb-dp-agents` delivery pipeline (`AB#54694`) that runs quality gates, trajectory evaluation (`eval`), Vertex AI Agent Engine deployment, Gemini Enterprise app registration, post-deploy verification, live `stream_query` smoke probe (`smoke`), and manual engine rollback (`action: rollback` via `rollbackEngine`).
- `agents/scripts/agent_check.py` and `agents/scripts/agent_manifest.py`: centralized agent quality gates (`check`, `check --all`, `check-skills`, `sync-skills`, `eval`) and `agent.yaml` parser executed directly from the template repository.
- `pipelines/mcp-delivery.yml`, `mcp/deploy.yml`, `mcp/rollback.yml`, and `mcp/scripts/` (`mcp_deploy.py`, `mcp_check.py`, `mcp_manifest.py`): centralized `sgb-dp-mcp` Cloud Run v2 delivery pipeline (`AB#54695`) enforcing the 5 MCP security & governance gates (`validate_mcp_yaml`, `check_iam_groups_only`, `check_ast_auth_guardrail`, `check_tool_descriptions`, `check_dockerfile`, `check_no_secrets`, `diff_schema`), Trivy container scanning, Cloud Run v2 deployment, `/healthz` readiness verification, Google Cloud Agent Registry synchronization, and revision traffic rollback (`action: rollback` via `rollbackRevision`).
- `tests/test_mcp_scripts.py`: unit test suite for `mcp/scripts/` and the MCP pipeline templates.

## Fixed
- `agents/deploy.yml`: enforce `and(succeeded(), ne(variables['SKIP_DEPLOY'], 'true'))` on downstream deploy, publish, verify, and smoke steps so a failed upstream gate halts execution.
- `agents/scripts/agent_deploy.py`: explicitly detach leftover `agent_gateway_config` via PATCH update-mask and pass `--no-agent-identity` when `gateway_attached: false` in `agent.yaml`.

---

# v1.0.0 - 2026-04-08

## Added
- Initial release of centralized Terraform and security pipeline templates (`pipelines/terraform.yml`, `terraform/`, `gcp/wif-auth.yml`, `security/`).
