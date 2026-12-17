# =============================================================================
# Unit Tests: SAP Datasphere Federated BigQuery Connection & Secret Manager
# =============================================================================
# Run with: terraform test
# Uses Terraform 1.7+ mock_provider so tests execute offline without GCP credentials.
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
  target = data.google_secret_manager_secret_version.sap_datasphere_password[0]
  values = {
    version = "1"
    # checkov:skip=CKV_SECRET_6:Not a secret. Offline Terraform unit test mock placeholder.
    secret_data = "PLACEHOLDER_UPDATE_IN_CONSOLE"
  }
}

variables {
  project_id                        = "ssg-prj-data-dev"
  region                            = "europe-west3"
  environment                       = "dev"
  cost_center                       = "sgb-dp"
  gcp_organization_id               = "800773337081"
  cloud_identity_customer_id        = "C01hjkk6r"
  create_cloud_identity_groups      = false
  enable_sap_datasphere_connection  = true
  sap_datasphere_connection_id      = "sap-datasphere"
  sap_datasphere_host_port          = "sap-datasphere.hana.prod-eu10.hanacloud.ondemand.com:443"
  sap_datasphere_username           = "SGB_DATASPHERE_READER"
  sap_datasphere_network_attachment = "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
}

run "sap_datasphere_connection_enabled_in_dev" {
  command = plan

  assert {
    condition     = google_project_service.bigqueryconnection_api.service == "bigqueryconnection.googleapis.com"
    error_message = "bigqueryconnection.googleapis.com API must be enabled."
  }

  assert {
    condition     = google_secret_manager_secret.sap_datasphere_password.secret_id == "sap-datasphere-password"
    error_message = "SAP Datasphere secret ID must be sap-datasphere-password."
  }

  assert {
    condition     = google_secret_manager_secret.sap_datasphere_password.replication[0].user_managed[0].replicas[0].location == "europe-west1"
    error_message = "SAP Datasphere secret must use user-managed replication in europe-west1."
  }

  assert {
    condition = (
      google_secret_manager_secret.sap_datasphere_password.labels["cost_center"] == "sgb-dp" &&
      google_secret_manager_secret.sap_datasphere_password.labels["environment"] == "dev" &&
      google_secret_manager_secret.sap_datasphere_password.labels["managed_by"] == "terraform" &&
      google_secret_manager_secret.sap_datasphere_password.labels["system"] == "dataform-medallion"
    )
    error_message = "SAP Datasphere secret must carry mandatory FinOps labels (cost_center, environment, managed_by, system)."
  }

  assert {
    condition     = length(terraform_data.sap_datasphere_connection) == 1
    error_message = "terraform_data.sap_datasphere_connection must be created when enable_sap_datasphere_connection is true."
  }

  assert {
    condition = (
      terraform_data.sap_datasphere_connection[0].input.project_id == "ssg-prj-data-dev" &&
      terraform_data.sap_datasphere_connection[0].input.location == "EU" &&
      terraform_data.sap_datasphere_connection[0].input.connection_id == "sap-datasphere" &&
      terraform_data.sap_datasphere_connection[0].input.host_port == "sap-datasphere.hana.prod-eu10.hanacloud.ondemand.com:443" &&
      terraform_data.sap_datasphere_connection[0].input.username == "SGB_DATASPHERE_READER" &&
      terraform_data.sap_datasphere_connection[0].input.network_attachment == "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
    )
    error_message = "terraform_data.sap_datasphere_connection input must capture the EU connection metadata and europe-west4 Network Attachment URI."
  }

  assert {
    condition = (
      length(google_bigquery_connection_iam_member.sap_datasphere_connection_users) == 3 &&
      google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_runner"].location == "EU" &&
      google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_runner"].role == "roles/bigquery.connectionUser" &&
      google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_runner"].member == "serviceAccount:sa-dataform-runner@ssg-prj-data-dev.iam.gserviceaccount.com" &&
      google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_service_agent"].member == "serviceAccount:service-123456789012@gcp-sa-dataform.iam.gserviceaccount.com" &&
      google_bigquery_connection_iam_member.sap_datasphere_connection_users["data_engineers_group"].member == "group:grp-sgb-data-engineers@sgb-smit.group"
    )
    error_message = "SAP Datasphere connection IAM must grant roles/bigquery.connectionUser in EU to sa-dataform-runner, Dataform service agent, and grp-sgb-data-engineers@sgb-smit.group."
  }

  assert {
    condition     = output.sap_datasphere_connection_name == "ssg-prj-data-dev.EU.sap-datasphere"
    error_message = "sap_datasphere_connection_name output must equal ssg-prj-data-dev.EU.sap-datasphere when enabled."
  }
}

run "sap_datasphere_connection_disabled_in_prod" {
  command = plan

  variables {
    project_id                       = "ssg-prj-data-prod"
    environment                      = "prod"
    enable_sap_datasphere_connection = false
    sap_datasphere_host_port         = ""
    sap_datasphere_username          = ""
  }

  assert {
    condition     = length(terraform_data.sap_datasphere_connection) == 0
    error_message = "terraform_data.sap_datasphere_connection must not be created when enable_sap_datasphere_connection is false."
  }

  assert {
    condition     = length(google_bigquery_connection_iam_member.sap_datasphere_connection_users) == 0
    error_message = "google_bigquery_connection_iam_member.sap_datasphere_connection_users must not be created when enable_sap_datasphere_connection is false."
  }

  assert {
    condition     = output.sap_datasphere_connection_name == null
    error_message = "sap_datasphere_connection_name output must be null when enable_sap_datasphere_connection is false."
  }
}

run "sap_datasphere_rejects_invalid_host_port" {
  command = plan

  variables {
    sap_datasphere_host_port = "invalid-host-without-port"
  }

  expect_failures = [
    var.sap_datasphere_host_port,
  ]
}

run "sap_datasphere_rejects_non_ew4_network_attachment" {
  command = plan

  variables {
    sap_datasphere_network_attachment = "projects/ssg-prj-networking-hub/regions/europe-west1/networkAttachments/na-hub-sap-ew1"
  }

  expect_failures = [
    var.sap_datasphere_network_attachment,
  ]
}
