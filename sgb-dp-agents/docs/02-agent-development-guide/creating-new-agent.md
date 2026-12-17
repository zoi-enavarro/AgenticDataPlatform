---
type: Standard
title: "Creating a New Agent from Scaffolding to Manifest"
status: stable
---

# Creating a New Agent from Scaffolding to Manifest

## 1. Executive Group Naming Convention

All AI agents created across the SGB-SMIT Group must declare an `agent_id` adhering to the official Group Naming Convention:

$$\text{[Country]}-\text{[Company]}-\text{[Department]}-\text{[Function]}$$

### 1.1 Specification Rules
- **Country**: 2-letter ISO code (`DE`, `NL`, `MY`, `US`) or `GLB` for global services.
- **Company**: 3–4 character entity code (`GRP` for Group-wide, `SGB`, `SMIT`, `OTC`).
- **Department**: Standard business functional code:
  - `SALES` (Commercial & Tendering)
  - `LEGAL` (Legal & Compliance)
  - `ENG` (Engineering & Design)
  - `IT` (Information Technology & AI)
  - `HR` (Human Resources)
  - `FIN` (Finance & Controlling)
  - `OPS` (Operations & SCM)
- **Function**: CamelCase descriptor of the agent's core capability (1–30 characters).
- **Prohibited Suffixes**: Words such as `Agent`, `Bot`, `Copilot`, and `Assistant` are **strictly forbidden** in the Function segment.

### 1.2 Approved Examples
- `GLB-GRP-LEGAL-ContractReview` (Valid global contract analysis)
- `DE-SGB-SALES-QuotationDraft` (Valid German sales quotation)
- `NL-SMIT-OPS-TransformerInspection` (Valid Dutch operations service)

## 2. Step-by-Step Creation Workflow

### Step 1: Create Dedicated Feature Branch
Branches must follow the `<department>/<agent-name>` convention:
```bash
git checkout -b legal/contract-analyzer
```
For adding a feature to an existing agent: `<department>/<agent-name>/feature-<feature-name>`.

Background on the scheme:

- `department` is the optional `department` field of `agent.yaml` (a short slug matching `^[a-z][a-z0-9-]{0,30}$`, validated by `tasks.py check`). It is used literally as a git path segment. For a new agent it is asked once and written into `agent.yaml`; for a feature on an existing agent it is read from there (asked once only for a legacy agent that has none).
- The feature separator is `-` (`feature-<name>`), not `:`: a colon is not a legal character in a git ref. `feature-<name>` also keeps the branch at three path segments instead of adding a fourth `feature/<name>` segment.
- Deleting the branch after merge is not enforced per pull request. It is the Azure DevOps repo policy "delete source branch after merge", set as the default completion option on `sgb-dp-agents`.

### Step 2: Scaffold from Template
Run the scaffolding generator:
```bash
uv run python tasks.py new-agent contract_analyzer
```
This generates the directory `agents/contract_analyzer/` initialized from `templates/agent/`.

### Step 3: Populate `agent.yaml`
Edit `agents/contract_analyzer/agent.yaml` to specify required fields:
```yaml
schema_version: 2
template_version: 1.4.0
name: contract_analyzer
agent_id: GLB-GRP-LEGAL-ContractReview
display_name: contract-analyzer
description: "Evaluates international commercial contracts against SGB legal policy."
owner: "Bernhard Kühn"
business_units: [dt, pt, lpt]
department: legal

tools:
  own: [extract_clauses, evaluate_liability]
  mcp: []

environments:
  dev:
    live:
      engine: ""
      region: europe-west1
      protected: false
      gateway_attached: false
      listing_users:
        - bernhard.kuehn@sgb-smit.group

quality:
  tool_trajectory_avg_score: 0.85
  response_match_score: 0.50
```

### Step 4: Configure Output Bucket (If Needed) & Verify Local Integrity
If the agent writes user-downloadable artifacts (such as PDFs) to a dedicated GCS bucket:
- Declare a `resource "google_storage_bucket" "output"` (`location = var.data_location`, `uniform_bucket_level_access = true`, `public_access_prevention = "enforced"`, `versioning { enabled = true }`) in `agents/<name>/infra/main.tf` — `resolve_output_bucket` only manages bucket IAM when `infra/*.tf` declares a `google_storage_bucket` resource.
- Set matching `output_bucket` in `agents/<name>/infra/environments/{dev,prod}.tfvars` and `GCS_BUCKET` in `agents/<name>/deploy/{dev,prod}.env`.
- Leave `environments.<env>.live.engine` as `""` and **never** add `engine_id` or per-engine `google_storage_bucket_iam_*` / `google_service_account_iam_*` resources in Terraform — `agent_deploy.py` automatically grants the newly created engine's `principal://` identity `roles/storage.objectCreator` and `roles/storage.objectViewer` by default (or allowlisted `storage.roles` in `agent.yaml`, such as `roles/storage.objectUser` for versioned mutable state stores) plus `roles/iam.serviceAccountTokenCreator` when `GCS_REPORT_SIGNER_SA` is set in `deploy/{dev,prod}.env` (`AB#56075`, `AB#56960`).

Run verification to ensure all placeholders are replaced and unit tests pass:
```bash
uv run python tasks.py check contract_analyzer
```

## 3. Directory Layout of an Agent

```text
agents/<name>/
├── agent.yaml               # Declarative manifest contract
├── AGENTS.md                # AI pairing rules for this agent
├── CLAUDE.md, GEMINI.md     # IDE pointers
├── docs/spec.md             # Functional specification
├── <name>/                  # Core Python package deployed to Reasoning Engine
│   ├── __init__.py          # Exposes root_agent and app
│   ├── agent.py             # ADK wiring: model, prompt, tools
│   ├── fast_api_app.py      # FastAPI container entrypoint
│   ├── instructions/        # System prompt and domain checklists
│   ├── rules/               # Deterministic business logic (Python)
│   ├── knowledge/           # Static YAML lookup tables
│   └── tools/               # Tool signatures exposed to the LLM
└── tests/
    ├── test_*.py            # Fast, offline pytest unit tests
    └── eval/                # Golden eval dataset and test_config.json
```

## 4. Cross-References
- [Getting Started](getting-started.md)
- [Prompt Authoring](authoring-instructions-and-prompts.md)
- [Scaffold Runbook](../03-runbooks/scaffold-new-adk-agent.md)
