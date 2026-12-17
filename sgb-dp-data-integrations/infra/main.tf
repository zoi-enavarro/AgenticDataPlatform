# =============================================================================
# Data Integrations & Source Connectivity Infrastructure (ADR-007, ADR-019, AB#55755)
# =============================================================================

data "google_project" "current" {
  project_id = var.project_id
}

locals {
  dataform_service_account        = "service-${data.google_project.current.number}@gcp-sa-dataform.iam.gserviceaccount.com"
  dataform_runner_service_account = "sa-dataform-runner@${var.project_id}.iam.gserviceaccount.com"

  # Mandatory FinOps resource labels per ADR-005
  base_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = var.team
    repository  = "sgb-dp-data-integrations"
  }

  sap_datasphere_connection_iam_members = var.enable_sap_datasphere_connection ? {
    dataform_runner           = "serviceAccount:${local.dataform_runner_service_account}"
    dataform_service_agent    = "serviceAccount:${local.dataform_service_account}"
    sap_datasphere_dlt_ingest = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
    data_engineers_group      = "group:${var.data_engineers_group_email}"
  } : {}
}

# -----------------------------------------------------------------------------
# Required Google Cloud APIs
# -----------------------------------------------------------------------------
resource "google_project_service" "storage_api" {
  project            = var.project_id
  service            = "storage.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "bigquery_api" {
  project            = var.project_id
  service            = "bigquery.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "bigqueryconnection_api" {
  project            = var.project_id
  service            = "bigqueryconnection.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "secretmanager_api" {
  project            = var.project_id
  service            = "secretmanager.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "run_api" {
  project            = var.project_id
  service            = "run.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "artifactregistry_api" {
  project            = var.project_id
  service            = "artifactregistry.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "dataplex_api" {
  project            = var.project_id
  service            = "dataplex.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "logging_api" {
  project            = var.project_id
  service            = "logging.googleapis.com"
  disable_on_destroy = false
}
# -----------------------------------------------------------------------------
# Validation Test Resource (Costless Bucket Retained for State Continuity)
# -----------------------------------------------------------------------------
resource "google_storage_bucket" "empty" {
  # checkov:skip=CKV_GCP_62:Access logging is not achievable in this organization. GCS usage-log delivery requires granting roles/storage.objectCreator to group:cloud-storage-analytics@google.com, which the org policy constraints/iam.managed.allowedPolicyMembers forbids. Cloud Audit Logs is Google's recommended alternative.
  name                        = "${var.project_id}-integrations-test-bucket"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  labels = merge(local.base_labels, {
    service = "storage"
  })

  depends_on = [google_project_service.storage_api]
}

# -----------------------------------------------------------------------------
# Secret Manager Password for SAP Datasphere Federated Connection (ADR-019)
# -----------------------------------------------------------------------------
resource "google_secret_manager_secret" "sap_datasphere_password" {
  secret_id = "sap-datasphere-password"
  project   = var.project_id

  replication {
    user_managed {
      replicas {
        location = "europe-west1"
      }
    }
  }

  labels = merge(local.base_labels, {
    service = "secret-manager"
    system  = "sap-datasphere"
  })

  depends_on = [google_project_service.secretmanager_api]
}

resource "google_secret_manager_secret_version" "sap_datasphere_password_initial" {
  secret = google_secret_manager_secret.sap_datasphere_password.id
  # checkov:skip=CKV_SECRET_6:Not a secret. Literal bootstrap placeholder; the real SAP Datasphere password is set out-of-band and preserved by ignore_changes below.
  secret_data = "PLACEHOLDER_UPDATE_IN_CONSOLE"

  lifecycle {
    ignore_changes = [
      secret_data
    ]
  }
}

data "google_secret_manager_secret_version" "sap_datasphere_password" {
  count   = var.enable_sap_datasphere_connection ? 1 : 0
  project = var.project_id
  secret  = google_secret_manager_secret.sap_datasphere_password.id

  depends_on = [
    google_secret_manager_secret_version.sap_datasphere_password_initial,
  ]
}

