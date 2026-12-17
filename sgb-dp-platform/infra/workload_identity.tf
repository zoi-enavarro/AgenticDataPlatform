# ============================================================================
# Central Workload Identity Federation in ssg-prj-shared-services (#54711)
# ============================================================================

resource "google_iam_workload_identity_pool" "shared_services_ado_pool" {
  project                   = var.shared_services_project_id
  workload_identity_pool_id = "ado-pool"
  display_name              = "ADO WIF Pool"
  description               = "Central OIDC trust pool for Azure DevOps pipelines in ssg-prj-shared-services"

  depends_on = [google_project_service.shared_services_apis]
}

resource "google_iam_workload_identity_pool_provider" "shared_services_azure_devops" {
  project                            = var.shared_services_project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.shared_services_ado_pool.workload_identity_pool_id
  workload_identity_pool_provider_id = "azure-devops"
  display_name                       = "Azure DevOps OIDC Provider"

  # Azure DevOps issues pipeline tokens whose subject is
  # p://<org>/<project>/<pipeline>. It has no "repository" claim, so the
  # pipeline segment of the subject is the only available workload
  # discriminator.
  attribute_mapping = {
    "google.subject"         = "assertion.sub"
    "attribute.ado_org"      = "assertion.sub.split('/')[2]"
    "attribute.ado_project"  = "assertion.sub.split('/')[3]"
    "attribute.ado_pipeline" = "assertion.sub.split('/')[4]"
  }

  attribute_condition = "assertion.sub.startsWith('p://${var.ado_org_short_name}/')"

  oidc {
    issuer_uri        = "https://vstoken.dev.azure.com/${var.ado_org_name}"
    allowed_audiences = ["api://AzureADTokenExchange"]
  }
}

# ============================================================================
# Legacy Workload Identity Federation in ssg-prj-agent-apps-prod
# Retained during Phase 1 (var.enable_legacy_host_wif_and_sas = true) for
# zero-downtime migration; decommissioned in Phase 2 once ADO Variable Groups
# cut over to ssg-prj-shared-services.
# ============================================================================

moved {
  from = google_iam_workload_identity_pool.ado_pool
  to   = google_iam_workload_identity_pool.ado_pool[0]
}

moved {
  from = google_iam_workload_identity_pool_provider.azure_devops
  to   = google_iam_workload_identity_pool_provider.azure_devops[0]
}

resource "google_iam_workload_identity_pool" "ado_pool" {
  count = var.enable_legacy_host_wif_and_sas ? 1 : 0

  project                   = var.host_project_id
  workload_identity_pool_id = "ado-pool"
  display_name              = "ADO WIF Pool"
  description               = "Central OIDC trust pool for Azure DevOps pipelines"

  depends_on = [google_project_service.host_iam_api]
}

resource "google_iam_workload_identity_pool_provider" "azure_devops" {
  count = var.enable_legacy_host_wif_and_sas ? 1 : 0

  project                            = var.host_project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.ado_pool[0].workload_identity_pool_id
  workload_identity_pool_provider_id = "azure-devops"
  display_name                       = "Azure DevOps OIDC Provider"

  # Azure DevOps issues pipeline tokens whose subject is
  # p://<org>/<project>/<pipeline>. It has no "repository" claim, so the
  # pipeline segment of the subject is the only available workload
  # discriminator.
  attribute_mapping = {
    "google.subject"         = "assertion.sub"
    "attribute.ado_org"      = "assertion.sub.split('/')[2]"
    "attribute.ado_project"  = "assertion.sub.split('/')[3]"
    "attribute.ado_pipeline" = "assertion.sub.split('/')[4]"
  }

  attribute_condition = "assertion.sub.startsWith('p://${var.ado_org_short_name}/')"

  oidc {
    issuer_uri        = "https://vstoken.dev.azure.com/${var.ado_org_name}"
    allowed_audiences = ["api://AzureADTokenExchange"]
  }
}
