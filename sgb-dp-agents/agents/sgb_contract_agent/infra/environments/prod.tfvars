project_id    = "ssg-prj-agents-prod"
region        = "europe-west1"
environment   = "prod"
agent_name    = "sgb_contract_agent"
cost_center   = "sgb-agent-engineering"
output_bucket = "agents-legal_agent-output-prod"

project_number      = "630363036273"
host_project_number = "111908506219"
organization_id     = "800773337081"
mcp_service_name    = "sgb-docx-templater-mcp"

mcp_service_fqdns = {
  "sgb-docx-templater-mcp" = "sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app"
}

agent_services = [
  {
    agent_name   = "sgb_contract_agent"
    service_name = "catalog-sgb-contract-agent-sgb-docx-templater-mcp"
    protocol     = "JSONRPC"
    fqdn         = "sgb-docx-templater-mcp-osjohcnuxq-ew.a.run.app"
    env_var      = "DOCX_MCP_URL"
  }
]

egress_hostnames = [
  "aiplatform.mtls.googleapis.com",
  "europe-west1-aiplatform.mtls.googleapis.com",
  "aiplatform.googleapis.com",
  "europe-west1-aiplatform.googleapis.com",
  "aiplatform.eu.rep.mtls.googleapis.com",
  "aiplatform.eu.rep.googleapis.com",
  "eu-aiplatform.googleapis.com",
  "eu-aiplatform.mtls.googleapis.com",
  "cloudresourcemanager.googleapis.com",
  "cloudresourcemanager.mtls.googleapis.com",
  "cloudtrace.mtls.googleapis.com",
  "logging.googleapis.com",
  "logging.mtls.googleapis.com",
  "telemetry.googleapis.com",
  "telemetry.mtls.googleapis.com",
  "monitoring.googleapis.com",
  "storage.googleapis.com",
  "iamcredentials.googleapis.com",
  "iamcredentials.mtls.googleapis.com",
  "oauth2.googleapis.com",
  "sts.googleapis.com",
  "sts.mtls.googleapis.com",
  "www.googleapis.com",
]
