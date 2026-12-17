module "gemini_enterprise_users_group" {
  source = "./modules/iam_group"

  project_id    = var.host_project_id
  customer_id   = local.resolved_customer_id
  group_email   = var.gemini_enterprise_user_group_email
  display_name  = "SGB Gemini Enterprise & Agent Platform Users"
  description   = "Grants end-user access to the Gemini Enterprise App and Agent Platform in ${var.host_project_id}"
  project_roles = var.gemini_enterprise_user_roles
  # Workload roles only on the prod agents project (ADR-009 environment isolation).
  # Engineers get them on ssg-prj-agents-dev through gemini_enterprise_dev_users_group.
  external_project_roles = {
    for role in var.gemini_enterprise_user_workload_roles :
    "${var.agents_prod_project_id}:${role}" => {
      project = var.agents_prod_project_id
      role    = role
    }
  }
  members = var.gemini_enterprise_user_members
  owners  = var.gemini_enterprise_user_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
  ]
}

# Dev-app access group (AB#54784): members are the only identities that receive
# roles/discoveryengine.agentspaceUser on the dev engine (granted via
# engines.setIamPolicy, not Terraform). Additive until the main group's project
# role is switched to agentspaceRestrictedUser.
module "gemini_enterprise_dev_users_group" {
  source = "./modules/iam_group"

  project_id    = var.host_project_id
  customer_id   = local.resolved_customer_id
  group_email   = var.gemini_enterprise_dev_user_group_email
  display_name  = "SGB Gemini Enterprise Dev App Users"
  description   = "Engineers allowed to use the Gemini Enterprise dev app in ${var.host_project_id}"
  project_roles = var.gemini_enterprise_dev_user_roles
  # ADR-016: user-delegated OAuth calls to Vertex AI need these on the dev agents project,
  # also for engineers who are not members of the main users group.
  external_project_roles = {
    for role in var.gemini_enterprise_dev_user_workload_roles :
    "${var.agents_dev_project_id}:${role}" => {
      project = var.agents_dev_project_id
      role    = role
    }
  }
  members = var.gemini_enterprise_dev_user_members
  owners  = var.gemini_enterprise_dev_user_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
    google_project_service.agents_dev_apis,
  ]
}

module "platform_engineers_group" {
  source = "./modules/iam_group"

  project_id    = var.host_project_id
  customer_id   = local.resolved_customer_id
  group_email   = var.platform_engineers_group_email
  display_name  = "SGB Platform Engineers"
  description   = "Platform engineers responsible for GCP infrastructure and observability across SGB platform projects"
  project_roles = var.platform_engineers_roles
  external_project_roles = merge(
    {
      for role in var.platform_engineers_roles :
      "${var.network_hub_project_id}:${role}" => {
        project = var.network_hub_project_id
        role    = role
      }
    },
    {
      for role in var.platform_engineers_roles :
      "${var.shared_services_project_id}:${role}" => {
        project = var.shared_services_project_id
        role    = role
      }
    },
    {
      for role in var.platform_engineers_roles :
      "${var.agents_dev_project_id}:${role}" => {
        project = var.agents_dev_project_id
        role    = role
      }
    },
    {
      for role in var.platform_engineers_roles :
      "${var.agents_prod_project_id}:${role}" => {
        project = var.agents_prod_project_id
        role    = role
      }
    },
  )
  members = var.platform_engineers_members
  owners  = var.platform_engineers_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
    google_project_service.network_hub_apis,
    google_project_service.shared_services_apis,
    google_project_service.agents_dev_apis,
    google_project_service.agents_prod_apis,
  ]
}

module "data_engineers_group" {
  source = "./modules/iam_group"

  project_id    = var.host_project_id
  customer_id   = local.resolved_customer_id
  group_email   = var.data_engineers_group_email
  display_name  = "SGB Data Engineers"
  description   = "Data engineers responsible for BigQuery Medallion datasets and Dataform pipelines in ssg-prj-data-dev and ssg-prj-data-prod"
  project_roles = var.data_engineers_roles
  members       = var.data_engineers_members
  owners        = var.data_engineers_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
  ]
}

module "data_internal_readers_group" {
  source = "./modules/iam_group"

  project_id        = var.host_project_id
  customer_id       = local.resolved_customer_id
  group_email       = var.data_internal_readers_group_email
  display_name      = "SGB Data Internal Readers"
  description       = "Baseline Knowledge Catalog discovery and Internal Data Product read access in ssg-prj-data-prod"
  is_security_group = false
  project_roles     = []
  members           = var.data_internal_readers_members
  owners            = var.data_internal_readers_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
  ]
}

module "data_conf_controlling_group" {
  source = "./modules/iam_group"

  project_id        = var.host_project_id
  customer_id       = local.resolved_customer_id
  group_email       = var.data_conf_controlling_group_email
  display_name      = "SGB Data Confidential Controlling Readers"
  description       = "Confidential Sales and Controlling Data Product read access in ssg-prj-data-prod (consumer memberships managed via Knowledge Catalog Governance Workflows)"
  is_security_group = false
  project_roles     = []
  members           = var.data_conf_controlling_members
  owners            = var.data_conf_controlling_owners

  depends_on = [
    google_project_service.host_iam_api,
    google_project_service.host_cloudidentity_api,
  ]
}