# -----------------------------------------------------------------------------
# Federated BigQuery SAP Datasphere Connections (ADR-019):
# 1. var.sap_datasphere_connection_id ("sap-datasphere"): Connected to Cloud NAT via PSC Network Attachment na-hub-sap-ew4
# 2. var.sap_datasphere_direct_connection_id ("sgb-datasphere-bq-conn"): Direct egress (no PSC Network Attachment)
# -----------------------------------------------------------------------------
resource "terraform_data" "sap_datasphere_connection" {
  count = var.enable_sap_datasphere_connection ? 1 : 0

  input = {
    project_id           = var.project_id
    location             = "EU"
    connection_id        = var.sap_datasphere_connection_id
    direct_connection_id = var.sap_datasphere_direct_connection_id
    host_port            = var.sap_datasphere_host_port
    username             = var.sap_datasphere_username
    network_attachment   = var.sap_datasphere_network_attachment
    secret_version       = data.google_secret_manager_secret_version.sap_datasphere_password[0].version
  }

  triggers_replace = [
    var.project_id,
    "EU",
    var.sap_datasphere_connection_id,
    var.sap_datasphere_direct_connection_id,
    var.sap_datasphere_host_port,
    var.sap_datasphere_username,
    var.sap_datasphere_network_attachment,
    data.google_secret_manager_secret_version.sap_datasphere_password[0].version,
  ]

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    environment = {
      BQ_PROJECT_ID           = var.project_id
      BQ_LOCATION             = "EU"
      BQ_CONNECTION_ID        = var.sap_datasphere_connection_id
      BQ_DIRECT_CONNECTION_ID = var.sap_datasphere_direct_connection_id
      SAP_HOST_PORT           = var.sap_datasphere_host_port
      SAP_USERNAME            = var.sap_datasphere_username
      SAP_NETWORK_ATTACH      = var.sap_datasphere_network_attachment
      SAP_DATASPHERE_PASSWD   = nonsensitive(data.google_secret_manager_secret_version.sap_datasphere_password[0].secret_data)
    }
    command = <<-EOT
      set -euo pipefail
      TOKEN="$(gcloud auth print-access-token)"
      BASE_URL="https://bigqueryconnection.googleapis.com/v1/projects/$${BQ_PROJECT_ID}/locations/$${BQ_LOCATION}/connections"
      RESP_FILE="$(mktemp)"
      DIRECT_RESP_FILE="$(mktemp)"
      trap 'rm -f "$${RESP_FILE}" "$${DIRECT_RESP_FILE}"' EXIT

      # 1. Reconcile NAT-attached connection (sap-datasphere -> na-hub-sap-ew4)
      PAYLOAD="$(jq -n \
        --arg friendlyName "SAP Datasphere Federated Connection (NAT)" \
        --arg description "Federated BigQuery saphana connection to SAP Datasphere via PSC Network Attachment na-hub-sap-ew4" \
        --arg hostPort "$${SAP_HOST_PORT}" \
        --arg networkAttachment "$${SAP_NETWORK_ATTACH}" \
        --arg username "$${SAP_USERNAME}" \
        --arg password "$${SAP_DATASPHERE_PASSWD}" \
        '{
          friendlyName: $friendlyName,
          description: $description,
          configuration: {
            connectorId: "saphana",
            endpoint: {
              hostPort: $hostPort
            },
            network: {
              privateServiceConnect: {
                networkAttachment: $networkAttachment
              }
            },
            authentication: {
              usernamePassword: {
                username: $username,
                password: {
                  plaintext: $password
                }
              }
            }
          }
        }')"
      HTTP_STATUS="$(curl -sS -o /dev/null -w "%%{http_code}" \
        -H "Authorization: Bearer $${TOKEN}" \
        "$${BASE_URL}/$${BQ_CONNECTION_ID}")"
      if [ "$${HTTP_STATUS}" = "200" ]; then
        UPDATE_MASK="friendlyName,description,configuration.connector_id,configuration.endpoint.host_port,configuration.network.private_service_connect.network_attachment,configuration.authentication.username_password.username"
        if [ "$${SAP_DATASPHERE_PASSWD}" != "PLACEHOLDER_UPDATE_IN_CONSOLE" ]; then
          UPDATE_MASK="$${UPDATE_MASK},configuration.authentication.username_password.password.plaintext"
        fi
        WRITE_STATUS="$(curl -sS -o "$${RESP_FILE}" -w "%%{http_code}" -X PATCH \
          -H "Authorization: Bearer $${TOKEN}" \
          -H "Content-Type: application/json" \
          -d "$${PAYLOAD}" \
          "$${BASE_URL}/$${BQ_CONNECTION_ID}?updateMask=$${UPDATE_MASK}")"
      else
        WRITE_STATUS="$(curl -sS -o "$${RESP_FILE}" -w "%%{http_code}" -X POST \
          -H "Authorization: Bearer $${TOKEN}" \
          -H "Content-Type: application/json" \
          -d "$${PAYLOAD}" \
          "$${BASE_URL}?connectionId=$${BQ_CONNECTION_ID}")"
      fi
      if [ "$${WRITE_STATUS}" -lt 200 ] || [ "$${WRITE_STATUS}" -ge 300 ]; then
        echo "BigQuery Connection API failed for $${BQ_CONNECTION_ID} with HTTP $${WRITE_STATUS}:" >&2
        cat "$${RESP_FILE}" >&2
        exit 1
      fi
      echo "Verified NAT-attached BigQuery connection ($${BQ_CONNECTION_ID}):"
      jq '{name, friendlyName, hostPort: .configuration.endpoint.hostPort, username: .configuration.authentication.usernamePassword.username, networkAttachment: .configuration.network.privateServiceConnect.networkAttachment, hasCredential}' "$${RESP_FILE}"

      # 2. Ensure direct connection (sgb-datasphere-bq-conn) has NO network attachment and synced credentials
      if [ -n "$${BQ_DIRECT_CONNECTION_ID}" ] && [ "$${BQ_DIRECT_CONNECTION_ID}" != "$${BQ_CONNECTION_ID}" ]; then
        DIRECT_PAYLOAD="$(jq -n \
          --arg friendlyName "SAP Datasphere Federated Connection (Direct)" \
          --arg description "Federated BigQuery saphana connection to SAP Datasphere without PSC Network Attachment" \
          --arg hostPort "$${SAP_HOST_PORT}" \
          --arg username "$${SAP_USERNAME}" \
          --arg password "$${SAP_DATASPHERE_PASSWD}" \
          '{
            friendlyName: $friendlyName,
            description: $description,
            configuration: {
              connectorId: "saphana",
              endpoint: {
                hostPort: $hostPort
              },
              authentication: {
                usernamePassword: {
                  username: $username,
                  password: {
                    plaintext: $password
                  }
                }
              }
            }
          }')"
        DIRECT_STATUS="$(curl -sS -o "$${DIRECT_RESP_FILE}" -w "%%{http_code}" \
          -H "Authorization: Bearer $${TOKEN}" \
          "$${BASE_URL}/$${BQ_DIRECT_CONNECTION_ID}")"
        if [ "$${DIRECT_STATUS}" = "200" ]; then
          EXISTING_NA="$(jq -r '.configuration.network.privateServiceConnect.networkAttachment // empty' "$${DIRECT_RESP_FILE}")"
          DIRECT_UPDATE_MASK="friendlyName,description,configuration.connector_id,configuration.endpoint.host_port,configuration.authentication.username_password.username"
          if [ "$${SAP_DATASPHERE_PASSWD}" != "PLACEHOLDER_UPDATE_IN_CONSOLE" ]; then
            DIRECT_UPDATE_MASK="$${DIRECT_UPDATE_MASK},configuration.authentication.username_password.password.plaintext"
          fi
          if [ -n "$${EXISTING_NA}" ]; then
            DIRECT_UPDATE_MASK="$${DIRECT_UPDATE_MASK},configuration.network.private_service_connect.network_attachment"
            DIRECT_PAYLOAD="$(echo "$${DIRECT_PAYLOAD}" | jq '.configuration.network.privateServiceConnect.networkAttachment = ""')"
          fi
          DIRECT_WRITE_STATUS="$(curl -sS -o "$${DIRECT_RESP_FILE}" -w "%%{http_code}" -X PATCH \
            -H "Authorization: Bearer $${TOKEN}" \
            -H "Content-Type: application/json" \
            -d "$${DIRECT_PAYLOAD}" \
            "$${BASE_URL}/$${BQ_DIRECT_CONNECTION_ID}?updateMask=$${DIRECT_UPDATE_MASK}")"
          if [ "$${DIRECT_WRITE_STATUS}" -lt 200 ] || [ "$${DIRECT_WRITE_STATUS}" -ge 300 ]; then
            echo "BigQuery Connection API failed updating $${BQ_DIRECT_CONNECTION_ID} with HTTP $${DIRECT_WRITE_STATUS}:" >&2
            cat "$${DIRECT_RESP_FILE}" >&2
            exit 1
          fi
        else
          DIRECT_WRITE_STATUS="$(curl -sS -o "$${DIRECT_RESP_FILE}" -w "%%{http_code}" -X POST \
            -H "Authorization: Bearer $${TOKEN}" \
            -H "Content-Type: application/json" \
            -d "$${DIRECT_PAYLOAD}" \
            "$${BASE_URL}?connectionId=$${BQ_DIRECT_CONNECTION_ID}")"
          if [ "$${DIRECT_WRITE_STATUS}" -lt 200 ] || [ "$${DIRECT_WRITE_STATUS}" -ge 300 ]; then
            echo "BigQuery Connection API failed creating $${BQ_DIRECT_CONNECTION_ID} with HTTP $${DIRECT_WRITE_STATUS}:" >&2
            cat "$${DIRECT_RESP_FILE}" >&2
            exit 1
          fi
        fi
        echo "Verified direct BigQuery connection ($${BQ_DIRECT_CONNECTION_ID}):"
        jq '{name, friendlyName, hostPort: .configuration.endpoint.hostPort, username: .configuration.authentication.usernamePassword.username, networkAttachment: .configuration.network.privateServiceConnect.networkAttachment, hasCredential}' "$${DIRECT_RESP_FILE}"
      fi
    EOT
  }

  depends_on = [
    google_project_service.bigquery_api,
    google_project_service.bigqueryconnection_api,
    google_secret_manager_secret_version.sap_datasphere_password_initial,
  ]
}

