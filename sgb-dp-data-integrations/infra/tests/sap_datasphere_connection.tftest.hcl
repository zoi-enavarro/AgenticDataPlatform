# =============================================================================
# Terraform Unit Tests: SAP Datasphere Federated BigQuery Connection (ADR-019)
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
  team                              = "data-platform"
  data_engineers_group_email        = "grp-sgb-data-engineers@sgb-smit.group"
  enable_sap_datasphere_connection  = true
  sap_datasphere_connection_id      = "sap-datasphere"
  sap_datasphere_host_port          = "sap-datasphere.hana.prod-eu10.hanacloud.ondemand.com:443"
  sap_datasphere_username           = "LPT_DM#GCP_AI_READ"
  sap_datasphere_network_attachment = "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
}

run "sap_datasphere_connection_enabled_in_dev" {
  command = plan

  assert {
    condition     = google_project_service.bigqueryconnection_api.service == "bigqueryconnection.googleapis.com"
    error_message = "bigqueryconnection.googleapis.com must be enabled."
  }

  assert {
    condition     = google_secret_manager_secret.sap_datasphere_password.secret_id == "sap-datasphere-password"
    error_message = "Secret Manager secret_id must be sap-datasphere-password."
  }

  assert {
    condition     = google_secret_manager_secret.sap_datasphere_password.replication[0].user_managed[0].replicas[0].location == "europe-west1"
    error_message = "sap-datasphere-password secret must be replicated in europe-west1."
  }

  assert {
    condition     = google_secret_manager_secret.sap_datasphere_password.labels["cost_center"] == "sgb-dp" && google_secret_manager_secret.sap_datasphere_password.labels["managed_by"] == "terraform" && google_secret_manager_secret.sap_datasphere_password.labels["environment"] == "dev" && google_secret_manager_secret.sap_datasphere_password.labels["team"] == "data-platform" && google_secret_manager_secret.sap_datasphere_password.labels["repository"] == "sgb-dp-data-integrations"
    error_message = "sap-datasphere-password secret must carry mandatory FinOps labels."
  }

  assert {
    condition     = length(terraform_data.sap_datasphere_connection) == 1
    error_message = "terraform_data.sap_datasphere_connection must be created when enable_sap_datasphere_connection = true."
  }

  assert {
    condition     = terraform_data.sap_datasphere_connection[0].input.location == "EU" && terraform_data.sap_datasphere_connection[0].input.connection_id == "sap-datasphere" && terraform_data.sap_datasphere_connection[0].input.direct_connection_id == "sgb-datasphere-bq-conn" && terraform_data.sap_datasphere_connection[0].input.username == "LPT_DM#GCP_AI_READ" && terraform_data.sap_datasphere_connection[0].input.network_attachment == "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
    error_message = "sap_datasphere_connection must target location EU, bind sap-datasphere to na-hub-sap-ew4 in europe-west4, configure username LPT_DM#GCP_AI_READ, and track sgb-datasphere-bq-conn as the direct connection."
  }

  assert {
    condition     = length(google_bigquery_connection_iam_member.sap_datasphere_connection_users) == 4 && length(google_bigquery_connection_iam_member.sap_datasphere_direct_connection_users) == 4
    error_message = "Four roles/bigquery.connectionUser bindings (sa-dataform-runner, Dataform service agent, sa-sap-datasphere-dlt, grp-sgb-data-engineers) must be created on both connections when enabled."
  }

  assert {
    condition     = google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_runner"].location == "EU" && google_bigquery_connection_iam_member.sap_datasphere_connection_users["dataform_runner"].role == "roles/bigquery.connectionUser" && google_bigquery_connection_iam_member.sap_datasphere_direct_connection_users["dataform_runner"].connection_id == "sgb-datasphere-bq-conn"
    error_message = "Connection IAM bindings must grant roles/bigquery.connectionUser in location EU on both sap-datasphere and sgb-datasphere-bq-conn."
  }

  assert {
    condition     = output.sap_datasphere_connection_name == "ssg-prj-data-dev.EU.sap-datasphere" && output.sap_datasphere_direct_connection_name == "ssg-prj-data-dev.EU.sgb-datasphere-bq-conn"
    error_message = "Outputs must expose both ssg-prj-data-dev.EU.sap-datasphere (NAT) and ssg-prj-data-dev.EU.sgb-datasphere-bq-conn (direct) when enabled."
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
    error_message = "terraform_data.sap_datasphere_connection must not be created when enable_sap_datasphere_connection = false."
  }

  assert {
    condition     = length(google_bigquery_connection_iam_member.sap_datasphere_connection_users) == 0
    error_message = "No connectionUser IAM bindings should be created when enable_sap_datasphere_connection = false."
  }

  assert {
    condition     = output.sap_datasphere_connection_name == null
    error_message = "output.sap_datasphere_connection_name must be null when disabled."
  }
}

run "reject_invalid_host_port" {
  command = plan

  variables {
    sap_datasphere_host_port = "invalid-host-without-port"
  }

  expect_failures = [
    var.sap_datasphere_host_port,
  ]
}

run "reject_non_ew4_network_attachment" {
  command = plan

  variables {
    sap_datasphere_network_attachment = "projects/ssg-prj-networking-hub/regions/europe-west1/networkAttachments/na-hub-sap-ew1"
  }

  expect_failures = [
    var.sap_datasphere_network_attachment,
  ]
}
