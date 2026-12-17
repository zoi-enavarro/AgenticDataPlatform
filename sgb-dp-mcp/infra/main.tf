# =============================================================================
# SGB MCP Platform - Root Terraform Infrastructure
# Architecture Reference: ADR-010 §5, Design Spec Section 5
# =============================================================================

# =============================================================================
# Validation Test Resource (Costless Bucket)
# =============================================================================
resource "google_storage_bucket" "empty" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  name                        = "${var.project_id}-mcp-test-bucket"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }
}

# =============================================================================
# MCP Server Container Registry (Artifact Registry)
# =============================================================================
resource "google_project_service" "artifactregistry" {
  project            = var.project_id
  service            = "artifactregistry.googleapis.com"
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "mcp_servers" {
  # checkov:skip=CKV_GCP_84:Artifact Registry default Google-managed encryption is used.
  project       = var.project_id
  location      = var.region
  repository_id = var.artifact_registry_repo_id
  description   = "Container registry for SGB MCP server images (${var.environment})"
  format        = "DOCKER"

  labels = {
    environment = var.environment
    managed_by  = "terraform"
    team        = "agent-engineering"
    service     = var.artifact_registry_repo_id
    workstream  = "ws3"
  }

  depends_on = [google_project_service.artifactregistry]
}

# =============================================================================
# MCP Server Runtimes (Cloud Run v2 + PSC + Zero-Data-Role SA)
# =============================================================================
module "mcp_service" {
  source   = "./modules/mcp-runtime"
  for_each = var.mcp_services

  project_id   = var.project_id
  region       = coalesce(each.value.region, var.region)
  environment  = var.environment
  service_name = each.value.service_name
  image_uri = (
    try(trimspace(var.image_tag), "") != ""
    ? "${coalesce(each.value.region, var.region)}-docker.pkg.dev/${var.project_id}/${var.artifact_registry_repo_id}/${each.value.service_name}:${var.image_tag}"
    : each.value.image_uri
  )
  cpu                      = each.value.cpu
  memory                   = each.value.memory
  min_instances            = each.value.min_instances
  max_instances            = each.value.max_instances
  container_port           = each.value.container_port
  env_vars                 = each.value.env_vars
  create_vpc_connector     = each.value.create_vpc_connector
  vpc_connector_name       = each.value.vpc_connector_name
  allowed_users            = each.value.allowed_users
  additional_runtime_roles = each.value.additional_runtime_roles
  grant_project_iam_roles  = each.value.grant_project_iam_roles
  ingress                  = each.value.ingress
}

# =============================================================================
# Fleet Agent Gateway (Optional Singleton Module)
# =============================================================================
module "agent_gateway" {
  count  = var.enable_agent_gateway ? 1 : 0
  source = "./modules/agent-gateway"

  project_id   = var.project_id
  region       = var.region
  gateway_name = var.agent_gateway_name
  registry_ids = var.agent_registry_ids
}
