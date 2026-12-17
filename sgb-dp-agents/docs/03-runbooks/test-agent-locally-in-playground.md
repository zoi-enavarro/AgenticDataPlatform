---
title: "Test agent locally in playground"
type: runbook
status: active
owner_role: "Agent engineer"
skill: ".agents/skills/run-locally/SKILL.md"
generated: false
stale_after: "2027-02-15"
---

# Test agent locally in playground

## 1. Outcome

The agent executes locally in an interactive session on the developer workstation, successfully interacting with candidate foundation models on Vertex AI and local mock or staging MCP tools without deploying to Google Cloud.

## 2. Inputs and prerequisites

| Input | Example | Where it comes from |
| :--- | :--- | :--- |
| `agent_name` | `sgb_contract_agent` | Directory name under `agents/` |
| `.env` | Local environment variables | Initialized from `.env.example` |
| `ADC` | Active Google OAuth token | `gcloud auth application-default login` |

Required access: Application Default Credentials with `roles/aiplatform.user` on `ssg-prj-agents-dev`.

## 3. Steps

1. Authenticate local Application Default Credentials:

   ```bash
   gcloud auth application-default login
   ```

   Expected result: Credentials saved to `~/.config/gcloud/application_default_credentials.json`.

2. Initialize local `.env` configuration:

   ```bash
   cp agents/<agent_name>/.env.example agents/<agent_name>/.env
   ```

   Expected result: `.env` file created with `ADK_LOCAL_DEV=true`.

3. Launch the local interactive playground:

   ```bash
   uv run python tasks.py playground <agent_name>
   ```

   Expected result: Interactive playground session opens in terminal or local web browser (`http://localhost:8080`).

4. Execute sample prompts to test reasoning and tool invocation:
   - Provide a representative domain prompt.
   - Observe model thoughts, tool arguments, and output formatting.

   Expected result: Agent invokes declared tools and returns formatted response without unhandled exceptions.

## 4. Verification

- Verify that agent initializes and loads all declared tools:

  ```bash
  python3 -c "
  import importlib
  mod = importlib.import_module('agents.<agent_name>.agent')
  print('Agent initialized successfully:', mod)
  "
  ```

## 5. Rollback

1. If local playground fails to start:
   - Check local credentials: `gcloud auth print-access-token`.
   - Remove corrupted local `.env` and recreate from `.env.example`.
   - Clear python cache: `find . -name "__pycache__" -exec rm -rf {} +`.

## 6. Used by

- Playbooks: [Hallucination mitigation and grounding](../04-playbooks/hallucination-mitigation.md), [FastMCP circuit breaker incident](../04-playbooks/fastmcp-circuit-breaker-incident.md)
- Architecture: [Getting started](../02-agent-development-guide/getting-started.md)
