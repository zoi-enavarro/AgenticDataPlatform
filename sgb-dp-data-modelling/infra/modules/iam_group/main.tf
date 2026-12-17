locals {
  resolved_group_email = var.create_group ? google_cloud_identity_group.this[0].group_key[0].id : var.group_email
  iam_member           = "group:${local.resolved_group_email}"

  dataset_role_bindings = merge([
    for dataset_id, roles in var.dataset_roles : {
      for role in roles : "${dataset_id}:${role}" => {
        dataset_id = dataset_id
        role       = role
      }
    }
  ]...)

  service_account_role_bindings = merge([
    for sa_id, roles in var.service_account_roles : {
      for role in roles : "${sa_id}:${role}" => {
        service_account_id = sa_id
        role               = role
      }
    }
  ]...)
}

resource "google_cloud_identity_group" "this" {
  count = var.create_group ? 1 : 0

  display_name         = var.display_name
  description          = var.description
  parent               = startswith(var.customer_id, "customers/") ? var.customer_id : "customers/${var.customer_id}"
  initial_group_config = var.initial_group_config

  group_key {
    id = var.group_email
  }

  labels = {
    "cloudidentity.googleapis.com/groups.discussion_forum" = ""
  }
}

resource "google_cloud_identity_group_membership" "members" {
  for_each = var.create_group ? setunion(var.members, var.owners) : toset([])

  group = google_cloud_identity_group.this[0].id

  preferred_member_key {
    id = each.value
  }

  roles {
    name = "MEMBER"
  }

  dynamic "roles" {
    for_each = contains(var.owners, each.value) ? ["OWNER"] : []
    content {
      name = roles.value
    }
  }
}

resource "google_project_iam_member" "project_roles" {
  for_each = var.project_roles

  project = var.project_id
  role    = each.value
  member  = local.iam_member

  depends_on = [google_cloud_identity_group.this]
}

resource "google_bigquery_dataset_iam_member" "dataset_roles" {
  for_each = local.dataset_role_bindings

  project    = var.project_id
  dataset_id = each.value.dataset_id
  role       = each.value.role
  member     = local.iam_member

  depends_on = [google_cloud_identity_group.this]
}

resource "google_service_account_iam_member" "service_account_roles" {
  for_each = local.service_account_role_bindings

  service_account_id = each.value.service_account_id
  role               = each.value.role
  member             = local.iam_member

  depends_on = [google_cloud_identity_group.this]
}
