---
type: ArchitecturePattern
title: "Model Lifecycle Management and EU Region Upgrades"
status: stable
---

# Model Lifecycle Management and EU Region Upgrades

## 1. Overview & Regulatory Guardrails

All foundation models deployed across the SGB-SMIT Agent Platform must comply with strict European Union data residency regulations (`europe-west1` / `europe-west3`). To prevent unexpected service outages caused by premature adoption of unverified model snapshots, the platform enforces an automated discovery and cooldown architecture.

```mermaid
flowchart TD
    Cron["Daily Discovery Cron<br/>(scripts/model_scanner.py)"] -->|"Query Vertex AI API"| EU["Vertex EU Model Endpoints<br/>(europe-west1 / eu)"]
    EU -->|"Discovered Snapshots"| Catalog["Model Catalog Tracker<br/>(scripts/model_catalog.py)"]
    Catalog -->|"Check Bake Period >= 7 Days"| Gate{"Cooldown Met?"}
    Gate -->|No| Block["Hold in Pending Catalog<br/>(Audit Cooldown State)"]
    Gate -->|Yes| Sync["Update Config<br/>(config/supported-models.json)"]
    Sync --> PR["Open Automated Model Bump PR<br/>(tasks.py bump-model)"]
    PR --> EvalGate["Run Quality Gate<br/>(tasks.py eval)"]
```

## 2. The 7-Day Bake Cooldown Rule

Before any newly released model version (e.g. `gemini-3.8-flash` or `gemini-2.5-pro`) can be introduced into `config/supported-models.json`, it must remain active and stable in European regional endpoints for at least **7 full calendar days** (168 hours).

### Rationale
- Protects against regional endpoint cold-start instability and undocumented API regressions.
- Guarantees that upstream Vertex AI regional mTLS endpoints (`aiplatform.eu.rep.googleapis.com`) have completed cross-datacenter routing convergence.
- Allows the engineering team to benchmark latency, rate limits, and context window quotas under non-production loads.

## 3. Automation Scripts & Tooling

### 3.1 Model Scanner (`scripts/model_scanner.py`)
Queries the Vertex AI Model Garden and Discovery Engine APIs directly across European regions to detect new model availability and deprecation notices.

### 3.2 Catalog Tracker (`scripts/model_catalog.py`)
Maintains timestamped discovery records in `config/model-catalog-history.json`, verifying whether candidate models have cleared the 7-day cooldown requirement.

### 3.3 CLI Commands in `tasks.py`
- `uv run tasks.py sync-models`: Queries live endpoints, audits cooldown status, and updates `config/supported-models.json`.
- `uv run tasks.py bump-model <agent> --model <model-id>`: Updates the target agent's `.env.example` and manifest, then executes `tasks.py eval` to ensure quality thresholds remain satisfied before raising a pull request.

## 4. Current Approved EU Model Baseline

| Model ID | Region | Status | Recommended Workload |
| :--- | :--- | :--- | :--- |
| `gemini-2.5-flash` | `europe-west1` | **Stable (Default)** | High-throughput, latency-sensitive multi-turn reasoning and tool dispatch. |
| `gemini-2.5-pro` | `europe-west1` | **Stable** | Complex legal contract analysis, multi-document synthesis, and arbitration. |
| `gemini-3.8-flash` | `europe-west1` / `eu` | **Under Evaluation** | Advanced reasoning speedup (subject to regional mTLS stability checks). |

## 5. Cross-References
- [Declarative Lifecycle](declarative-lifecycle.md)
- [Evaluation and Golden Datasets](../02-agent-development-guide/evaluation-and-golden-datasets.md)
- [Model Gate Playbook](../04-playbooks/pipeline-gate-failures.md)
