---
title: "Troubleshoot agent runtime failure"
type: runbook
status: active
owner_role: "Platform support engineer"
skill: ".agents/skills/troubleshooting/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Troubleshoot agent runtime failure

## 1. Outcome

The root cause of an agent runtime failure (container exit, 5xx gateway error, tool timeout, or IAM permission denial) in Vertex AI Reasoning Engine is identified and documented with log traces and an actionable remediation plan.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Reasoning Engine resource name |
| `project_id` | `ssg-prj-agents-dev` or `ssg-prj-agents-prod` | Target GCP project |
| `time_window` | `1h` | Incident timeframe |

Required access: Viewer permissions on Cloud Logging (`roles/logging.viewer`) and Cloud Trace (`roles/cloudtrace.user`) in the target project.

## 3. Steps

1. Query Vertex AI Reasoning Engine error logs:

   ```bash
   gcloud logging read \
     'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND severity>=ERROR' \
     --project="ssg-prj-agents-dev" \
     --limit=25 \
     --format="table(timestamp, textPayload, jsonPayload.message)"
   ```

   Expected result: List of recent error entries with timestamps and error stack traces.

2. Inspect the agent runtime service account IAM roles:

   ```bash
   gcloud projects get-iam-policy ssg-prj-agents-dev \
     --flatten="bindings[].members" \
     --format="table(bindings.role)" \
     --filter="bindings.members:sa-sgb-<agent_name>@ssg-prj-agents-dev.iam.gserviceaccount.com"
   ```

   Expected result: Service account possesses `roles/aiplatform.user`, `roles/run.invoker`, and `roles/storage.objectAdmin`.

3. Check Cloud Run FastMCP microservice health:

   ```bash
   gcloud run services describe sgb-mcp-<tool-name> \
     --project="ssg-prj-mcp-dev" \
     --region="europe-west1" \
     --format="value(status.conditions[0].status)"
   ```

   Expected result: Status returns `True`.

4. Check Cloud Trace latencies:
   - Filter traces by service name: `agent-<agent_name>`.
   - Inspect waterfall latency across LLM generation and tool call execution.

   Expected result: Bottleneck step (model latency vs. tool network timeout) is isolated.

## 4. Verification

- Confirm successful diagnostic isolation:

  ```bash
  gcloud logging read \
    'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND textPayload:"Health check"' \
    --project="ssg-prj-agents-dev" \
    --limit=1
  ```

## 5. Rollback

1. If an immediate hotfix is required:
   - Restart Reasoning Engine container or switch traffic to the fallback slot.
   - Revert recent code or configuration commits following [Deploy and publish agent to Gemini Enterprise](deploy-and-publish-agent-to-gemini-enterprise.md).

## 6. Used by

- Playbooks: [FastMCP circuit breaker incident](../04-playbooks/fastmcp-circuit-breaker-incident.md), [Pipeline gate failures](../04-playbooks/pipeline-gate-failures.md)
- Architecture: [Detached gateway posture](../01-agent-architecture/detached-gateway-posture.md)
