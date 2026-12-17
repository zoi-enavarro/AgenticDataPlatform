# Agent Factory

How to add a new agent to the SGB agent fleet.

## Agent Gateway Architecture & Egress Resolution (Google Support Case #75737669)

Attaching reasoning engines to the central Agent Gateway (`AGENT_TO_ANYWHERE`) is
**fully operational**. Earlier testing observed 403 `default_denied` errors
when attaching an engine, which were investigated with Google Cloud Support
(Case #75737669). The root cause and mechanics are documented below:

### 1. The `240.0.0.2:443` Destination in Secure Web Proxy Logs
When a Reasoning Engine runtime container is bound to an Agent Gateway configured
with `AGENT_TO_ANYWHERE`, the tenant VPC uses a Cloud DNS policy that steers all
outbound traffic to a Private Service Connect (PSC) endpoint at `240.0.0.2`.
This endpoint backs Google's managed Secure Web Proxy (SWP).

As a result, in gateway proxy logs, outer connections will always appear as:
```text
CONNECT 240.0.0.2:443
```
Google does **not** allowlist `240.0.0.2` globally, as doing so would bypass
domain-level governance. Instead, the proxy terminates the HTTP CONNECT tunnel and
inspects the internal SNI / Host header against the FQDNs registered in the
Agent Registry.

### 2. Exact Hostname Matching (No Wildcards)
Google Secure Web Proxy performs strict exact-string matching. Wildcard patterns
(such as `*.googleapis.com` or `*.run.app`) are **not supported**.

### 3. Required REST and gRPC Hostname Permutations
The Vertex AI Python SDK and Google API client libraries use multiple regional
and global endpoints that must all be registered in the Agent Registry:
- `aiplatform.googleapis.com`
- `europe-west1-aiplatform.googleapis.com`
- `aiplatform.eu.rep.googleapis.com` (EU multi-region)
- `storage.googleapis.com`
- `oauth2.googleapis.com`
- `iamcredentials.googleapis.com`
- `logging.googleapis.com`
- `monitoring.googleapis.com`
- `cloudresourcemanager.googleapis.com`
- `networkservices.googleapis.com`

When all required REST/gRPC permutations and MCP Cloud Run hostnames are declared
in `local.baseline_egress_hostnames` and agent `extra_egress_hostnames`, traffic
passes through the gateway with 0 denials.

### 4. Route Compilation Delay
Allow 60–90 seconds after `terraform apply` updates the Agent Registry for SWP
route compilation before testing egress.

### 5. Dual Agent Gateways for Gemini Enterprise Apps
For enterprise chat applications hosted in `ssg-prj-agent-apps-prod` (`eu` multi-region),
dedicated regional gateways are deployed in `europe-west1`:
- `ssg-agent-gateway-dev` (bound to `gemini-enterprise-app-dev_1789459096736`)
- `ssg-agent-gateway-prod` (bound to `gemini-enterprise-app-prod`)

## Division of responsibility

| Owner | Owns |
|---|---|
| `agents-cli` (in `ssg-prj-agents`) | Agent code scaffolding, container build, deploy, Gemini Enterprise publishing |
| Terraform (this repo, `infra/terraform/platform/agent-gateway/`) | The ONE central Agent Gateway, egress allowlist, `roles/iap.egressor` IAM, and the fleet's project API enablement (see [Project APIs](#project-apis)) |
| `scripts/sync_agent_engine_ids.sh` | Carries engine IDs from the agents repo into Terraform |
| `scripts/attach_gateway.sh` | Puts an engine behind the gateway (see blocker above) |

There is **no `agents-cli` command for Agent Gateway**. Deploy with
`agents-cli`, govern with Terraform.

## Project APIs

`infra/terraform/platform/agent-gateway/apis.tf` is the single place that
tracks which GCP APIs this fleet depends on, replacing what used to be a
one-time manual audit
(`agents/sgb_contract_agent/docs/INFRASTRUCTURE_CHANGES.md` in the agents
repo — dated 2026-09-18, never updated since).

Three categories, enabled on `ssg-prj-agents-dev`:

- **Gateway platform** (`gateway_platform_apis`): `networkservices`,
  `networksecurity`, `agentregistry`, `iap`, `agentidentity`,
  `agentidentitycredentials` — what this repo's own Terraform resources
  (the gateway, the registry entries, the IAP egress IAM) need.
- **Agent baseline** (`agent_baseline_apis`): `aiplatform`, `storage`,
  `iamcredentials`, `cloudtrace`, `logging`, `monitoring`, `telemetry`,
  `modelarmor` — what every onboarded agent needs regardless of which one.
  Mirrors `local.baseline_egress_hostnames` in `agents.tf`: that list is
  the egress *allowlist* for this traffic, this one is the *APIs* that
  traffic calls.
- **Container pipeline** (`container_pipeline_apis`): `run`,
  `artifactregistry`, `cloudbuild`, `containerregistry` — building and
  deploying `agent_runtime` containers and their Cloud Run MCP servers.

`ssg-prj-agent-apps-prod` (the Gemini Enterprise host) gets a smaller,
separately-listed set: `discoveryengine`, `agentregistry`, `cloudtrace`,
`logging`, `monitoring`, `telemetry`, `modelarmor`, `storage`.

**Scope discipline.** Both projects are shared with systems outside this
fleet — `ssg-prj-agents-dev` alone has 50 enabled APIs total; only 18
belong here. Never add an API to this catalog just because
`gcloud services list --enabled` shows it enabled — add it only when this
fleet's Terraform or an onboarded agent actually depends on it.

**Known cross-repo duplication.** `agentregistry.googleapis.com` on
`ssg-prj-agent-apps-prod` is also managed by
`agents/sgb_contract_agent/deployment/terraform/apps-project` in the
agents repo — Terraform state that predates this repo's split and has not
been retired. Both states enabling the same already-on API is harmless
(`disable_on_destroy = false` in both), but it means this catalog and that
legacy state can drift out of sync in intent even though the API itself
stays on either way. Retiring that legacy state is out of scope for this
change.

**`ssg-prj-agent-apps-prod` import quirk.** The account used for Terraform
here (`extern.daniel.rauser@sgb-smit.group`) has previously hit
`AUTH_PERMISSION_DENIED` (missing `serviceusage.services.enable`) enabling
an API on this project. Every API `apis.tf` lists for it was already
enabled by someone else before this catalog existed, so its 8 resources
were brought into state with `terraform import`, never `terraform apply`.
If you ever need to add a *new*, not-yet-enabled API to this project's
list, `import` cannot help — get someone with `serviceusage.services.enable`
on `ssg-prj-agent-apps-prod` to enable it first, then import it.

**Checking for drift:** confirm every API this repo declares in `apis.tf`
is still live-enabled (a subset check — not a full mirror of
`gcloud services list --enabled`, which includes many APIs this fleet
doesn't own):

```bash
export CLOUDSDK_CONFIG=/Users/daniel.rauser/dev/ssg-prj-agents/agents/sgb_contract_agent/.gcloud_config
cd /Users/daniel.rauser/dev/ssg-prj-agents-infra/infra/terraform/platform/agent-gateway

gcloud services list --enabled --project=ssg-prj-agents-dev --format="value(config.name)" | sort > /tmp/live-dev.txt
terraform state list | grep 'module.project_apis\["ssg-prj-agents-dev"\]' \
  | sed -E 's/.*api\["(.+)"\]/\1/' | sort > /tmp/declared-dev.txt
comm -23 /tmp/declared-dev.txt /tmp/live-dev.txt
```

Expected output: nothing. Any line printed is a declared API that is no
longer live-enabled — investigate before trusting this catalog again.
Repeat with `ssg-prj-agent-apps-prod` by substituting the project id and
the `for_each` key in the `grep`. There is no automated CI check for this
yet; Task 6 below runs the same check once, at introduction time.

## Checkout layout (required)

`scripts/sync_agent_engine_ids.sh` reads the agents repo across the repo
boundary, so clone both as siblings:

```
dev/
  ssg-prj-agents/        # agent code
  ssg-prj-agents-infra/  # this repo
```

Override with `AGENTS_REPO_ROOT=/path/to/ssg-prj-agents` if your layout
differs. The script fails loudly with remediation if it cannot find the agents
repo — it never silently writes an empty allowlist.

## Architecture

```
                   ┌──────────────────────────────┐
                   │   ssg-agent-gateway          │  ONE gateway, AGENT_TO_ANYWHERE
                   │   (europe-west1)             │  default-deny egress proxy
                   └──────────────┬───────────────┘
                                  │ linked to exactly one regional registry
                   ┌──────────────┴───────────────┐
                   │  Agent Registry              │  allowlist = union of all
                   │  (europe-west1)              │  agents' registry services
                   └──────────────┬───────────────┘
        ┌─────────────────────────┼─────────────────────────┐
   agent-a (runtime)         agent-b (runtime)         agent-c (runtime)
   sgb-contract-agent-*      agent-b-*                 agent-c-*
```

**Shared-allowlist caveat:** one gateway means one allowlist — the union of
every agent's hostnames. Agent A can reach Agent B's MCP server. If trust
tiers are ever required, convert `module "gateway"` in `main.tf` to a
`for_each` over a gateway map and add a `gateway` key to each catalog entry.
That is a change to one file, not a redesign.

## Onboarding a new agent

### 1. Scaffold the project

Names must be **≤26 chars, lowercase letters/numbers/hyphens**. Do NOT
`mkdir` first — the CLI creates the directory.

```bash
cd /path/to/ssg-prj-agents/agents
agents-cli scaffold create <agent-name> \
  --agent adk \
  --deployment-target agent_runtime \
  --region europe-west1 \
  --agent-guidance-filename AGENTS.md
```

Agent Runtime manages sessions itself — if the generated code sets
`session_type`, remove it.

### 2. Build and evaluate the agent

```bash
cd /path/to/ssg-prj-agents/agents/<agent-name>
agents-cli run "a representative prompt"
```

Do not write pytest assertions against LLM response text — use
`agents-cli eval generate` / `agents-cli eval grade` for that.

### 3. Deploy it (creates the reasoning engine)

Deploy requires explicit human approval — ask first.

```bash
cd /path/to/ssg-prj-agents/agents/<agent-name>
export CLOUDSDK_CONFIG=/path/to/ssg-prj-agents/agents/sgb_contract_agent/.gcloud_config
agents-cli deploy --project ssg-prj-agents-dev --region europe-west1 --no-confirm-project
```

Takes 5–10 minutes. If it times out the deploy continues server-side — poll
with `agents-cli deploy --status`.

### 4. Add the agent to the factory catalog

Edit `infra/terraform/platform/agent-gateway/agents.tf` in THIS repo and add
ONE entry to `local.agents`. Do not add a gateway.

```hcl
    <agent_dir_name> = {
      display_name    = "<agent-name>"
      service_account = "sa-<agent-name>@ssg-prj-agents-dev.iam.gserviceaccount.com"
      extra_egress_hostnames = [
        "<its-mcp-server>.a.run.app",
      ]
    }
```

Only list hosts **beyond** the shared baseline (Vertex AI, logging, trace,
monitoring, storage, IAM credentials, OAuth/STS) — those are already in
`local.baseline_egress_hostnames`.

If this agent needs a GCP API beyond `agent_baseline_apis` (rare — most
agents only need what's already in the baseline), add it to the
appropriate list in `apis.tf` in the SAME apply as the catalog entry
above, not as a follow-up. See [Project APIs](#project-apis).

### 5. Sync engine IDs and apply

```bash
cd /path/to/ssg-prj-agents-infra
scripts/sync_agent_engine_ids.sh
cd infra/terraform/platform/agent-gateway
terraform plan    # expect ADDs only, no destroys
terraform apply
```

### 6. Attach the gateway

Attach the central Agent Gateway to the reasoning engine:

```bash
cd /path/to/ssg-prj-agents-infra
GATEWAY=$(cd infra/terraform/platform/agent-gateway && terraform output -raw gateway_resource_name)
ENGINE=$(python3 -c "import json;print(json.load(open('../ssg-prj-agents/agents/<agent-name>/deployment_metadata.json'))['remote_agent_runtime_id'])")
scripts/attach_gateway.sh "$ENGINE" "$GATEWAY"
```

Wait 60–90 seconds for Secure Web Proxy route compilation, then smoke-test:
```bash
cd /path/to/ssg-prj-agents/agents/<agent-name>
agents-cli run "Test prompt verifying model and MCP egress"
```

If model calls fail, check the gateway logs for missing FQDN hostnames:
```bash
gcloud logging read \
  'resource.type="networkservices.googleapis.com/Gateway" AND jsonPayload.enforcedGatewaySecurityPolicy.matchedRules.action="DENIED"' \
  --project=ssg-prj-agents-dev --limit=10 --freshness=15m
```

### 7. Publish to Gemini Enterprise

```bash
cd /path/to/ssg-prj-agents/agents/<agent-name>
agents-cli publish gemini-enterprise \
  --agent-runtime-id "$(python3 -c "import json;print(json.load(open('deployment_metadata.json'))['remote_agent_runtime_id'])")" \
  --registration-type adk \
  --app-id "projects/111908506219/locations/eu/collections/default_collection/engines/gemini-enterprise-app-dev_1789459096736"
```

### 8. Update the inventory

Add a row to `agents/README.md` in the agents repo (and `mcp/README.md` if the
agent ships an MCP server).

## Operational rules

- **Re-attach after every allowlist change.** The secure web gateway does not
  watch Agent Registry live. After `terraform apply` changes egress hosts,
  re-run `scripts/attach_gateway.sh` for every affected engine, or the new
  destinations stay blocked.
- **Diagnose denials from the gateway log, not the chat transcript.** This
  project has repeatedly seen the model invent plausible "permission" or
  "storage" errors for what were really transport failures:
  ```bash
  gcloud logging read \
    'resource.type="networkservices.googleapis.com/Gateway" AND resource.labels.gateway_name="ssg-agent-gateway"' \
    --project=ssg-prj-agents-dev --limit=30 --freshness=10m \
    --format='value(timestamp, jsonPayload.enforcedGatewaySecurityPolicy.hostname)'
  ```
- **Attachment schema.** The gateway reference goes under
  `agentGatewayConfig.agentToAnywhereConfig.agentGateway`, NOT flat on
  `agentGatewayConfig`. A flat body silently no-ops. `attach_gateway.sh`
  verifies by reading the engine back.
- **Model/region pairing** (verified live 2026-09-21 via
  `GET /v1/publishers/google/models/<id>`): `gemini-3.8-flash` exists only in
  the `eu` multi-region and `global`; `gemini-3.5-flash` adds
  `europe-west2/3/4`; `gemini-2.5-flash` is absent from `eu`. Set
  `GOOGLE_CLOUD_LOCATION` and the model together. The EU multi-region is
  served by `aiplatform.eu.rep.googleapis.com`, not
  `eu-aiplatform.googleapis.com` — probing the latter 404s misleadingly.
- **`.env` overrides deployment env vars.** The agent Dockerfile bakes the
  agent package (including `.env`) into the image and ADK loads it with
  `override=True`. Materialize the right `.env` before each deploy.
- **Production agents are not gateway-governed.** `agent_engine`-target
  deployments are filtered out by `sync_agent_engine_ids.sh` by design, so a
  gateway fault can never take production down.
