resource "google_cloud_identity_group" "this" {
  display_name         = var.display_name
  description          = var.description
  parent               = startswith(var.customer_id, "customers/") ? var.customer_id : "customers/${var.customer_id}"
  initial_group_config = var.initial_group_config

  group_key {
    id = var.group_email
  }

  labels = merge(
    {
      "cloudidentity.googleapis.com/groups.discussion_forum" = ""
    },
    var.is_security_group ? {
      "cloudidentity.googleapis.com/groups.security" = ""
    } : {},
  )
}

resource "google_cloud_identity_group_membership" "members" {
  for_each = setunion(var.members, var.owners)

  group = google_cloud_identity_group.this.id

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
  member  = "group:${google_cloud_identity_group.this.group_key[0].id}"

  depends_on = [google_cloud_identity_group.this]
}

resource "google_project_iam_member" "external_project_roles" {
  for_each = var.external_project_roles

  project = each.value.project
  role    = each.value.role
  member  = "group:${google_cloud_identity_group.this.group_key[0].id}"

  depends_on = [google_cloud_identity_group.this]
}