resource "google_bigquery_connection_iam_member" "sap_datasphere_connection_users" {
  for_each      = local.sap_datasphere_connection_iam_members
  project       = var.project_id
  location      = "EU"
  connection_id = var.sap_datasphere_connection_id
  role          = "roles/bigquery.connectionUser"
  member        = each.value

  depends_on = [
    terraform_data.sap_datasphere_connection,
  ]
}

resource "google_bigquery_connection_iam_member" "sap_datasphere_direct_connection_users" {
  for_each      = var.sap_datasphere_direct_connection_id != "" && var.sap_datasphere_direct_connection_id != var.sap_datasphere_connection_id ? local.sap_datasphere_connection_iam_members : {}
  project       = var.project_id
  location      = "EU"
  connection_id = var.sap_datasphere_direct_connection_id
  role          = "roles/bigquery.connectionUser"
  member        = each.value

  depends_on = [
    terraform_data.sap_datasphere_connection,
  ]
}

# -----------------------------------------------------------------------------
# Google Knowledge Catalog (Dataplex) EntryGroup & AspectType for SAP Datasphere
# -----------------------------------------------------------------------------
resource "google_dataplex_entry_group" "sap_datasphere_lpt_dm" {
  project        = var.project_id
  location       = "eu"
  entry_group_id = "sap-datasphere-lpt-dm"
  display_name   = "SAP Datasphere (LPT_DM Views)"
  description    = "Raw SAP Datasphere LPT_DM view schemas and DDIC structures registered prior to landing_sap materialization."

  labels = merge(local.base_labels, {
    service = "dataplex"
    system  = "sap-datasphere"
  })

  depends_on = [google_project_service.dataplex_api]
}

