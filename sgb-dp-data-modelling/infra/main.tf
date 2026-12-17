# =============================================================================
# Dataform & BigQuery Resources
# =============================================================================

data "google_project" "current" {
  project_id = var.project_id
}

locals {
  dataform_service_account        = "service-${data.google_project.current.number}@gcp-sa-dataform.iam.gserviceaccount.com"
  dataform_runner_service_account = "sa-dataform-runner@${var.project_id}.iam.gserviceaccount.com"

  # Standard platform resource labels (repository-driven labeling per ADR-005)
  base_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = "data-platform"
    repository  = "sgb-dp-data-modelling"
  }

  # Declarative dataset configurations driven by .tfvars
  datasets_config = var.datasets

  # Flatten service account IAM members across all declarative datasets,
  # resolving ${project_id} and ${project_number} placeholders in member strings.
  dataset_iam_members = merge([
    for dataset_key, dataset in local.datasets_config : {
      for idx, iam_entry in try(dataset.iam, []) :
      "${dataset_key}.${iam_entry.role}.${iam_entry.member}" => {
        dataset_key = dataset_key
        role        = iam_entry.role
        member = replace(
          replace(iam_entry.member, "$${project_id}", var.project_id),
          "$${project_number}", tostring(data.google_project.current.number)
        )
      }
    }
  ]...)
}

# -----------------------------------------------------------------------------
# Google Cloud APIs
# -----------------------------------------------------------------------------
resource "google_project_service" "iam_api" {
  project            = var.project_id
  service            = "iam.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "cloudidentity_api" {
  project            = var.project_id
  service            = "cloudidentity.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "dataform_api" {
  project            = var.project_id
  service            = "dataform.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "bigquery_api" {
  project            = var.project_id
  service            = "bigquery.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "secretmanager_api" {
  project            = var.project_id
  service            = "secretmanager.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "dataplex_api" {
  project            = var.project_id
  service            = "dataplex.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "datacatalog_api" {
  project            = var.project_id
  service            = "datacatalog.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "datalineage_api" {
  project            = var.project_id
  service            = "datalineage.googleapis.com"
  disable_on_destroy = false
}

# -----------------------------------------------------------------------------
# Dataform Service Identity & Workflow Runner Service Account
# -----------------------------------------------------------------------------
resource "google_project_service_identity" "dataform_sa" {
  provider = google-beta
  project  = var.project_id
  service  = "dataform.googleapis.com"

  depends_on = [google_project_service.dataform_api]
}

resource "google_service_account" "dataform_runner" {
  project                      = var.project_id
  account_id                   = "sa-dataform-runner"
  display_name                 = "Dataform Workflow Runner"
  description                  = "Dedicated service account for Dataform workflow execution under strict act-as mode in ${var.project_id}"
  create_ignore_already_exists = true

  depends_on = [google_project_service.iam_api]
}

resource "google_service_account_iam_member" "dataform_agent_runner_user" {
  service_account_id = google_service_account.dataform_runner.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${local.dataform_service_account}"

  depends_on = [google_project_service_identity.dataform_sa]
}

resource "google_service_account_iam_member" "dataform_agent_runner_token_creator" {
  service_account_id = google_service_account.dataform_runner.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${local.dataform_service_account}"

  depends_on = [google_project_service_identity.dataform_sa]
}

resource "google_project_iam_member" "dataform_runner_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.dataform_runner.email}"
}

resource "google_project_iam_member" "dataform_agent_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${local.dataform_service_account}"

  depends_on = [google_project_service_identity.dataform_sa]
}

# -----------------------------------------------------------------------------
# Secret Manager PAT for Dataform Remote Git Connection
# -----------------------------------------------------------------------------
resource "google_secret_manager_secret" "ado_pat" {
  secret_id = "ado-dataform-pat"
  project   = var.project_id

  replication {
    auto {}
  }

  labels = merge(local.base_labels, {
    service = "secret-manager"
  })

  depends_on = [google_project_service.secretmanager_api]
}

resource "google_secret_manager_secret_version" "ado_pat_version" {
  secret = google_secret_manager_secret.ado_pat.id
  # checkov:skip=CKV_SECRET_6:Not a secret. Literal bootstrap placeholder; the real PAT is set out-of-band and preserved by ignore_changes below.
  secret_data = "placeholder-ado-pat-developer-nithin"

  lifecycle {
    ignore_changes = [
      secret_data
    ]
  }
}

resource "google_secret_manager_secret_iam_member" "dataform_secret_accessor" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.ado_pat.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${local.dataform_service_account}"

  depends_on = [google_project_service_identity.dataform_sa]
}

