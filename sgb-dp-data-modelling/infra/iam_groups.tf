# =============================================================================
# Cloud Identity Groups & Role-Based Access Control (RBAC)
# =============================================================================
# Separation of Duties:
#   1. grp-sgb-platform-engineers@sgb-smit.group -> Infrastructure, IAM, APIs, Secrets, Storage
#   2. grp-sgb-data-engineers@sgb-smit.group     -> BigQuery Datasets, Dataform Pipelines, Metadata
# =============================================================================

module "platform_engineers_group" {
  source = "./modules/iam_group"

  project_id    = var.project_id
  customer_id   = local.resolved_customer_id
  create_group  = var.create_cloud_identity_groups
  group_email   = var.platform_engineers_group_email
  display_name  = "SGB Data Platform Engineers"
  description   = "Platform engineers responsible for GCP infrastructure, IAM, Secrets, and CI/CD in ${var.project_id}"
  project_roles = var.platform_engineers_project_roles
  dataset_roles = var.platform_engineers_dataset_roles
  members       = var.platform_engineers_members
  owners        = var.platform_engineers_owners

  depends_on = [
    google_project_service.iam_api,
    google_project_service.cloudidentity_api,
    google_bigquery_dataset.datasets,
  ]
}

module "data_engineers_group" {
  source = "./modules/iam_group"

  project_id    = var.project_id
  customer_id   = local.resolved_customer_id
  create_group  = var.create_cloud_identity_groups
  group_email   = var.data_engineers_group_email
  display_name  = "SGB Data Engineers"
  description   = "Data and analytics engineers responsible for BigQuery data and Dataform pipelines in ${var.project_id}"
  project_roles = var.data_engineers_project_roles
  dataset_roles = var.data_engineers_dataset_roles
  service_account_roles = length(var.data_engineers_dataform_runner_roles) > 0 ? {
    "projects/${var.project_id}/serviceAccounts/${local.dataform_runner_service_account}" = var.data_engineers_dataform_runner_roles
  } : {}
  members = var.data_engineers_members
  owners  = var.data_engineers_owners

  depends_on = [
    google_project_service.iam_api,
    google_project_service.cloudidentity_api,
    google_bigquery_dataset.datasets,
    google_service_account.dataform_runner,
  ]
}
