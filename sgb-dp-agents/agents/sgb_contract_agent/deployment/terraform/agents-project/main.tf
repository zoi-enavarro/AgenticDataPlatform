# WARNING (legal-agent-external-mcp branch): this state manages the legal-agent
# branch's gateway engine (9007894146089746432) and MCP host. Do not apply it
# from this branch.
provider "google" {
  project = "ssg-prj-agents-dev"
  region  = "europe-west1"
}

provider "google-beta" {
  project = "ssg-prj-agents-dev"
  region  = "europe-west1"
}

module "sgb_contract_agent_gateway" {
  source = "../../../../../infra/terraform/modules/agent-gateway-egress"

  project_id         = "ssg-prj-agents-dev"
  region             = "europe-west1"
  agent_display_name = "sgb-contract-agent"

  egress_hostnames = [
    "aiplatform.mtls.googleapis.com",
    "europe-west1-aiplatform.mtls.googleapis.com",
    "europe-west2-aiplatform.mtls.googleapis.com",
    "europe-west2-aiplatform.googleapis.com",
    "240.0.0.2",
    "aiplatform.eu.rep.mtls.googleapis.com",
    "aiplatform.googleapis.com",
    "europe-west1-aiplatform.googleapis.com",
    "aiplatform.eu.rep.googleapis.com",
    "cloudtrace.mtls.googleapis.com",
    "logging.googleapis.com",
    "telemetry.googleapis.com",
    "monitoring.googleapis.com",
    "storage.googleapis.com",
    "iamcredentials.googleapis.com",
    "oauth2.googleapis.com",
    "sts.googleapis.com",
    "www.googleapis.com",
    "legal-agent-docx-templater-mcp-wwivbulcca-ew.a.run.app",
  ]

  iap_egressor_members = [
    "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432",
  ]
}