resource "google_dataplex_aspect_type" "sap_raw_ingestion_metadata" {
  project        = var.project_id
  location       = "eu"
  aspect_type_id = "sap-raw-ingestion-metadata"
  display_name   = "SAP Raw Landing Ingestion Metadata"
  description    = "Read-only technical ingestion configuration and refresh status pushed from Git-governed dlt SAP Datasphere pipelines."

  metadata_template = jsonencode({
    name  = "SapRawIngestionMetadata"
    type  = "record"
    index = 1
    annotations = {
      displayName = "SAP Raw Ingestion Metadata"
      description = "Git-governed dlt incremental ingestion parameters and latest refresh telemetry"
    }
    recordFields = [
      {
        name  = "source_system"
        type  = "string"
        index = 1
        annotations = {
          displayName = "Source System"
        }
        constraints = {
          required = true
        }
      },
      {
        name  = "source_schema_table"
        type  = "string"
        index = 2
        annotations = {
          displayName = "Source Schema & Table"
        }
        constraints = {
          required = true
        }
      },
      {
        name  = "domain"
        type  = "string"
        index = 3
        annotations = {
          displayName = "Business Domain"
        }
      },
      {
        name  = "sap_module"
        type  = "string"
        index = 4
        annotations = {
          displayName = "SAP Functional Module"
        }
      },
      {
        name  = "load_mode"
        type  = "string"
        index = 5
        annotations = {
          displayName = "Configured Load Mode"
        }
      },
      {
        name  = "write_disposition"
        type  = "string"
        index = 6
        annotations = {
          displayName = "dlt Write Disposition"
        }
      },
      {
        name  = "primary_keys"
        type  = "string"
        index = 7
        annotations = {
          displayName = "Primary Key Columns"
        }
      },
      {
        name  = "cursor_columns"
        type  = "string"
        index = 8
        annotations = {
          displayName = "Incremental Cursor Columns"
        }
      },
      {
        name  = "configured_start_date"
        type  = "string"
        index = 9
        annotations = {
          displayName = "Configured Initial/Backfill Start Date"
        }
      },
      {
        name  = "cortex_v7_compatible"
        type  = "bool"
        index = 10
        annotations = {
          displayName = "Cortex v7 CDC Compatible"
        }
      },
      {
        name  = "last_refresh_status"
        type  = "string"
        index = 11
        annotations = {
          displayName = "Last Refresh Status"
        }
      },
      {
        name  = "current_watermark"
        type  = "string"
        index = 12
        annotations = {
          displayName = "Current High-Watermark"
        }
      },
      {
        name  = "total_rows"
        type  = "int"
        index = 13
        annotations = {
          displayName = "Total Rows in landing_sap"
        }
      },
      {
        name  = "last_rows_extracted"
        type  = "int"
        index = 14
        annotations = {
          displayName = "Last Delta Rows Extracted"
        }
      },
      {
        name  = "last_volume_change_pct"
        type  = "double"
        index = 15
        annotations = {
          displayName = "Last Volume Change (%)"
        }
      }
    ]
  })

  labels = merge(local.base_labels, {
    service = "dataplex"
    system  = "sap-datasphere"
  })

  depends_on = [google_project_service.dataplex_api]
}

