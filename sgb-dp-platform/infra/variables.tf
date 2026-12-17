variable "host_project_id" {
  type        = string
  default     = "ssg-prj-agent-apps-prod"
  description = "Central GCP host project for identity and shared services"
}

variable "agents_dev_project_id" {
  type        = string
  default     = "ssg-prj-agents-dev"
  description = "GCP workload project for dev ADK agents and dev MCP servers"
}

variable "agents_prod_project_id" {
  type        = string
  default     = "ssg-prj-agents-prod"
  description = "GCP workload project for prod ADK agents and prod MCP servers"
}

variable "data_dev_project_id" {
  type        = string
  default     = "ssg-prj-data-dev"
  description = "GCP workload project for dev data integrations and Dataform modelling"
}

variable "data_prod_project_id" {
  type        = string
  default     = "ssg-prj-data-prod"
  description = "GCP workload project for prod data integrations and Dataform modelling"
}

variable "network_hub_project_id" {
  type        = string
  default     = "ssg-prj-networking-hub"
  description = "Central GCP Network Hub project for Shared VPC, hybrid connectivity, and perimeter firewall policies (391212045651)"

  validation {
    condition     = can(regex("^ssg-prj-[a-z0-9-]+$", var.network_hub_project_id))
    error_message = "network_hub_project_id must be a non-empty GCP project ID matching ^ssg-prj-[a-z0-9-]+$."
  }
}

variable "shared_services_project_id" {
  type        = string
  default     = "ssg-prj-shared-services"
  description = "Central GCP Shared Services project for WIF, CI/CD runner SAs, and self-hosted ADO runner VMs (243605214768)"

  validation {
    condition     = can(regex("^ssg-prj-[a-z0-9-]+$", var.shared_services_project_id))
    error_message = "shared_services_project_id must be a non-empty GCP project ID matching ^ssg-prj-[a-z0-9-]+$."
  }
}

variable "enable_legacy_host_wif_and_sas" {
  type        = bool
  default     = false
  description = "Controls whether legacy WIF pool (ado-pool) and runner SAs in ssg-prj-agent-apps-prod remain provisioned during the two-step zero-downtime migration (#54711)"
}

variable "enable_shared_vpc_host" {
  type        = bool
  default     = false
  description = "Controls whether google_compute_shared_vpc_host_project is activated on ssg-prj-networking-hub (requires org-level roles/compute.xpnAdmin)"
}

variable "enable_shared_services_runner_vm" {
  type        = bool
  default     = true
  description = "Controls whether the relocated Azure DevOps self-hosted runner Compute Engine VM (vm-ado-runner-shared-01) is provisioned in ssg-prj-shared-services (#54712)"
}

variable "runner_machine_type" {
  type        = string
  default     = "e2-standard-4"
  description = "Machine type for the self-hosted Azure DevOps runner VM in ssg-prj-shared-services"
}

variable "runner_zone" {
  type        = string
  default     = "europe-west1-b"
  description = "Compute Engine zone in europe-west1 for the self-hosted Azure DevOps runner VM"
}

variable "runner_pool_name" {
  type        = string
  default     = "Gemini-Enterprise"
  description = "Azure DevOps agent pool name where the self-hosted runner registers (#54712)"
}

variable "runner_agent_name" {
  type        = string
  default     = "azdo-agent-shared-01"
  description = "Name for the self-hosted Azure DevOps runner agent (#54712)"
}

variable "region" {
  type        = string
  default     = "europe-west1"
  description = "Default EU region (Belgium) for all regional GCP network and compute resources"
}

variable "sap_datasphere_region" {
  type        = string
  default     = "europe-west4"
  description = "GCP region for the SAP Datasphere PSC Network Attachment and deterministic Cloud NAT egress (must be europe-west4 for EU multi-region BigQuery connections per ADR-019)"

  validation {
    condition     = var.sap_datasphere_region == "europe-west4"
    error_message = "BigQuery EU multi-region connections require the PSC Network Attachment to reside in europe-west4 (ADR-019)."
  }
}

variable "sap_datasphere_subnet_cidr" {
  type        = string
  default     = "10.200.96.0/24"
  description = "CIDR block for snet-hub-sap-ew4 carved from the 10.200.96.0/19 reserved hub expansion range (ADR-017, ADR-019)"

  validation {
    condition     = can(cidrhost(var.sap_datasphere_subnet_cidr, 0)) && var.sap_datasphere_subnet_cidr != "10.200.0.0/24"
    error_message = "sap_datasphere_subnet_cidr must be a valid IPv4 CIDR block and must not overlap with snet-hub-transit-ew1 (10.200.0.0/24)."
  }
}

variable "ado_org_name" {
  type        = string
  description = "Azure DevOps organization name or ID used in the OIDC issuer URI"
}

