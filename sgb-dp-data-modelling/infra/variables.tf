variable "project_id" {
  description = "The GCP Project ID"
  type        = string
}

variable "region" {
  description = "The default GCP region"
  type        = string
  default     = "europe-west3"
}

variable "environment" {
  type        = string
  description = "Deployment environment (dev or prod)"
}

variable "cost_center" {
  type        = string
  default     = "sgb-dp"
  description = "SGB corporate cost center code for mandatory FinOps resource labeling (ADR-005)"
}

variable "gcp_organization_id" {
  type        = string
  default     = "800773337081"
  description = "GCP Organization numeric ID (e.g. 800773337081) used to look up directory_customer_id when cloud_identity_customer_id is not explicitly set"
}

variable "cloud_identity_customer_id" {
  type        = string
  default     = "C01hjkk6r"
  description = "Google Cloud Identity Customer ID (e.g. C01hjkk6r). If empty, looked up from gcp_organization_id via data.google_organization."
}

variable "create_cloud_identity_groups" {
  type        = bool
  default     = false
  description = "Whether this workspace creates the org-level Cloud Identity groups and memberships (set false because org-level groups and memberships are centrally provisioned in sgb-dp-platform)"
}

# -----------------------------------------------------------------------------
# Declarative BigQuery Datasets (Managed via .tfvars)
# -----------------------------------------------------------------------------
variable "datasets" {
  description = "Declarative map of BigQuery datasets and explicit service account IAM bindings (supports $${project_id} and $${project_number} templates)"
  type = map(object({
    friendly_name = string
    description   = string
    iam = optional(list(object({
      role   = string
      member = string
    })), [])
  }))
  default = {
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
}

# -----------------------------------------------------------------------------
# Platform Engineers Group (Infrastructure Visibility & Troubleshooting)
# -----------------------------------------------------------------------------
variable "platform_engineers_group_email" {
  type        = string
  default     = "grp-sgb-platform-engineers@sgb-smit.group"
  description = "Cloud Identity Group email for Platform Engineers responsible for GCP infrastructure via CI/CD"
}

variable "platform_engineers_project_roles" {
  type = set(string)
  default = [
    "roles/iam.securityReviewer",
    "roles/logging.viewer",
    "roles/monitoring.viewer",
  ]
  description = "Project-level IAM roles bound to grp-sgb-platform-engineers (all infrastructure mutations execute exclusively through CI/CD)"
}

variable "platform_engineers_dataset_roles" {
  type        = map(set(string))
  default     = {}
  description = "Dataset-level IAM roles bound to grp-sgb-platform-engineers"
}

variable "platform_engineers_members" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to onboard into grp-sgb-platform-engineers"

  validation {
    condition = alltrue([
      for m in var.platform_engineers_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "platform_engineers_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to grant OWNER (and MEMBER) role on grp-sgb-platform-engineers"

  validation {
    condition = alltrue([
      for o in var.platform_engineers_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}

# -----------------------------------------------------------------------------
# Data Engineers Group (Data & Pipelines Responsibility)
# -----------------------------------------------------------------------------
variable "data_engineers_group_email" {
  type        = string
  default     = "grp-sgb-data-engineers@sgb-smit.group"
  description = "Cloud Identity Group email for Data Engineers responsible for BigQuery data and Dataform pipelines"
}

variable "data_engineers_project_roles" {
  type = set(string)
  default = [
    "roles/bigquery.jobUser",
    "roles/bigquery.readSessionUser",
    "roles/bigquery.metadataViewer",
    "roles/dataform.viewer",
    "roles/dataplex.viewer",
    "roles/datacatalog.viewer",
    "roles/datalineage.viewer",
    "roles/logging.viewer",
    "roles/serviceusage.serviceUsageConsumer",
  ]
  description = "Project-level IAM roles bound to grp-sgb-data-engineers for querying BigQuery and inspecting Dataform pipelines"
}

variable "data_engineers_dataset_roles" {
  type = map(set(string))
  default = {
    landing_sap        = ["roles/bigquery.dataViewer"]
    staging            = ["roles/bigquery.dataViewer"]
    mart               = ["roles/bigquery.dataViewer"]
    staging_assertions = ["roles/bigquery.dataViewer"]
  }
  description = "Dataset-level BigQuery IAM roles bound to grp-sgb-data-engineers across Medallion tiers (writes happen exclusively via Dataform SA)"
}

variable "data_engineers_dataform_runner_roles" {
  type        = set(string)
  default     = []
  description = "Service account IAM roles bound to grp-sgb-data-engineers on sa-dataform-runner for Dataform strict act-as execution in dev"
}

variable "data_engineers_members" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to onboard into grp-sgb-data-engineers"

  validation {
    condition = alltrue([
      for m in var.data_engineers_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "data_engineers_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to grant OWNER (and MEMBER) role on grp-sgb-data-engineers"

  validation {
    condition = alltrue([
      for o in var.data_engineers_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}
