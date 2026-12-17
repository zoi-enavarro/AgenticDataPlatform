# sgb-docx-templater-mcp

MCP server (FastMCP, `python-docx`/`docxtpl`) that renders the Word (`.docx`)
reports for the SGB contract review agent (`sgb_contract_agent` in the
`sgb-dp-agents` repo). The tool contracts and the bundled template are
specific to that agent's Stage 1/2/3 report formats.

The agent talks to this server **only over HTTP** (Streamable HTTP at
`<service-url>/mcp`), authenticated with a Google-signed ID token. It does not
import this package.

## Tools

| Tool | Stage | Purpose |
|------|-------|---------|
| `generate_contract_review_reports_json` | 1 | Customer + internal report in one call; returns links, green/red count, approver breakdown, Section B preview. Called by the agent's `generate_contract_review_reports` Python tool. |
| `generate_customer_word_report` / `fill_docx_json` | 1 | Customer report only |
| `generate_internal_legal_report` / `fill_internal_report_json` | 1–2 | Internal report (Section A/B, plus C for negotiation follow-up) |
| `append_internal_report_section_b` / `fill_internal_report_section_b_json` | 1–2 | Append Section B to a draft in batches |
| `fill_internal_report_section_c_json` | 2 | Append Section C to a draft in batches |
| `generate_final_signed_checklist` / `fill_final_checklist_json` | 3 | Final closing checklist |

The `fill_*` names are kept as aliases because the agent's `tool_filter`
(`sgb_contract_agent/mcp_docx.py`) references them.

## Layout

| Path | Purpose |
|------|---------|
| `src/docx_templater_mcp/server.py` | MCP tool definitions |
| `src/docx_templater_mcp/engine.py` | `DocxEngine` — table formatting, labels (`_INTERNAL_LABELS`) |
| `src/docx_templater_mcp/storage.py` | GCS upload + V4 signed URLs (`GCS_BUCKET`) |
| `src/docx_templater_mcp/assets/` | Bundled Word template |
| `Dockerfile` | Cloud Run image |
| `Makefile` | `deploy`, `grant-invoker`, `url`, `test` |

## Local run

```bash
uv sync
uv run python src/docx_templater_mcp/server.py dev --port 8080
```

Point the agent at it with `DOCX_MCP_URL=http://localhost:8080/mcp` (no ID
token is sent to `localhost`). Without `GCS_BUCKET`, reports are written next
to the template and the tools return local paths.

## Tests

```bash
uv run pytest -q
```

## Deploy

```bash
make deploy        # build with Cloud Build, deploy Cloud Run service, print MCP_URL
make url           # print the service URL again
make grant-invoker MEMBER=serviceAccount:<caller>
```

Defaults: project `ssg-prj-agents-dev`, region `europe-west1`, runtime SA
`sa-mcp-sgb-docx-templater-mcp@ssg-prj-agents-dev.iam.gserviceaccount.com`,
`GCS_BUCKET=agents-legal_agent-output`, `--no-allow-unauthenticated`. The agent
uses `<MCP_URL>/mcp` as its `DOCX_MCP_URL`.

`make` isn't available on the team's Windows machines; run the `gcloud`
commands from the `Makefile` directly there.

### First deploy of a new service (one-time IAM)

`make deploy` creates the Artifact Registry repo, but not its permissions.
Without the grants below the build succeeds and the **push fails** with
`artifactregistry.repositories.uploadArtifacts denied`:

```bash
for m in serviceAccount:203848094741-compute@developer.gserviceaccount.com \
         serviceAccount:203848094741@cloudbuild.gserviceaccount.com; do
  gcloud artifacts repositories add-iam-policy-binding <service-name> \
    --project=ssg-prj-agents-dev --location=europe-west1 \
    --member="$m" --role=roles/artifactregistry.writer
done
```

Then re-run `make deploy` and grant the callers (next section).

### Who needs what