# -----------------------------------------------------------------------------
# Artifact Registry & Service Account for SAP Datasphere dlt Cloud Run Job
# -----------------------------------------------------------------------------
resource "google_artifact_registry_repository" "integrations" {
  # checkov:skip=CKV_GCP_84:Artifact Registry uses Google-managed encryption keys (GMEK) per platform standard.
  project       = var.project_id
  location      = var.region
  repository_id = "data-integrations"
  description   = "Container images for SGB Data Platform ingestion jobs"
  format        = "DOCKER"

  labels = merge(local.base_labels, {
    service = "artifact-registry"
  })

  depends_on = [google_project_service.artifactregistry_api]
}

resource "terraform_data" "sap_datasphere_dlt_image" {
  input = {
    project_id = var.project_id
    region     = var.region
    image_uri  = var.sap_datasphere_dlt_image
  }

  triggers_replace = [
    var.project_id,
    var.region,
    var.sap_datasphere_dlt_image,
  ]

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    environment = {
      AR_REGION   = var.region
      IMAGE_URI   = var.sap_datasphere_dlt_image
      CONTEXT_DIR = "${path.module}/../integrations/sap-datasphere"
    }
    command = <<-EOT
      set -euo pipefail
      gcloud auth configure-docker "$${AR_REGION}-docker.pkg.dev" --quiet
      docker build -t "$${IMAGE_URI}" "$${CONTEXT_DIR}"
      docker push "$${IMAGE_URI}"
    EOT
  }

  depends_on = [
    google_artifact_registry_repository.integrations,
  ]
}

resource "google_service_account" "sap_datasphere_dlt_ingest" {
  project      = var.project_id
  account_id   = "sa-sap-datasphere-dlt"
  display_name = "SAP Datasphere to BigQuery landing_sap dlt Ingestion SA"
  description  = "Executes the Cloud Run v2 dlt incremental ingestion job into landing_sap (EU) and registers metadata in Knowledge Catalog"
}

resource "google_bigquery_dataset" "prelanding_sap" {
  # checkov:skip=CKV_GCP_15:Dataset IAM is managed declaratively via google_bigquery_dataset_iam_member resources.
  # checkov:skip=CKV_GCP_81:BigQuery datasets use Google-managed encryption keys (GMEK) per platform standard.
  project       = var.project_id
  dataset_id    = var.sap_prelanding_dataset_id
  friendly_name = "SAP Pre-Landing Operational & Staging Dataset"
  description   = "Dedicated EU dataset for SAP Datasphere dlt ingestion watermarks, operational telemetry (_sap_ingestion_watermarks, _ingestion_runs, _table_refresh_status), and dlt staging tables"
  location      = "EU"

  labels = merge(local.base_labels, {
    service = "bigquery"
    system  = "sap-datasphere"
  })

  depends_on = [google_project_service.bigquery_api]
}

