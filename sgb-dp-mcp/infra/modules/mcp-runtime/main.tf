# =============================================================================
# SGB MCP Platform - Cloud Run Runtime Module
# Architecture Reference: ADR-010 §5, ADR-011, Design Spec Section 5
# =============================================================================

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 5.0"
    }
  }
}

locals {
  # FinOps mandatory label schema (GCP enforces lowercase values)
  finops_labels = {
    environment = lower(var.environment)
    team        = lower(var.team)
    service     = lower(replace(var.service_name, "_", "-"))
    workstream  = lower(var.workstream)
  }

  # Effective VPC connector resolution (provisioned or pre-existing)
  vpc_connector_id = var.create_vpc_connector ? (
    length(google_vpc_access_connector.connector) > 0 ? google_vpc_access_connector.connector[0].id : null
  ) : var.vpc_connector_name

  # Baseline execution roles permitted for runtime SA (strictly non-data)
  baseline_runtime_roles = [
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/cloudtrace.agent",
  ]
}

# =============================================================================
# 1. Runtime Service Account (Zero Data Roles Invariant - ADR-010 §10)
# =============================================================================

resource "google_service_account" "mcp_runtime" {
  account_id   = substr("sa-mcp-${replace(var.service_name, "_", "-")}", 0, 30)
  display_name = "MCP Runtime SA for ${var.service_name}"
  description  = "Cloud Run runtime service account for ${var.service_name} with zero ambient data access"
  project      = var.project_id
}

# Grant baseline execution telemetry & logging roles (optional if project-level IAM managed centrally)
resource "google_project_iam_member" "runtime_baseline" {
  for_each = var.grant_project_iam_roles ? toset(local.baseline_runtime_roles) : []

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.mcp_runtime.email}"
}

# Grant optional additional execution roles (strictly non-data, validated by check block)
resource "google_project_iam_member" "runtime_additional" {
  for_each = var.grant_project_iam_roles ? toset(var.additional_runtime_roles) : []

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.mcp_runtime.email}"
}

# =============================================================================
# 2. Serverless VPC Access Connector (Private Service Connect / Egress)
# =============================================================================

resource "google_vpc_access_connector" "connector" {
  count = var.create_vpc_connector ? 1 : 0

  name          = var.vpc_connector_name != null ? var.vpc_connector_name : substr("${var.service_name}-vpc", 0, 25)
  region        = var.region
  project       = var.project_id
  ip_cidr_range = var.vpc_connector_cidr
  network       = var.vpc_network
  min_instances = var.vpc_connector_min_instances
  max_instances = var.vpc_connector_max_instances
}

# =============================================================================
# 3. Cloud Run v2 Service (Ingress Internal LB, Non-Root UID 65532, FinOps Labels)
# =============================================================================

resource "google_cloud_run_v2_service" "mcp_service" {
  name     = var.service_name
  location = var.region
  project  = var.project_id

  # Ingress restricted to Internal Load Balancer per ADR-010 and security requirements
  ingress = var.ingress

  labels = local.finops_labels

  template {
    service_account = google_service_account.mcp_runtime.email
    labels          = local.finops_labels

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    dynamic "vpc_access" {
      for_each = local.vpc_connector_id != null && local.vpc_connector_id != "" ? [1] : []
      content {
        connector = local.vpc_connector_id
        egress    = var.vpc_egress
      }
    }

    containers {
      image = var.image_uri

      resources {
        limits = {
          cpu    = var.cpu
          memory = var.memory
        }
      }

      ports {
        container_port = var.container_port
      }

      # Standard environment variables including non-root execution marker (UID 65532)
      env {
        name  = "SGB_ENVIRONMENT"
        value = var.environment
      }

      env {
        name  = "SGB_SERVICE_NAME"
        value = var.service_name
      }

      env {
        name  = "SGB_RUN_AS_UID"
        value = "65532"
      }

      # User-supplied environment variables
      dynamic "env" {
        for_each = var.env_vars
        content {
          name  = env.key
          value = env.value
        }
      }

      startup_probe {
        http_get {
          path = "/healthz"
          port = var.container_port
        }
        initial_delay_seconds = 5
        period_seconds        = 10
        failure_threshold     = 3
        timeout_seconds       = 3
      }

      liveness_probe {
        http_get {
          path = "/healthz"
          port = var.container_port
        }
        period_seconds    = 15
        failure_threshold = 3
        timeout_seconds   = 3
      }
    }
  }

  lifecycle {
    prevent_destroy = false
  }
}

