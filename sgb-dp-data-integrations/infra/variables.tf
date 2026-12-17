variable "project_id" {
  description = "The GCP project ID (ssg-prj-data-dev or ssg-prj-data-prod)"
  type        = string
}

variable "region" {
  description = "The GCP region for compute and regional resources"
  type        = string
  default     = "europe-west3"
}

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
  default     = "dev"
}

variable "cost_center" {
  description = "SGB corporate cost center code for mandatory FinOps resource labeling (ADR-005)"
  type        = string
  default     = "sgb-dp"
}

variable "team" {
  description = "Responsible engineering team label for FinOps tracking"
  type        = string
  default     = "data-platform"
}

variable "data_engineers_group_email" {
  description = "Cloud Identity Group email for Data Engineers"
  type        = string
  default     = "grp-sgb-data-engineers@sgb-smit.group"
}

# -----------------------------------------------------------------------------
# SAP Datasphere Federated BigQuery Connection (ADR-019)
# -----------------------------------------------------------------------------
variable "enable_sap_datasphere_connection" {
  type        = bool
  default     = false
  description = "Whether to provision the BigQuery saphana federated connection to SAP Datasphere in this environment (enabled in dev, disabled in prod until prod rollout)"
}

variable "sap_datasphere_connection_id" {
  type        = string
  default     = "sap-datasphere"
  description = "BigQuery connection ID in the EU multi-region for SAP Datasphere federated queries via PSC Network Attachment (Cloud NAT)"
}

variable "sap_datasphere_direct_connection_id" {
  type        = string
  default     = "sgb-datasphere-bq-conn"
  description = "BigQuery connection ID in the EU multi-region for direct SAP Datasphere federated queries without a PSC Network Attachment"
}

variable "sap_datasphere_host_port" {
  type        = string
  default     = ""
  description = "SAP Datasphere HANA SQL endpoint in <host>:<port> format (e.g., <instance>.hana.prod-eu10.hanacloud.ondemand.com:443)"

  validation {
    condition     = var.sap_datasphere_host_port == "" || can(regex("^[^:\\s]+:[0-9]{1,5}$", var.sap_datasphere_host_port))
    error_message = "sap_datasphere_host_port must be empty (when disabled) or in <host>:<port> format."
  }
}

variable "sap_datasphere_username" {
  type        = string
  default     = ""
  description = "Database user name for the SAP Datasphere space SQL schema"
}

variable "sap_datasphere_network_attachment" {
  type        = string
  default     = "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
  description = "Canonical Compute Engine Network Attachment URI in ssg-prj-networking-hub (europe-west4)"

  validation {
    condition     = can(regex("^projects/[^/]+/regions/europe-west4/networkAttachments/[^/]+$", var.sap_datasphere_network_attachment))
    error_message = "sap_datasphere_network_attachment must be a canonical europe-west4 Network Attachment URI (projects/<project>/regions/europe-west4/networkAttachments/<name>)."
  }
}

# -----------------------------------------------------------------------------
# SAP Datasphere dlt Incremental Ingestion Job (AB#55755)
# -----------------------------------------------------------------------------
variable "sap_landing_dataset_id" {
  description = "Target BigQuery landing dataset in the EU multi-region (provisioned by sgb-dp-data-modelling)"
  type        = string
  default     = "landing_sap"
}

variable "sap_prelanding_dataset_id" {
  description = "Dedicated BigQuery prelanding dataset in the EU multi-region for SAP ingestion watermarks, operational telemetry, and dlt staging"
  type        = string
  default     = "prelanding_sap"
}

variable "sap_datasphere_dlt_image" {
  description = "Container image URI for the SAP Datasphere dlt ingestion Cloud Run Job"
  type        = string
  default     = "europe-west3-docker.pkg.dev/ssg-prj-data-dev/data-integrations/sap-datasphere:latest"
}
