project_id                   = "ssg-prj-data-dev"
region                       = "europe-west3"
environment                  = "dev"
cost_center                  = "sgb-dp"
gcp_organization_id          = "800773337081"
cloud_identity_customer_id   = "C01hjkk6r"
create_cloud_identity_groups = false

# =============================================================================
# Declarative BigQuery Datasets (Medallion Architecture)
# Only Dataform service accounts hold dataEditor rights on managed datasets.
# =============================================================================
datasets = {
  landing_sap = {
    friendly_name = "Landing SAP (Cortex v7 CDC)"
    description   = "Raw SAP CDC tables ingested via Cortex Framework v7 foundation"
    iam = [
      {
        role   = "roles/bigquery.dataViewer"
        member = "serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"
      },
      {
        role   = "roles/bigquery.dataViewer"
        member = "serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"
      },
    ]
  }
  staging = {
    friendly_name = "Unified Staging Layer"
    description   = "Unified staging layer across all enterprise sources with cleansed, typed, and standardized fields"
    iam = [
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"
      },
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"
      },
    ]
  }
  mart = {
    friendly_name = "Analytical Mart Layer"
    description   = "Analytical data marts containing dimensional and fact tables created via Dataform and Cortex Framework"
    iam = [
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"
      },
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"
      },
    ]
  }
  staging_assertions = {
    friendly_name = "Staging Assertions"
    description   = "Assertion audit views and data quality validation tables created by Dataform"
    iam = [
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:service-$${project_number}@gcp-sa-dataform.iam.gserviceaccount.com"
      },
      {
        role   = "roles/bigquery.dataEditor"
        member = "serviceAccount:sa-dataform-runner@$${project_id}.iam.gserviceaccount.com"
      },
    ]
  }
}

# =============================================================================
# 1. Platform Engineers Group (Infrastructure Visibility & Troubleshooting)
# Org-level Cloud Identity group creation & memberships are centrally managed in:
# sgb-dp-platform/infra/environments/prod.tfvars
# Infrastructure mutations execute exclusively via Azure DevOps CI
# (sa-ado-data-dev@ssg-prj-agent-apps-prod.iam.gserviceaccount.com).
# =============================================================================
platform_engineers_group_email = "grp-sgb-platform-engineers@sgb-smit.group"

platform_engineers_project_roles = [
  "roles/iam.securityReviewer",
  "roles/logging.viewer",
  "roles/monitoring.viewer",
]

platform_engineers_dataset_roles = {}

# =============================================================================
# 2. Data Engineers Group (Data & Pipelines Responsibility)
# Org-level Cloud Identity group creation & memberships are centrally managed in:
# sgb-dp-platform/infra/environments/prod.tfvars
# Table writes execute exclusively via Dataform (sa-dataform-runner).
# =============================================================================
data_engineers_group_email = "grp-sgb-data-engineers@sgb-smit.group"

data_engineers_project_roles = [
  "roles/bigquery.jobUser",
  "roles/bigquery.readSessionUser",
  "roles/bigquery.metadataViewer",
  "roles/dataform.editor",
  "roles/dataplex.viewer",
  "roles/datacatalog.viewer",
  "roles/datalineage.viewer",
  "roles/logging.viewer",
  "roles/serviceusage.serviceUsageConsumer",
]

data_engineers_dataset_roles = {
  landing_sap        = ["roles/bigquery.dataViewer"]
  staging            = ["roles/bigquery.dataViewer"]
  mart               = ["roles/bigquery.dataViewer"]
  staging_assertions = ["roles/bigquery.dataViewer"]
}

data_engineers_dataform_runner_roles = [
  "roles/iam.serviceAccountUser",
]
