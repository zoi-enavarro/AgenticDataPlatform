# =============================================================================
# Shared Cloud Monitoring Notification Channels & EU Webhook Secrets (#56675)
# =============================================================================

locals {
  platform_monitoring_projects = {
    shared_services = {
      project_id  = var.shared_services_project_id
      environment = "prod"
      team        = "data-platform"
    }
    host = {
      project_id  = var.host_project_id
      environment = "prod"
      team        = "data-platform"
    }
    agents_dev = {
      project_id  = var.agents_dev_project_id
      environment = "dev"
      team        = "agent-engineering"
    }
    agents_prod = {
      project_id  = var.agents_prod_project_id
      environment = "prod"
      team        = "agent-engineering"
    }
  }
  data_monitoring_projects = {
    data_dev = {
      project_id  = var.data_dev_project_id
      environment = "dev"
      team        = "data-platform"
    }
    data_prod = {
      project_id  = var.data_prod_project_id
      environment = "prod"
      team        = "data-platform"
    }
  }
  all_monitoring_projects = merge(local.platform_monitoring_projects, local.data_monitoring_projects)
}

# -----------------------------------------------------------------------------
# EU-Resident Secret Manager Secrets for Google Chat Webhooks (europe-west1)
# Actual webhook URLs are injected out-of-band and preserved via ignore_changes.
# -----------------------------------------------------------------------------
resource "google_secret_manager_secret" "platform_alerts_webhook_url" {
  project   = var.shared_services_project_id
  secret_id = "google-chat-platform-alerts-webhook-url"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    environment = "prod"
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = "data-platform"
    service     = "platform-alerts-webhook"
    workstream  = "ws1"
  }

  depends_on = [google_project_service.shared_services_apis]
}

resource "google_secret_manager_secret_version" "platform_alerts_webhook_url_initial" {
  secret = google_secret_manager_secret.platform_alerts_webhook_url.id
  # checkov:skip=CKV_SECRET_6:Not a secret. Literal bootstrap placeholder URL; the real Google Chat webhook URL is set out-of-band in Secret Manager and preserved by ignore_changes below.
  secret_data = "https://chat.googleapis.com/v1/spaces/PLACEHOLDER_UPDATE_IN_CONSOLE/messages"

  lifecycle {
    ignore_changes = [secret_data]
  }
}

resource "google_secret_manager_secret" "pr_reviews_webhook_url" {
  project   = var.shared_services_project_id
  secret_id = "google-chat-pr-reviews-webhook-url"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    environment = "prod"
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = "data-platform"
    service     = "pr-reviews-webhook"
    workstream  = "ws1"
  }

  depends_on = [google_project_service.shared_services_apis]
}

resource "google_secret_manager_secret_version" "pr_reviews_webhook_url_initial" {
  secret = google_secret_manager_secret.pr_reviews_webhook_url.id
  # checkov:skip=CKV_SECRET_6:Not a secret. Literal bootstrap placeholder URL; the real Google Chat webhook URL is set out-of-band in Secret Manager and preserved by ignore_changes below.
  secret_data = "https://chat.googleapis.com/v1/spaces/PLACEHOLDER_UPDATE_IN_CONSOLE/messages"

  lifecycle {
    ignore_changes = [secret_data]
  }
}

resource "google_secret_manager_secret_iam_binding" "platform_alerts_webhook_accessor" {
  project   = var.shared_services_project_id
  secret_id = google_secret_manager_secret.platform_alerts_webhook_url.secret_id
  role      = "roles/secretmanager.secretAccessor"

  members = [
    "serviceAccount:${local.shared_services_service_accounts["agents_dev"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.shared_services_service_accounts["agents_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.shared_services_service_accounts["mcp_dev"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.shared_services_service_accounts["mcp_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.shared_services_service_accounts["data_dev"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.shared_services_service_accounts["data_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
  ]

  depends_on = [module.shared_services_service_accounts]
}

resource "google_secret_manager_secret_iam_binding" "pr_reviews_webhook_accessor" {
  project   = var.shared_services_project_id
  secret_id = google_secret_manager_secret.pr_reviews_webhook_url.secret_id
  role      = "roles/secretmanager.secretAccessor"

  members = [
    "serviceAccount:${local.shared_services_service_accounts["platform_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    "serviceAccount:${local.service_accounts["pr_reviewer"].account_id}@${var.host_project_id}.iam.gserviceaccount.com",
  ]

  depends_on = [
    module.shared_services_service_accounts,
    module.service_accounts,
  ]
}

# -----------------------------------------------------------------------------
# Standardized [DEV] / [PROD] Cloud Monitoring Notification Channels
# -----------------------------------------------------------------------------
resource "google_monitoring_notification_channel" "platform_email" {
  for_each = local.platform_monitoring_projects

  project      = each.value.project_id
  display_name = "[${upper(each.value.environment)}] SGB Platform Engineers (${var.platform_engineers_group_email})"
  type         = "email"

  labels = {
    email_address = var.platform_engineers_group_email
  }

  user_labels = {
    environment = each.value.environment
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = each.value.team
    workstream  = "ws1"
  }

  depends_on = [
    module.shared_services_service_accounts,
    google_project_service.shared_services_apis,
    google_project_service.host_agent_platform_apis,
    google_project_service.agents_dev_apis,
    google_project_service.agents_prod_apis,
  ]
}

resource "google_monitoring_notification_channel" "data_email" {
  for_each = local.data_monitoring_projects

  project      = each.value.project_id
  display_name = "[${upper(each.value.environment)}] SGB Data Engineers (${var.data_engineers_group_email})"
  type         = "email"

  labels = {
    email_address = var.data_engineers_group_email
  }

  user_labels = {
    environment = each.value.environment
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = each.value.team
    workstream  = "ws1"
  }

  depends_on = [
    module.shared_services_service_accounts,
    google_project_service.data_monitoring_apis,
  ]
}

resource "google_monitoring_notification_channel" "platform_google_chat_space" {
  for_each = var.platform_alerts_google_chat_space_id != "" ? local.all_monitoring_projects : {}

  project      = each.value.project_id
  display_name = "[${upper(each.value.environment)}] SGB Platform Alerts Google Chat Space"
  type         = "google_chat"

  labels = {
    space = startswith(var.platform_alerts_google_chat_space_id, "spaces/") ? var.platform_alerts_google_chat_space_id : "spaces/${var.platform_alerts_google_chat_space_id}"
  }

  user_labels = {
    environment = each.value.environment
    managed_by  = "terraform"
    cost_center = "sgb-dp"
    team        = each.value.team
    workstream  = "ws1"
  }

  depends_on = [
    module.shared_services_service_accounts,
    google_project_service.shared_services_apis,
    google_project_service.host_agent_platform_apis,
    google_project_service.agents_dev_apis,
    google_project_service.agents_prod_apis,
    google_project_service.data_monitoring_apis,
  ]
}