# Azure DevOps pipeline OIDC tokens carry a subject of the form
# p://<org>/<project>/<pipeline>. This is the org segment of that subject, which
# is the organization display name rather than the GUID used in the issuer URI.
variable "ado_org_short_name" {
  type        = string
  default     = "SGBSMIT"
  description = "Azure DevOps organization display name as it appears in the OIDC subject claim"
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

variable "gemini_enterprise_user_group_email" {
  type        = string
  default     = "grp-sgb-gemini-enterprise-users@sgb-smit.group"
  description = "Cloud Identity Group email for Gemini Enterprise & Agent Platform users in ssg-prj-agent-apps-prod"
}

variable "gemini_enterprise_user_roles" {
  type = set(string)
  default = [
    "roles/discoveryengine.agentspaceRestrictedUser", # Project-level role without access to any app; app access is granted per engine (AB#56274)
    "roles/aiplatform.user",                          # Vertex AI / Agent Platform User
  ]
  description = "IAM roles bound to the Gemini Enterprise users group on ssg-prj-agent-apps-prod. roles/discoveryengine.agentspaceUser is deliberately not bound here: at project level it opens every app in the project, so it is granted per engine (AB#56274). roles/discoveryengine.agentUser is deliberately not bound here: at project level it shares every agent listing with the whole group. It is granted per listing to named users only (ADR-014)."

  validation {
    condition     = !contains(var.gemini_enterprise_user_roles, "roles/discoveryengine.agentUser") && !contains(var.gemini_enterprise_user_roles, "roles/discoveryengine.agentspaceUser")
    error_message = "The main users group must not hold roles/discoveryengine.agentUser (ADR-014: grant per listing) or roles/discoveryengine.agentspaceUser (AB#56274: grant per engine) at project level."
  }
}

variable "gemini_enterprise_user_workload_roles" {
  type = set(string)
  default = [
    "roles/aiplatform.user",                  # Invoke Vertex AI Gemini models & Reasoning Engines under delegated user OAuth token (ADR-016)
    "roles/serviceusage.serviceUsageConsumer" # Use project quota for user-attributed Vertex AI model calls (ADR-016)
  ]
  description = "IAM roles bound to the Gemini Enterprise users group on the prod agent workload project (ssg-prj-agents-prod) so user-delegated OAuth tokens can invoke Vertex AI Gemini models directly (ADR-016). The dev project is covered by the dev users group (ADR-009, AB#56274)."
}

variable "gemini_enterprise_user_members" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to onboard into the Gemini Enterprise users group"

  validation {
    condition = alltrue([
      for m in var.gemini_enterprise_user_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "gemini_enterprise_user_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to grant OWNER (and MEMBER) role on the Gemini Enterprise users group"

  validation {
    condition = alltrue([
      for o in var.gemini_enterprise_user_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}

variable "gemini_enterprise_dev_user_group_email" {
  type        = string
  default     = "grp-sgb-gemini-enterprise-dev-users@sgb-smit.group"
  description = "Cloud Identity Group email for engineers allowed to use the Gemini Enterprise DEV app (gemini-enterprise-app-dev_*) in ssg-prj-agent-apps-prod (AB#54784)"

  validation {
    condition     = can(regex("^grp-sgb-[a-z0-9-]+@sgb-smit\\.group$", var.gemini_enterprise_dev_user_group_email))
    error_message = "gemini_enterprise_dev_user_group_email must match ^grp-sgb-<name>@sgb-smit.group (ADR-009)."
  }
}

variable "gemini_enterprise_dev_user_roles" {
  type = set(string)
  default = [
    "roles/discoveryengine.agentspaceRestrictedUser", # Project-level role without access to any app; app access is granted per engine
    "roles/aiplatform.user",                          # Vertex AI / Agent Platform User
  ]
  description = "IAM roles bound to the Gemini Enterprise DEV users group on ssg-prj-agent-apps-prod. roles/discoveryengine.agentspaceUser on the dev engine is granted with infra/scripts/grant_engine_user.sh (see docs/02-architecture/concepts/gemini-enterprise-user-access.md, section 5)."

  validation {
    condition     = !contains(var.gemini_enterprise_dev_user_roles, "roles/discoveryengine.agentUser") && !contains(var.gemini_enterprise_dev_user_roles, "roles/discoveryengine.agentspaceUser")
    error_message = "The dev group must not hold roles/discoveryengine.agentUser (ADR-014: grant per listing) or roles/discoveryengine.agentspaceUser (project level opens every app) at project level."
  }
}

variable "gemini_enterprise_dev_user_workload_roles" {
  type = set(string)
  default = [
    "roles/aiplatform.user",                  # Invoke Vertex AI Gemini models & Reasoning Engines under delegated user OAuth token (ADR-016)
    "roles/serviceusage.serviceUsageConsumer" # Use project quota for user-attributed Vertex AI model calls (ADR-016)
  ]
  description = "IAM roles bound to the Gemini Enterprise DEV users group on ssg-prj-agents-dev only (ADR-016)"
}

variable "gemini_enterprise_dev_user_members" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses allowed to use the Gemini Enterprise DEV app"

  validation {
    condition = alltrue([
      for m in var.gemini_enterprise_dev_user_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "gemini_enterprise_dev_user_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to grant OWNER (and MEMBER) role on the Gemini Enterprise DEV users group"

  validation {
    condition = alltrue([
      for o in var.gemini_enterprise_dev_user_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}

# -----------------------------------------------------------------------------
# Platform Engineers Group (Org-level Cloud Identity Group)
# -----------------------------------------------------------------------------
variable "platform_engineers_group_email" {
  type        = string
  default     = "grp-sgb-platform-engineers@sgb-smit.group"
  description = "Cloud Identity Group email for Platform Engineers across SGB GCP projects"
}

variable "platform_engineers_roles" {
  type = set(string)
  default = [
    "roles/appoptimize.viewer",
    "roles/cloudhub.operator",
    "roles/iam.securityReviewer",
    "roles/logging.viewer",
    "roles/monitoring.viewer",
    "roles/recommender.viewer",
    "roles/run.viewer",
  ]
  description = "Project-level IAM roles bound to grp-sgb-platform-engineers across host, shared, and agent workload projects for observability and FinOps cost visibility"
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
# Data Engineers Group (Org-level Cloud Identity Group)
# -----------------------------------------------------------------------------
variable "data_engineers_group_email" {
  type        = string
  default     = "grp-sgb-data-engineers@sgb-smit.group"
  description = "Cloud Identity Group email for Data Engineers responsible for BigQuery data and Dataform pipelines"
}

variable "data_engineers_roles" {
  type        = set(string)
  default     = []
  description = "Project-level IAM roles bound to grp-sgb-data-engineers on the host project (data project bindings are managed in sgb-dp-data-modelling)"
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

# -----------------------------------------------------------------------------
# Data Internal Readers Group (Org-level Cloud Identity Security Group)
# Baseline discovery and Internal Data Product access in ssg-prj-data-prod
# -----------------------------------------------------------------------------
variable "data_internal_readers_group_email" {
  type        = string
  default     = "grp-sgb-data-internal-readers@sgb-smit.group"
  description = "Cloud Identity Security Group email for baseline Knowledge Catalog discovery and Internal Data Product access in ssg-prj-data-prod"
}

variable "data_internal_readers_members" {
  type        = set(string)
  default     = []
  description = "Set of active @sgb-smit.group user email addresses onboarded into grp-sgb-data-internal-readers"

  validation {
    condition = alltrue([
      for m in var.data_internal_readers_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "data_internal_readers_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group user email addresses to grant OWNER (and MEMBER) role on grp-sgb-data-internal-readers"

  validation {
    condition = alltrue([
      for o in var.data_internal_readers_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}

# -----------------------------------------------------------------------------
# Data Confidential Controlling Group (Org-level Cloud Identity Security Group)
# Consumer memberships are managed dynamically by Knowledge Catalog Governance Workflows
# -----------------------------------------------------------------------------
variable "data_conf_controlling_group_email" {
  type        = string
  default     = "grp-sgb-data-conf-controlling@sgb-smit.group"
  description = "Cloud Identity Security Group email for Confidential Sales and Controlling Data Product access (members managed via Knowledge Catalog Governance Workflows)"
}

variable "data_conf_controlling_members" {
  type        = set(string)
  default     = []
  description = "Keep empty in prod.tfvars so Knowledge Catalog Governance Workflows manages approved consumer memberships without Terraform drift"

  validation {
    condition = alltrue([
      for m in var.data_conf_controlling_members : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", m))
    ])
    error_message = "All group members must use @sgb-smit.group email addresses."
  }
}

variable "data_conf_controlling_owners" {
  type        = set(string)
  default     = []
  description = "Set of @sgb-smit.group approver/owner emails granted OWNER role on grp-sgb-data-conf-controlling so Console approvals can add members automatically"

  validation {
    condition = alltrue([
      for o in var.data_conf_controlling_owners : can(regex("^[a-zA-Z0-9._%+-]+@sgb-smit\\.group$", o))
    ])
    error_message = "All group owners must use @sgb-smit.group email addresses."
  }
}

# -----------------------------------------------------------------------------
# Shared Cloud Monitoring & Google Chat Alert Notifications (#56675)
# -----------------------------------------------------------------------------
variable "platform_alerts_google_chat_space_id" {
  type        = string
  default     = ""
  description = "Optional Google Chat Space ID (e.g., spaces/AAAA...) when using the native Google Cloud Monitoring app notification channel (#56675)"
}
