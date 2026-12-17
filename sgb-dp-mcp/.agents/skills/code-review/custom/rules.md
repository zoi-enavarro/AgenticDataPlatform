# `sgb-dp-mcp` Custom Code Review Rules (`custom/rules.md`)

## 1. Objective Hard Violations (`category: "hard_violation"` -> `CLEAR_FAIL`)

- **`MCP-MANIFEST-001` (Valid `mcp/<name>/mcp.yaml` Schema v1 Contract)**: Every MCP server under `mcp/<name>/` MUST include a valid `mcp.yaml` manifest conforming to schema v1 (`schema_version: 1`, `name`, `description`, `owner`, `leanix_app_id`, `runtime.region: europe-west1`, `data_product.dataplex_policy_tag`, `entitlements.visibility.allowed_users` containing only named `@sgb-smit.group` emails, and a `tools` list where each tool declares `name`, semantic `version` `X.Y.Z`, `description`, and `annotations`) along with unit tests under `mcp/<name>/tests/test_*.py`.
- **`MCP-SECURITY-001` (ADR-010 / ADR-016 Delegated Auth, Least-Privilege SA & Internal Ingress)**:
  1. Every MCP server MUST mount `sgb_mcp_core.auth` middleware and extract user identity/tokens from `X-Delegated-Authorization` / `Authorization` headers; falling back to ambient `google.auth.default()` credentials inside tool handlers is a hard violation.
  2. Runtime service accounts (`sa-mcp-*`) MUST hold zero BigQuery or Cloud Storage data-access roles (`roles/bigquery.*`, `roles/storage.*`).
  3. Cloud Run v2 MCP services MUST enforce `INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER` and every `mcp/<name>/Dockerfile` MUST run as a non-root `USER`.
- **`MCP-PORTABILITY-001` (No `.sh` or `Makefile` Scripts)**: MCP server directories (`mcp/<name>/`) MUST NOT introduce `.sh` scripts or `Makefile` targets; all automation must be Python-based (`tasks.py`).

## 2. Ambiguous / Architectural Escalation Triggers (`category: "judgement_call"` -> `AMBIGUOUS_ESCALATE_HUMAN`)

- **`MCP-TOOL-001` (Breaking MCP Tool Schema Changes)**: Renaming or removing existing `@mcp.tool()` parameters or changing return payload shapes consumed by downstream ADK agents without a major version bump in `tools[].version` and explicit work item acceptance criteria.
- **`MCP-EGRESS-001` (New Downstream External Systems or Policy Tags)**: Introducing outbound network calls to new third-party APIs, internal enterprise systems, or modifying `data_product.dataplex_policy_tag` classifications requires human architectural review.
