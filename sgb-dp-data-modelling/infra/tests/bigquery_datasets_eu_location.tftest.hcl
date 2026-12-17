# =============================================================================
# Terraform Unit Tests: Medallion BigQuery Datasets EU Multi-Region Alignment
# =============================================================================

mock_provider "google" {}
mock_provider "google-beta" {}

override_data {
  target = data.google_project.current
  values = {
    number = "123456789012"
  }
}

override_data {
  target = data.google_organization.org[0]
  values = {
    directory_customer_id = "C01hjkk6r"
  }
}

variables {
  project_id                   = "ssg-prj-data-dev"
  region                       = "europe-west3"
  environment                  = "dev"
  cost_center                  = "sgb-dp"
  gcp_organization_id          = "800773337081"
  cloud_identity_customer_id   = "C01hjkk6r"
  create_cloud_identity_groups = false
}

run "bigquery_datasets_pinned_to_eu_multiregion" {
  command = plan

  assert {
    condition     = google_bigquery_dataset.datasets["landing_sap"].location == "EU"
    error_message = "landing_sap BigQuery dataset must be provisioned in the EU multi-region."
  }

  assert {
    condition     = google_bigquery_dataset.datasets["staging"].location == "EU"
    error_message = "staging BigQuery dataset must be provisioned in the EU multi-region."
  }

  assert {
    condition     = google_bigquery_dataset.datasets["mart"].location == "EU"
    error_message = "mart BigQuery dataset must be provisioned in the EU multi-region."
  }

  assert {
    condition     = google_bigquery_dataset.datasets["staging_assertions"].location == "EU"
    error_message = "staging_assertions BigQuery dataset must be provisioned in the EU multi-region."
  }

  assert {
    condition     = google_bigquery_dataset.datasets["landing_sap"].labels["cost_center"] == "sgb-dp" && google_bigquery_dataset.datasets["landing_sap"].labels["managed_by"] == "terraform" && google_bigquery_dataset.datasets["landing_sap"].labels["environment"] == "dev" && google_bigquery_dataset.datasets["landing_sap"].labels["team"] == "data-platform" && google_bigquery_dataset.datasets["landing_sap"].labels["repository"] == "sgb-dp-data-modelling"
    error_message = "BigQuery datasets must carry mandatory FinOps labels."
  }

  assert {
    condition     = google_bigquery_dataset.datasets["staging"].delete_contents_on_destroy == true && google_bigquery_dataset.datasets["mart"].delete_contents_on_destroy == true && google_bigquery_dataset.datasets["staging_assertions"].delete_contents_on_destroy == true
    error_message = "BigQuery datasets in dev must allow delete_contents_on_destroy = true for dataset location migrations."
  }
}

run "bigquery_datasets_protect_contents_in_prod" {
  command = plan

  variables {
    project_id  = "ssg-prj-data-prod"
    environment = "prod"
  }

  assert {
    condition     = google_bigquery_dataset.datasets["staging"].delete_contents_on_destroy == false && google_bigquery_dataset.datasets["mart"].delete_contents_on_destroy == false && google_bigquery_dataset.datasets["staging_assertions"].delete_contents_on_destroy == false
    error_message = "BigQuery datasets in prod must enforce delete_contents_on_destroy = false."
  }
}