resource "google_bigquery_dataset_iam_member" "sap_datasphere_dlt_landing_editor" {
  project    = var.project_id
  dataset_id = var.sap_landing_dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
}

resource "google_bigquery_dataset_iam_member" "sap_datasphere_dlt_prelanding_editor" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.prelanding_sap.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
}

resource "google_project_iam_member" "sap_datasphere_dlt_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
}

resource "google_project_iam_member" "sap_datasphere_dlt_catalog_editor" {
  project = var.project_id
  role    = "roles/dataplex.catalogEditor"
  member  = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
}

resource "google_project_iam_member" "sap_datasphere_dlt_log_writer" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.sap_datasphere_dlt_ingest.email}"
}

# -----------------------------------------------------------------------------
# Cloud Run v2 Job: SAP Datasphere Incremental dlt Ingestion
# -----------------------------------------------------------------------------
resource "google_cloud_run_v2_job" "sap_datasphere_dlt_ingest" {
  name     = "job-sap-datasphere-dlt-ingest"
  location = var.region
  project  = var.project_id

  labels = merge(local.base_labels, {
    service     = "cloud-run-job"
    integration = "sap-datasphere"
  })

  template {
    labels = merge(local.base_labels, {
      service     = "cloud-run-job"
      integration = "sap-datasphere"
    })

    template {
      service_account = google_service_account.sap_datasphere_dlt_ingest.email
      max_retries     = 1
      timeout         = "3600s"

      containers {
        image = var.sap_datasphere_dlt_image

        resources {
          limits = {
            cpu    = "2"
            memory = "4Gi"
          }
        }

        env {
          name  = "GCP_PROJECT_ID"
          value = var.project_id
        }
        env {
          name  = "SAP_DATASPHERE_CONFIG_PATH"
          value = "/app/config/sap_datasphere_tables.yaml"
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
    ]
  }

  depends_on = [
    google_project_service.run_api,
    google_artifact_registry_repository.integrations,
    terraform_data.sap_datasphere_dlt_image,
    google_bigquery_dataset_iam_member.sap_datasphere_dlt_landing_editor,
    google_bigquery_dataset_iam_member.sap_datasphere_dlt_prelanding_editor,
    google_project_iam_member.sap_datasphere_dlt_bq_job_user,
    google_project_iam_member.sap_datasphere_dlt_catalog_editor,
  ]
}

# -----------------------------------------------------------------------------
# Cloud Monitoring Log-Based Metrics for Observability & Volume Anomaly Alerts
# -----------------------------------------------------------------------------
resource "google_logging_metric" "sap_datasphere_ingest_failures" {
  project     = var.project_id
  name        = "sap_datasphere_ingest_table_failures"
  description = "Counts SAP Datasphere dlt table ingestion failures emitted to Cloud Logging"
  filter      = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"${google_cloud_run_v2_job.sap_datasphere_dlt_ingest.name}\" AND jsonPayload.event_type=\"sap_ingestion_table_error\""

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    labels {
      key         = "table_name"
      value_type  = "STRING"
      description = "Target table in landing_sap"
    }
  }

  label_extractors = {
    "table_name" = "EXTRACT(jsonPayload.table_name)"
  }

  depends_on = [google_project_service.logging_api]
}

resource "google_logging_metric" "sap_datasphere_volume_anomalies" {
  project     = var.project_id
  name        = "sap_datasphere_ingest_volume_anomalies"
  description = "Counts SAP Datasphere dlt table volume anomalies (unexpected row drops or spikes)"
  filter      = "resource.type=\"cloud_run_job\" AND resource.labels.job_name=\"${google_cloud_run_v2_job.sap_datasphere_dlt_ingest.name}\" AND jsonPayload.event_type=\"sap_ingestion_volume_anomaly\""

  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    labels {
      key         = "table_name"
      value_type  = "STRING"
      description = "Target table in landing_sap"
    }
  }

  label_extractors = {
    "table_name" = "EXTRACT(jsonPayload.table_name)"
  }

  depends_on = [google_project_service.logging_api]
}