# =============================================================================
# 4. Human Access Governance (Named Users Only - ADR-014)
# =============================================================================
# NOTE ON IAM OWNERSHIP (ADR-010 §5 & Master Plan Phase 7 Task 26):
# This module intentionally does NOT grant `roles/run.invoker`. That binding
# belongs exclusively to the calling agent's Terraform state in `sgb-dp-agents`
# (module.agent_runtime_iam) to prevent two states managing the same policy.
# Only viewer access for named monitoring users is granted here.

resource "google_cloud_run_v2_service_iam_member" "user_viewers" {
  for_each = toset(var.allowed_users)

  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.mcp_service.name
  role     = "roles/run.viewer"
  member   = "user:${each.value}"
}

# =============================================================================
# 5. Continuous Architectural Check Blocks (ADR-010, OKF, Security Invariants)
# =============================================================================

# Invariant 1: Zero Data Roles on Runtime Service Account (ADR-010 §10)
check "zero_data_roles" {
  assert {
    condition = !anytrue([
      for role in concat(local.baseline_runtime_roles, var.additional_runtime_roles) :
      can(regex("^(roles/storage\\.|roles/bigquery\\.)", role))
    ])
    error_message = "CRITICAL SECURITY VIOLATION: Zero data roles invariant violated. Runtime service account must not have storage or bigquery data access roles."
  }
}

# Invariant 2: Human IAM members are named users on the SGB domain (ADR-014); no groups
check "named_users_only_iam" {
  assert {
    condition = alltrue([
      for member in var.allowed_users :
      can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", member))
    ])
    error_message = "Human IAM principals must be named users matching <name>@sgb-smit.group (no groups, ADR-014)."
  }
}

# Invariant 4: Prevent run.invoker ownership collision with sgb-dp-agents (ADR-010 §5)
check "no_invoker_role_granted" {
  assert {
    condition     = !contains(var.additional_runtime_roles, "roles/run.invoker")
    error_message = "CRITICAL IAM OWNERSHIP VIOLATION: roles/run.invoker must NOT be granted by sgb-dp-mcp. Invoker permissions are managed exclusively by caller agents in sgb-dp-agents."
  }
}

# Invariant 5: Mandatory FinOps labels enforcement (environment, team, service, workstream=ws3)
check "finops_labels_present" {
  assert {
    condition = (
      lookup(local.finops_labels, "environment", "") != "" &&
      lookup(local.finops_labels, "team", "") != "" &&
      lookup(local.finops_labels, "service", "") != "" &&
      lookup(local.finops_labels, "workstream", "") == "ws3"
    )
    error_message = "Mandatory FinOps labels missing or invalid: environment, team, service, and workstream=ws3 are required on all Cloud Run services."
  }
}

# Invariant 6: Ingress must be restricted to internal load balancer once PSC network attachments are active.
# Interim exception (AB#54694, AB#54712, AB#55370): INGRESS_TRAFFIC_ALL in dev and prod while Agent Engine
# PSC network attachment and self-hosted VPC runner are pending. Access stays strictly gated by Cloud Run IAM
# (roles/run.invoker) and dual-header user OAuth verification.
check "internal_ingress_enforced" {
  assert {
    condition = (
      google_cloud_run_v2_service.mcp_service.ingress == "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER" ||
      (contains(["dev", "prod"], var.environment) && google_cloud_run_v2_service.mcp_service.ingress == "INGRESS_TRAFFIC_ALL")
    )
    error_message = "Security guardrail violation: Cloud Run ingress must be INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER or INGRESS_TRAFFIC_ALL in dev/prod (AB#54694, AB#55370)."
  }
}
