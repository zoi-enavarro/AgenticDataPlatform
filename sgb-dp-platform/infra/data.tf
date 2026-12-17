data "google_organization" "org" {
  count        = var.cloud_identity_customer_id == "" ? 1 : 0
  organization = var.gcp_organization_id

  depends_on = [google_project_service.host_cloudidentity_api]
}

locals {
  resolved_customer_id = var.cloud_identity_customer_id != "" ? var.cloud_identity_customer_id : data.google_organization.org[0].directory_customer_id
}