| Identity | Grant | Why |
|----------|-------|-----|
| `principal://agents.global.org-…/reasoningEngines/<id>` (Agent Engine `AGENT_IDENTITY`) | `roles/run.invoker` on the service | Runtime identity of Agent Runtime engines deployed with `--agent-identity` |
| `sa-ado-agents-{dev,prod}@ssg-prj-agent-apps-prod.iam.gserviceaccount.com` | `roles/run.invoker` on the service | Azure DevOps CI/CD pipeline (`adk eval` gate via WIF OIDC token) |
| Individual developers (e.g. `user:extern.omar.safi@sgb-smit.group`) | `roles/run.invoker` on the service | Local end-to-end tests with `gcloud auth print-identity-token` |
| `sa-mcp-sgb-docx-templater-mcp@…` | `roles/iam.serviceAccountTokenCreator` **on itself** | Signing V4 download URLs with Cloud Run's ambient credentials (see `storage.py`) |
| `grp-sgb-agent-contract-review-users@sgb-smit.group` | `roles/storage.objectCreator` + `roles/storage.objectViewer` on the report bucket (sgb-dp-agents `infra/`) | Reports are uploaded with the caller's token from `X-Delegated-Authorization`; the runtime SA has no storage role (ADR-010 §10). No token → `AUTH_REQUIRED`. |

An engine deployed with `--agent-identity` calls with its own
`principal://agents.global.org-…/reasoningEngines/<id>` identity instead; grant
that principal `run.invoker`.

### Verify

```bash
# anonymous call must be rejected
curl -s -o /dev/null -w "%{http_code}\n" -X POST <MCP_URL>/mcp   # 403
# service config
gcloud run services describe sgb-docx-templater-mcp --project=ssg-prj-agents-dev \
  --region=europe-west1 --format="value(status.url,spec.template.spec.containers[0].env)"
```

A 403 in the agent or chat means either:
1. **Cloud Run IAM 403**: The caller lacks `run.invoker` (or the grant hasn't propagated yet). Check the Cloud Run request log for the service.
2. **Agent Gateway 403 (`default_denied`)**: The destination hostname is missing from the Agent Registry. Check the gateway log (see below).

## Network & Agent Gateway Integration

When callers (such as Reasoning Engine agent runtimes or Gemini Enterprise chat applications) invoke this Cloud Run service, traffic routes through Google Cloud's **Agent Gateway** (`ssg-agent-gateway-dev` / `ssg-agent-gateway-prod` in `europe-west1`) via Private Service Connect (PSC).

### Agent Registry Registration
Google Secure Web Proxy (SWP) inspects outbound traffic steered to PSC endpoint `240.0.0.2:443` and enforces strict exact-string FQDN matching (no wildcards). To allow reasoning engines to call this service:
1. The exact service hostname must be registered in the regional Agent Registry (`europe-west1`):
   ```text
   Hostname: sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app
   Protocol: MCP
   ```
2. In Terraform, ensure the host is declared under the agent's `extra_egress_hostnames` in `infra/terraform/platform/agent-gateway/agents.tf`.
3. Allow 60–90 seconds for SWP route compilation after registry updates.

### Troubleshooting 403 Errors: Cloud Run vs. Agent Gateway
- **Cloud Run IAM 403**: Returned by Cloud Run itself when the caller's identity (e.g. `service-203848094741@gcp-sa-aiplatform-re.iam.gserviceaccount.com` or delegated user token) lacks `roles/run.invoker`. Verify via Cloud Run request logs.
- **Agent Gateway 403 `default_denied`**: Returned by Google Secure Web Proxy when the destination hostname is missing from the Agent Registry. In Cloud Logging, filter for:
  ```text
  resource.type="networkservices.googleapis.com/Gateway"
  jsonPayload.enforcedGatewaySecurityPolicy.matchedRules.action="DENIED"
  ```
  Outer tunnel appears as `CONNECT 240.0.0.2:443`. If seen, register the exact Cloud Run hostname in the Agent Registry.