# -----------------------------------------------------------------------------
# Dataform Repository
# -----------------------------------------------------------------------------
resource "google_dataform_repository" "sgb_data_model" {
  provider        = google-beta
  project         = var.project_id
  region          = var.region
  name            = "sgb-data-model"
  display_name    = "SGB Data Model"
  service_account = local.dataform_runner_service_account

  git_remote_settings {
    url                                 = "https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-data-modelling"
    default_branch                      = "main"
    authentication_token_secret_version = "${google_secret_manager_secret.ado_pat.id}/versions/latest"
  }

  workspace_compilation_overrides {
    default_database = var.project_id
    schema_suffix    = "_scratch"
  }

  labels = merge(local.base_labels, {
    service = "dataform"
  })

  depends_on = [
    google_project_service.dataform_api,
    google_project_service_identity.dataform_sa,
    google_service_account.dataform_runner,
    google_service_account_iam_member.dataform_agent_runner_user,
    google_service_account_iam_member.dataform_agent_runner_token_creator,
    google_secret_manager_secret_iam_member.dataform_secret_accessor,
    google_secret_manager_secret_version.ado_pat_version
  ]
}

# -----------------------------------------------------------------------------
# Declarative BigQuery Datasets & Pipeline Service Account IAM (from .tfvars)
# -----------------------------------------------------------------------------
resource "google_bigquery_dataset" "datasets" {
  # checkov:skip=CKV_GCP_81:CMEK not yet adopted for the data platform. Data is encrypted at rest with Google-managed keys; revisit when a KMS key ring is in place.
  for_each                   = local.datasets_config
  dataset_id                 = each.key
  friendly_name              = each.value.friendly_name
  description                = each.value.description
  location                   = "EU"
  delete_contents_on_destroy = var.environment == "dev"

  labels = merge(local.base_labels, {
    service = "bigquery"
  })

  depends_on = [google_project_service.bigquery_api]
}

resource "google_bigquery_dataset_iam_member" "dataset_members" {
  for_each   = local.dataset_iam_members
  dataset_id = google_bigquery_dataset.datasets[each.value.dataset_key].dataset_id
  role       = each.value.role
  member     = each.value.member

  depends_on = [
    google_project_service_identity.dataform_sa,
    google_service_account.dataform_runner,
  ]
}

# -----------------------------------------------------------------------------
# State Migration Blocks
# -----------------------------------------------------------------------------
moved {
  from = google_bigquery_dataset.landing_sap
  to   = google_bigquery_dataset.datasets["landing_sap"]
}

moved {
  from = google_bigquery_dataset.staging
  to   = google_bigquery_dataset.datasets["staging"]
}

moved {
  from = google_bigquery_dataset.mart
  to   = google_bigquery_dataset.datasets["mart"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataform_landing_viewer
  to   = google_bigquery_dataset_iam_member.dataset_members["landing_sap.roles/bigquery.dataViewer.dataform"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["landing_sap.roles/bigquery.dataViewer.dataform"]
  to   = google_bigquery_dataset_iam_member.dataset_members["landing_sap.roles/bigquery.dataViewer.serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["landing_sap.roles/bigquery.dataViewer.dataform_runner"]
  to   = google_bigquery_dataset_iam_member.dataset_members["landing_sap.roles/bigquery.dataViewer.serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataform_staging_editor
  to   = google_bigquery_dataset_iam_member.dataset_members["staging.roles/bigquery.dataEditor.dataform"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["staging.roles/bigquery.dataEditor.dataform"]
  to   = google_bigquery_dataset_iam_member.dataset_members["staging.roles/bigquery.dataEditor.serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["staging.roles/bigquery.dataEditor.dataform_runner"]
  to   = google_bigquery_dataset_iam_member.dataset_members["staging.roles/bigquery.dataEditor.serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataform_mart_editor
  to   = google_bigquery_dataset_iam_member.dataset_members["mart.roles/bigquery.dataEditor.dataform"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["mart.roles/bigquery.dataEditor.dataform"]
  to   = google_bigquery_dataset_iam_member.dataset_members["mart.roles/bigquery.dataEditor.serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["mart.roles/bigquery.dataEditor.dataform_runner"]
  to   = google_bigquery_dataset_iam_member.dataset_members["mart.roles/bigquery.dataEditor.serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["staging_assertions.roles/bigquery.dataEditor.dataform"]
  to   = google_bigquery_dataset_iam_member.dataset_members["staging_assertions.roles/bigquery.dataEditor.serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"]
}

moved {
  from = google_bigquery_dataset_iam_member.dataset_members["staging_assertions.roles/bigquery.dataEditor.dataform_runner"]
  to   = google_bigquery_dataset_iam_member.dataset_members["staging_assertions.roles/bigquery.dataEditor.serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"]
}
