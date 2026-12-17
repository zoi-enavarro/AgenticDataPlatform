# =============================================================================
# SGB MCP Platform - Development Environment Configuration (Environments Alias)
# =============================================================================

project_id  = "ssg-prj-agents-dev"
region      = "europe-west1"
environment = "dev"

mcp_services = {
  "sgb-docx-templater-mcp" = {
    service_name         = "sgb-docx-templater-mcp"
    image_uri            = "europe-west1-docker.pkg.dev/ssg-prj-agents-dev/mcp-servers/sgb-docx-templater-mcp:latest"
    region               = "europe-west1"
    cpu                  = "1"
    memory               = "1Gi"
    min_instances        = 0
    max_instances        = 5
    container_port       = 8080
    create_vpc_connector = false
    vpc_connector_name   = null
    env_vars = {
      "SGB_ENVIRONMENT"        = "dev"
      "SGB_MCP_ENABLED"        = "true"
      "SGB_SERVICE_NAME"       = "sgb-docx-templater-mcp"
      "SGB_RUN_AS_UID"         = "65532"
      "GCS_BUCKET"             = "agents-legal_agent-output"
      "USE_AUTHENTICATED_URLS" = "true"
    }
    allowed_users            = []
    additional_runtime_roles = []
    grant_project_iam_roles  = false
    # Dev-only interim: reachable without the Agent Gateway VPC path; IAM-only access (AB#54694).
    ingress = "INGRESS_TRAFFIC_ALL"
  }
}
