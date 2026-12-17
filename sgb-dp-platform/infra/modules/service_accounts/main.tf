resource "google_service_account" "this" {
  project      = var.project_id
  account_id   = var.account_id
  display_name = var.display_name
  description  = var.description
}

resource "google_service_account_iam_member" "wif_pipeline" {
  for_each = var.pipeline_names

  service_account_id = google_service_account.this.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${var.workload_identity_pool_name}/attribute.ado_pipeline/${each.value}"
}

resource "google_service_account_iam_member" "self_openid_token" {
  count = var.allow_self_openid_token ? 1 : 0

  service_account_id = google_service_account.this.name
  role               = "roles/iam.serviceAccountOpenIdTokenCreator"
  member             = "serviceAccount:${google_service_account.this.email}"
}

resource "google_project_iam_member" "project_roles" {
  # checkov:skip=CKV_GCP_49:The platform CI/CD runner service account (sa-ado-agent-apps-prod) requires roles/iam.serviceAccountAdmin at the host project level to provision and manage pipeline runner service accounts via Terraform.
  for_each = var.project_roles

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.this.email}"
}

locals {
  external_role_bindings = merge([
    for project_id, roles in var.external_project_roles : {
      for role in roles : "${project_id}:${role}" => {
        project_id = project_id
        role       = role
      }
    }
  ]...)

  external_conditional_role_bindings = merge([
    for project_id, bindings in var.external_project_conditional_roles : {
      for b in bindings : "${project_id}:${b.role}:${b.condition.title}" => {
        project_id = project_id
        role       = b.role
        condition  = b.condition
      }
    }
  ]...)
}

resource "google_project_iam_member" "external_project_roles" {
  # checkov:skip=CKV_GCP_49:Central control-plane (sa-ado-platform-prod) and workload Terraform deployer service accounts require roles/iam.serviceAccountAdmin, roles/iam.serviceAccountUser, and roles/resourcemanager.projectIamAdmin on target workload projects to provision and bind runtime service accounts via Terraform (#55129, #55168).
  for_each = local.external_role_bindings

  project = each.value.project_id
  role    = each.value.role
  member  = "serviceAccount:${google_service_account.this.email}"
}

resource "google_project_iam_member" "external_project_conditional_roles" {
  # checkov:skip=CKV_GCP_49:Conditional roles/resourcemanager.projectIamAdmin on agent workload projects is restricted by IAM condition to only the 7 Vertex AI Agent Identity baseline runtime roles and roles/agentregistry.viewer (#53495, #55340, #54760).
  for_each = local.external_conditional_role_bindings

  project = each.value.project_id
  role    = each.value.role
  member  = "serviceAccount:${google_service_account.this.email}"

  condition {
    title       = each.value.condition.title
    description = each.value.condition.description
    expression  = each.value.condition.expression
  }
}
