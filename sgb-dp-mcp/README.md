# sgb-dp-mcp

Model Context Protocol (MCP) servers and supporting cloud infrastructure for the SGB Agentic Data and AI Platform.

## Overview

This repository manages:
1. **MCP Servers (`mcp/`)**: Modular FastMCP / Streamable HTTP server implementations called by AI agents running in the `sgb-dp-agents` ecosystem and Gemini Enterprise citizen users.
2. **Shared Platform Library (`libs/sgb_mcp_core/`)**: Common authorization, token-hopping validation, rate-limiting, and ADR-011 telemetry emitter components.
3. **MCP Infrastructure (`infra/`)**: Standardized Terraform definitions for deploying and configuring cloud services (Cloud Run v2, Serverless VPC Access for Private Service Connect, IAM bindings, GCS buckets, Secret Manager secrets) across development and production environments.
4. **CI/CD Automation (`.azuredevops/` & `pipelines/`)**: Standardized pipelines extending central platform templates from `sgb-dp-pipeline-templates`.
5. **Developer & CI CLI (`tasks.py`)**: Zero-dependency Python 3.12 harness governing validation, testing, AST linting, and Agent Registry synchronization.

## Repository Structure

```text
sgb-dp-mcp/
├── AGENTS.md                  # Boundaries & instructions for AI coding assistants
├── CLAUDE.md, GEMINI.md       # Multi-tool agent pointer files (@AGENTS.md)
├── README.md                  # Repository documentation
├── tasks.py                   # Zero-dependency Python CLI harness
├── .azuredevops/              # Azure DevOps pipeline definitions
│   └── azure-pipelines.yml    # Central template entry point
├── templates/
│   └── mcp/                   # Canonical template for new MCP services
│       ├── mcp.yaml           # Service manifest (schema v1)
│       ├── Dockerfile         # Hardened non-root distroless container definition
│       ├── pyproject.toml     # uv packaging
│       ├── src/{{name}}/      # FastMCP implementation, tools, and health probes
│       └── tests/             # Unit, contract, and breaking-change tests
├── libs/
│   └── sgb_mcp_core/          # Shared platform library (auth, rate-limiting, telemetry)
├── mcp/                       # Deployed MCP services
│   └── sgb-docx-templater-mcp/ # Reference service (Cloud Run: legal-agent-docx-templater-mcp)
└── infra/                     # Infrastructure-as-Code root
    ├── environments/          # Environment configuration (dev.tfvars, prod.tfvars)
    ├── main.tf                # Core infrastructure resource definitions
    ├── outputs.tf             # Module output definitions
    ├── terraform.tf           # Terraform provider requirements & GCS backend declaration
    ├── variables.tf           # Variable declarations
    └── modules/
        └── mcp-runtime/       # Reusable Cloud Run v2 + PSC + IAM module
```

## Security Invariants & Governance

1. **Zero Data Roles**: Cloud Run runtime service accounts have **zero** data access roles (`roles/storage.*`, `roles/bigquery.*` are prohibited).
2. **Fail-Closed Delegated Token Hopping**: MCP runtimes validate delegated caller tokens (`X-Delegated-Authorization`). If missing/invalid, execution fails closed with HTTP 401 (`AUTH_REQUIRED`). Ambient ADC fallback is strictly forbidden.
3. **Named Users Only** (ADR-014): Human access is granted to named users (`<name>@sgb-smit.group`) in `allowed_users`; no Google groups.
4. **Domain Boundaries**:
   - **SAP Data**: Governed exclusively via Google Cloud Cortex Framework in `sgb-dp-data-modelling`. MCP servers do not connect directly to SAP.
   - **BigQuery Analytical Queries**: Handled via native Data Agents in `sgb-dp-agents`. MCP servers do not act as general SQL proxies.

## Environments & Target GCP Projects

| Environment | GCP Project ID | ADO Variable Group | ADO Runner Service Account | GCS State Bucket | State Prefix |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Dev** | `ssg-prj-agents-dev` | `vg-gcp-mcp-dev` | `sa-ado-mcp-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com` | `ssg-tf-state-agents-dev` | `sgb-dp-mcp` |
| **Prod** | `ssg-prj-agents-prod` | `vg-gcp-mcp-prod` | `sa-ado-mcp-prod@ssg-prj-agent-apps-prod.iam.gserviceaccount.com` | `ssg-tf-state-agents-prod` | `sgb-dp-mcp` |

### State & Lock Isolation

Remote state is stored in Google Cloud Storage using environment-specific buckets and an isolated prefix:
- Development: `gs://ssg-tf-state-agents-dev/sgb-dp-mcp/default.tfstate`
- Production: `gs://ssg-tf-state-agents-prod/sgb-dp-mcp/default.tfstate`

This prevents collision with other agent services sharing the same project boundaries.

## Developer Workflows (`tasks.py`)

All developer and CI tasks must be run via `tasks.py`:

