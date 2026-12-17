# =============================================================================
# Dataform Release & Workflow Configurations
# =============================================================================

# -----------------------------------------------------------------------------
# Dataform Release Configuration (Compilation from Git)
# -----------------------------------------------------------------------------
resource "google_dataform_repository_release_config" "release_config" {
  provider      = google-beta
  project       = var.project_id
  region        = var.region
  repository    = google_dataform_repository.sgb_data_model.name
  name          = "${var.environment}-release"
  git_commitish = "main"

  code_compilation_config {
    default_database = var.project_id
  }

  depends_on = [
    google_dataform_repository.sgb_data_model
  ]
}

# -----------------------------------------------------------------------------
# Dataform Workflow Configuration (Manual Execution in Dev)
# -----------------------------------------------------------------------------
resource "google_dataform_repository_workflow_config" "workflow_config" {
  provider       = google-beta
  project        = var.project_id
  region         = var.region
  repository     = google_dataform_repository.sgb_data_model.name
  name           = "${var.environment}-manual-run"
  release_config = google_dataform_repository_release_config.release_config.id

  invocation_config {
    service_account                          = local.dataform_runner_service_account
    transitive_dependencies_included         = true
    transitive_dependents_included           = false
    fully_refresh_incremental_tables_enabled = false
  }

  depends_on = [
    google_dataform_repository_release_config.release_config
  ]
}
