---
name: agent-registry
description: Inspect and explain agents, A2A agent cards, catalog services, and MCP servers surfaced in Google Cloud Agent Registry across dev (ssg-prj-agents-dev) and prod (ssg-prj-agents-prod). Use when the user asks what agents or MCP tools are registered, surfaced in Agent Registry, visible to SAP LeanIX discovery, or how an agent is registered in dev vs prod.
---

# Inspect Google Cloud Agent Registry (`dev` & `prod`)

Where Agent Registry resources live is fixed by the platform:

| What | Dev (`env=dev`) | Prod (`env=prod`) |
|------|-----------------|-------------------|
| **Agent Registry & Reasoning Engine Project** | `ssg-prj-agents-dev` (`europe-west1`) | `ssg-prj-agents-prod` (`europe-west1`) |
| **Gemini Enterprise App Project** | `ssg-prj-agent-apps-prod` (`eu`, app `gemini-enterprise-app-dev_1789459096736`) | `ssg-prj-agent-apps-prod` (`eu`, app `gemini-enterprise-app-prod`) |
| **SAP LeanIX Discovery SA** | `sa-leanix-discovery@ssg-prj-agents-dev.iam.gserviceaccount.com` | `sa-leanix-discovery@ssg-prj-agents-prod.iam.gserviceaccount.com` |

> **Important**: Google Cloud Agent Registry entries (`agents`, `services`, `mcpServers`) always live in the **agent runtime project** (`ssg-prj-agents-dev` for dev, `ssg-prj-agents-prod` for prod) in `europe-west1` — **never** in `ssg-prj-agent-apps-prod` (which only hosts the Gemini Enterprise `eu` apps and OAuth authorizations).

## When to use

- The user asks which agents, catalog services, or MCP servers are surfaced in Google Cloud Agent Registry (`dev` or `prod`).
- The user wants to check Agent Registry details for a specific agent (e.g. `sgb_contract_agent`, `sgb_deal_desk_agent`) from Antigravity chat.
- The user asks whether an agent or its MCP tools are visible to SAP LeanIX discovery in `ssg-prj-agents-dev` or `ssg-prj-agents-prod`.

## Steps

1. Run the read-only inspection command from the repo root:

       python3 tasks.py inspect-registry --env all

   To filter to a single environment or agent:

       python3 tasks.py inspect-registry --env dev --agent <name>
       python3 tasks.py inspect-registry --env prod --agent <name>

2. Compare the live output against the repository configuration:
   - `agents/<name>/agent.yaml` (`environments.dev.live` and `environments.prod.live`, plus `tools.mcp` and `tools.apis`).
   - `infra/environments/dev.tfvars` and `infra/environments/prod.tfvars` (`agent_services` map provisioned via `module "agent_registry"`).
3. Summarize for the user:
   - **Surfaced Agents (`locations/europe-west1/agents`)**: Reasoning Engines auto-discovered by Vertex AI plus any `A2A_AGENT_CARD` catalog entries (`<slug>-<slot>`).
   - **Catalog Services (`locations/europe-west1/services`)**: Agent cards (`<slug>-<slot>`), engine endpoints (`catalog-<slug>-<slot>`), and MCP/API tool catalog entries (`catalog-<slug>-<tool>`).
   - **How updates work**: Both Terraform (`google_agent_registry_service`) and the CI/CD pipeline (`agent_deploy.py publish` / `register`) perform idempotent upserts (`GET` -> `PATCH` with `updateMask` if the entry exists, `POST` only if `404`), so existing entries are updated in-place without duplication.

## Check

- `python3 tasks.py inspect-registry` exits with code `0` and prints the live `dev` (`ssg-prj-agents-dev`) and `prod` (`ssg-prj-agents-prod`) registry state.

## Done

The user has a clear summary of the live Agent Registry state in `ssg-prj-agents-dev` and `ssg-prj-agents-prod` and how it maps to `agent.yaml`.

## Never

- Never register or mutate Agent Registry resources in `ssg-prj-agent-apps-prod`; Agent Registry belongs strictly in `ssg-prj-agents-dev` and `ssg-prj-agents-prod`.
- Never run manual `POST`/`PATCH`/`DELETE` calls against Agent Registry from a laptop; registration and updates happen through the `sgb-dp-agents` pipeline (`agent_deploy.py publish` / `register`) and Terraform (`pipelines/infra.yml`).
- Edit skills in `.agents/skills/`; `.claude/skills` is a symlink to it. Never replace the link with a folder.
