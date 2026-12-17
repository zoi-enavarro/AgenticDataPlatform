---
type: TechnicalConcept
title: "Agent Deployment Pipeline & Lifecycle Concept"
status: deprecated
---

# Agent Deployment Pipeline & Lifecycle Concept

> [!NOTE]
> **Superseded**: This draft document has been superseded by the canonical OKF concept [`docs/02-architecture/concepts/agent-delivery-pipeline.md`](agent-delivery-pipeline.md). Refer to `agent-delivery-pipeline.md` for the authoritative five-stage CI/CD pipeline and single-engine architecture.

Status: Superseded by [`docs/02-architecture/concepts/agent-delivery-pipeline.md`](agent-delivery-pipeline.md).

## Promotion Path

```
agents/<name>/** changes
  -> Stage 1: tasks.py check <name>  (unit tests, manifest, feedback-wiring, guardrails)
  -> Stage 2: deploy to dev/canary slot (ssg-prj-agents-dev)
  -> Stage 3: tasks.py eval <name>  (ADK eval set against quality thresholds)
  -> Stage 4: manual approval gate (Azure DevOps Environment "agents-prod")
  -> Stage 5: deploy to prod slot (ssg-prj-agents-prod), gateway_attached: true enforced
  -> Stage 6: publish listing to the prod Gemini Enterprise app
```

This mirrors `tasks.py`'s own `check`/`eval`/`deploy`/`publish` commands exactly —
the pipeline in `pipelines/agent.yml` is a thin CI wrapper around the same commands
a developer already runs locally, not a separate deployment mechanism.

## Environment Variables & Secrets

- `SGB_FEEDBACK_SALT` (ADR-011): injected from Secret Manager at deploy time, never
  committed.
- `*_MCP_URL` variables: resolved from each MCP server's `module.mcp_server_runtime`
  Terraform output (see `mcp-infrastructure-concept.md`), injected via
  `--update-env-vars` at the `agents-cli deploy` step, matching the existing pattern
  in `agents/sgb_contract_agent/Makefile`'s `deploy-agent-prod` target.

## Rollback

Each `agents-cli deploy` call targets a named slot (`live` or `canary`, per
`agent.yaml`'s `environments.<env>.<slot>` schema). Rollback is: redeploy the
previous container image tag to the same slot, then re-run Stage 3's eval gate
before re-promoting traffic — no blue-green infrastructure exists yet; this is a
recorded limitation, not a solved problem, pending AB#53987's DevOps review.

## Open Items (not resolved by this doc)

- Exact Azure DevOps WIF service connection names (`gcp-wif-agents-dev` /
  `gcp-wif-agent-apps-prod` were used as placeholders in earlier sprint planning —
  confirm the real names with DevOps before `pipelines/agent.yml` can actually run).
- The Azure DevOps Environment name and approval group for Stage 4.