```bash
# Verify developer environment prerequisites
python tasks.py doctor

# Validate manifest, AST rules, and run tests for a service
python tasks.py check sgb-docx-templater-mcp

# Run all checks across every MCP service (CI Gate)
python tasks.py check --all

# Detect breaking changes in tool input/output JSON schemas
python tasks.py diff-schema sgb-docx-templater-mcp

# Scaffold a new MCP service from templates
python tasks.py new-mcp <name>
```

## Agent Gateway & Network Egress Architecture

Private Cloud Run MCP services and AI agents in the SGB platform communicate securely through Google Cloud's **Agent Gateway** and Private Service Connect (PSC).

### Operational Architecture (Google Support Case #75737669)
Attaching reasoning engines and enterprise applications to an Agent Gateway configured with `AGENT_TO_ANYWHERE` is **fully operational**:
1. **PSC VIP Routing (`240.0.0.2:443`)**: When reasoning engines or Gemini Enterprise apps route through the gateway, tenant VPC Cloud DNS steers outbound egress to Private Service Connect endpoint `240.0.0.2:443`. This endpoint backs Google's managed Secure Web Proxy (SWP). Outer tunnel connections appear in proxy logs as `CONNECT 240.0.0.2:443`.
2. **Strict Exact-String Matching**: SWP unpacks the tunnel and inspects the inner SNI / Host header against the FQDNs registered in the regional Agent Registry. Wildcard patterns (`*.googleapis.com`, `*.run.app`) are **not supported**; every host must be explicitly declared.
3. **Required API & MCP Registrations**: All Google API permutations used by client SDKs (`aiplatform.googleapis.com`, `europe-west1-aiplatform.googleapis.com`, `aiplatform.eu.rep.googleapis.com`, `storage.googleapis.com`, `oauth2.googleapis.com`, `iamcredentials.googleapis.com`, etc.) along with target Cloud Run service hostnames (e.g. `sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app`) must be registered in the Agent Registry.
4. **SWP Route Compilation**: After updating the Agent Registry via Terraform, allow 60–90 seconds for SWP route compilation to propagate before testing egress.

### Dual Agent Gateways for Gemini Enterprise
To cleanly separate staging and production chat workloads, two dedicated regional Agent Gateways are deployed in `europe-west1` in `ssg-prj-agent-apps-prod` to front the Gemini Enterprise applications:
- **Development**: `ssg-agent-gateway-dev` bridges `gemini-enterprise-app-dev_1789459096736` and dev agent engines to development MCP services in `ssg-prj-agents-dev`.
- **Production**: `ssg-agent-gateway-prod` bridges `gemini-enterprise-app-prod` and production agent engines to production MCP services in `ssg-prj-agents-prod`.

## Gemini Enterprise Integration (Custom MCP Connector)

MCP servers in this repository can be integrated directly as **Custom MCP Server Data Stores** in Gemini Enterprise (Discovery Engine / Agent Builder), alongside native connectors like Gmail, Drive, Jira, and SharePoint.

- **Guide**: See [`docs/gemini-enterprise-connector.md`](docs/gemini-enterprise-connector.md) for field-by-field instructions for the Google Cloud Console authentication settings mask (OAuth 2.0 with Microsoft Entra ID or Google Cloud Identity).
- **Network Routing**: Private Cloud Run services route outbound traffic via the respective environment's **Agent Gateway** (`ssg-agent-gateway-dev` / `ssg-agent-gateway-prod`) in `europe-west1` via Private Service Connect (PSC).
- **Transport**: Requires **StreamableHTTP** (`/mcp` endpoint).

## Local Infrastructure Quality Checks

Before committing and pushing infrastructure changes:

```bash
# Check Terraform formatting
terraform fmt -check infra/

# Format Terraform code if needed
terraform fmt infra/

# Run security secret scan
gitleaks detect --source . -v
```

## Branching Strategy & Production Promotion Lifecycle

To ensure isolation and stable releases:
- **`main` Branch**: Contains strictly the releasable, production-ready version of all MCP servers, infrastructure definitions, and the Azure DevOps CI/CD pipeline (`pipelines/mcp.yml`).
- **Feature / MCP Branches** (`mcp/<mcp-name>` or `<mcp-name>`): Developers build and iterate on specific MCP services in dedicated branches.
- **Dual Dev / Prod Pair**:
  - Each MCP service has a **Dev** instance in `ssg-prj-agents-dev` (for testing against development agent engines) and a **Prod** instance in `ssg-prj-agents-prod` (for productive pro-code agents and Gemini Enterprise citizen users).
- **Promotion & Merging**:
  - When an MCP service is ready for production, the CI/CD pipeline (`azure-pipelines.yml`) promotes the container image to the prod Artifact Registry and runs Terraform targeting the prod environment.
  - After successful deployment and verification, the feature branch is merged into `main` via a Pull Request, preserving `main` as the verified production baseline.