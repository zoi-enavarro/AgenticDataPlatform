---
name: troubleshooting
description: Fixes for errors that come up while building, running, evaluating or deploying an agent in this repo - missing tools, credentials, model 404s, check failures, playground, eval and deploy permission errors. Use whenever a command fails or the user is blocked, before retrying.
---

# Troubleshooting

## When to use

Any command fails or the user reports a blocker. Fix the cause, then repeat
the step that failed. Do not move to the next phase while blocked.

## Steps

1. Find the symptom in the table and apply the fix.

   | Symptom | Cause | Fix |
   |---------|-------|-----|
   | `uv: command not found` | uv not installed | Ask, then run `winget install --id astral-sh.uv -e` and restart the coding tool |
   | `doctor` FAIL lines | Missing tool or sign-in | Apply the `fix:` printed under each line |
   | `Missing:` list from `deploy` or `publish` | A value the developer has not given yet | Ask the developer for every item in one chat message, write the answers, run again |
   | `publish` 400 `authorizations/<id> is used by another agent` | Discovery Engine binds an authorization to one agent and another agent already holds this ID (an old pipeline-templates release used one shared `sgb-ge-user-auth`) | Use a templates release with `ge_authorization_id` (one `sgb-ge-user-auth-<agent>` per agent, created by `publish`); never point two agents at the same authorization |
   | `publish` 403 on the Gemini Enterprise app | No rights on the dev app in `ssg-prj-agent-apps-prod` | Platform team grants the developer rights to register agents there |
   | `publish` registered but access not set | Listing not found or IAM call refused | Share the agent with the group in the Gemini Enterprise console, as printed; tell the platform team |
   | `PERMISSION_DENIED` or `DefaultCredentialsError` | No application default credentials | Tell the developer a browser will open, then run `gcloud auth application-default login` |
   | Model call returns 404 | Model not published in `GOOGLE_CLOUD_LOCATION` | Keep `GOOGLE_CLOUD_LOCATION=eu` with `AGENT_MODEL=gemini-3.8-flash` as in `.env.example` |
   | `check` FAIL lines | Agent does not match the standard | Use the fix table in `.agents/skills/verify-agent/SKILL.md` |
   | `agent.yaml: line N: ...` | YAML outside the supported subset | Block style only; no `{a: b}`; spaces, not tabs |
   | Playground lists no agent | Started from the wrong folder | Run `uv run adk web .` from `agents/<name>/` |
   | `ModuleNotFoundError` in tests or playground | Dependencies not installed | `uv sync` in `agents/<name>/`; add missing packages to `pyproject.toml` |
   | `eval` fails on imports | Eval extras missing | `pyproject.toml` needs the `eval` dependency group from the template |
   | `Deploy stopped: no passing eval is recorded ...` or `... changed since its last passing eval` | `deploy --run` needs a current eval pass and there is no override | Run `uv run tasks.py eval <name>` (tell the developer it calls the model), then deploy again; do not edit the agent during the eval |
   | `deploy` refuses: protected | Slot serves live users | Deploy to another slot or a new engine; never to a protected one |
   | `deploy` refuses: prod | Prod goes through the pipeline | Promote via pull request and pipeline (ADR-009) |
   | Deploy `PERMISSION_DENIED` on reasoningEngines | No deploy rights | User requests the `agents-dev-admin` PAM grant |
   | Tool call to MCP returns 401 or 403 | Agent may not call the Cloud Run service | Platform team grants `roles/run.invoker` from the `sgb-dp-mcp` repo |
   | Outbound call blocked after deploy | Host not on the egress allowlist | Add it to `egress_hostnames`; platform team applies it in `infra/` |
   | Changed `.env` has no effect on the deployed agent | `.env` values are sent to the engine at deploy time | Deploy again |
   | `deploy` refuses: display name already used | An engine with this `display_name` exists and `agent.yaml` pins none | Ask if it's this agent's engine; if yes, put its ID in the slot's `engine`, otherwise change `display_name` |
   | `deploy` refuses: could not list engines | Application default credentials missing or for the wrong account | Tell the developer a browser will open, then run `gcloud auth application-default login` with the SGB account |
   | `agents-cli`: "display name ... but expected" | The pinned engine has another display name | The slot's `engine` points at the wrong engine; fix it in `agent.yaml` |
   | `agents-cli`: "Dockerfile not found" | Agent created before template 1.3.0 | It deploys with `adk deploy` until migrated; don't add a Dockerfile by hand |
   | `uv lock` fails during deploy | A `../../libs/...` dependency is missing or broken | Fix the library under `libs/`, then deploy again |

2. If the symptom is not in the table, read the full error, find the failing
   file and line, and explain the cause to the user before changing anything.

## Check

The step that failed now succeeds.

## Done

The blocker is gone and the user is back in the phase where it happened.

## Never

- Don't work around a permission error by using another identity or key.
- Don't disable a check, test or safety guard in `tasks.py` to get past an error.
