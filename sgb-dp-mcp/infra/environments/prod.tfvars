# =============================================================================
# SGB MCP Platform - Production Environment Configuration
# =============================================================================

project_id  = "ssg-prj-agents-prod"
region      = "europe-west1"
environment = "prod"

mcp_services = {
  "sgb-docx-templater-mcp" = {
    service_name         = "sgb-docx-templater-mcp"
    image_uri            = "europe-west1-docker.pkg.dev/ssg-prj-agents-prod/mcp-servers/sgb-docx-templater-mcp:latest"
    region               = "europe-west1"
    cpu                  = "1"
    memory               = "1Gi"
    min_instances        = 0
    max_instances        = 5
    container_port       = 8080
    create_vpc_connector = false
    vpc_connector_name   = null
    env_vars = {
      "SGB_ENVIRONMENT"        = "prod"
      "SGB_MCP_ENABLED"        = "true"
      "SGB_SERVICE_NAME"       = "sgb-docx-templater-mcp"
      "SGB_RUN_AS_UID"         = "65532"
      "GCS_BUCKET"             = "agents-legal_agent-output-prod"
      "USE_AUTHENTICATED_URLS" = "true"
    }
    allowed_users            = []
    additional_runtime_roles = []
    grant_project_iam_roles  = false
    # Interim until self-hosted VPC runner (AB#54712) and Agent Gateway VPC path are active; gated by Cloud Run IAM + dual-header OAuth (AB#55370).
    ingress = "INGRESS_TRAFFIC_ALL"
  }
}
