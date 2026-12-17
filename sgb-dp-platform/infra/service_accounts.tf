module "shared_services_service_accounts" {
  # checkov:skip=CKV_GCP_49:The platform CI/CD control-plane runner service account (sa-ado-platform-prod) requires roles/iam.serviceAccountAdmin and roles/resourcemanager.projectIamAdmin at the project level to provision and manage pipeline service accounts via Terraform (#54711, #55168).
  for_each = local.shared_services_service_accounts

  source = "./modules/service_accounts"

  project_id                         = var.shared_services_project_id
  account_id                         = each.value.account_id
  display_name                       = each.value.display_name
  workload_identity_pool_name        = google_iam_workload_identity_pool.shared_services_ado_pool.name
  pipeline_names                     = each.value.pipelines
  allow_self_openid_token            = try(each.value.allow_self_openid_token, false)
  project_roles                      = try(each.value.project_roles, [])
  external_project_roles             = try(each.value.external_project_roles, {})
  external_project_conditional_roles = try(each.value.external_project_conditional_roles, {})

  depends_on = [google_project_service.shared_services_apis]
}

module "service_accounts" {
  # checkov:skip=CKV_GCP_49:Legacy host project workload runner service accounts temporarily retain elevated roles during Phase 1 migration until workload pipeline variable groups cut over to ssg-prj-shared-services (#54711). sa-ado-agent-apps-prod is already restricted to least-privilege workload roles (#55168).
  for_each = local.service_accounts

  source = "./modules/service_accounts"

  project_id                         = var.host_project_id
  account_id                         = each.value.account_id
  display_name                       = each.value.display_name
  workload_identity_pool_name        = var.enable_legacy_host_wif_and_sas ? google_iam_workload_identity_pool.ado_pool[0].name : google_iam_workload_identity_pool.shared_services_ado_pool.name
  pipeline_names                     = each.value.pipelines
  allow_self_openid_token            = try(each.value.allow_self_openid_token, false)
  project_roles                      = try(each.value.project_roles, [])
  external_project_roles             = try(each.value.external_project_roles, {})
  external_project_conditional_roles = try(each.value.external_project_conditional_roles, {})

  depends_on = [google_project_service.host_iam_api]
}

# ============================================================================
# Authoritative Secret Manager Accessor Bindings for Agent CI/CD Runners (#55648)
# Using google_secret_manager_secret_iam_binding (authoritative per role) ensures
# relocated shared-services runners (sa-ado-agents-{dev,prod}@ssg-prj-shared-services)
# hold roles/secretmanager.secretAccessor while automatically purging any dangling
# `deleted:` bindings left behind after decommissioning the legacy host SAs (#54711).
# ============================================================================

resource "google_secret_manager_secret_iam_binding" "ge_oauth_client_accessor" {
  project   = var.host_project_id
  secret_id = "ge-oauth-client"
  role      = "roles/secretmanager.secretAccessor"

  members = concat(
    [
      "serviceAccount:${local.shared_services_service_accounts["agents_dev"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
      "serviceAccount:${local.shared_services_service_accounts["agents_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    ],
    var.enable_legacy_host_wif_and_sas ? [
      "serviceAccount:${local.legacy_host_workload_service_accounts["agents_dev"].account_id}@${var.host_project_id}.iam.gserviceaccount.com",
      "serviceAccount:${local.legacy_host_workload_service_accounts["agents_prod"].account_id}@${var.host_project_id}.iam.gserviceaccount.com",
    ] : []
  )

  depends_on = [
    module.shared_services_service_accounts,
    module.service_accounts,
    google_project_service.host_agent_platform_apis,
  ]
}

resource "google_secret_manager_secret_iam_binding" "feedback_salt_dev_accessor" {
  project   = var.agents_dev_project_id
  secret_id = "sgb-agent-feedback-salt"
  role      = "roles/secretmanager.secretAccessor"

  members = concat(
    [
      "serviceAccount:${local.shared_services_service_accounts["agents_dev"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    ],
    var.enable_legacy_host_wif_and_sas ? [
      "serviceAccount:${local.legacy_host_workload_service_accounts["agents_dev"].account_id}@${var.host_project_id}.iam.gserviceaccount.com",
    ] : []
  )

  depends_on = [
    module.shared_services_service_accounts,
    module.service_accounts,
    google_project_service.agents_dev_apis,
  ]
}

resource "google_secret_manager_secret_iam_binding" "feedback_salt_prod_accessor" {
  project   = var.agents_prod_project_id
  secret_id = "sgb-agent-feedback-salt"
  role      = "roles/secretmanager.secretAccessor"

  members = concat(
    [
      "serviceAccount:${local.shared_services_service_accounts["agents_prod"].account_id}@${var.shared_services_project_id}.iam.gserviceaccount.com",
    ],
    var.enable_legacy_host_wif_and_sas ? [
      "serviceAccount:${local.legacy_host_workload_service_accounts["agents_prod"].account_id}@${var.host_project_id}.iam.gserviceaccount.com",
    ] : []
  )

  depends_on = [
    module.shared_services_service_accounts,
    module.service_accounts,
    google_project_service.agents_prod_apis,
  ]
}

