resource "google_project_service" "api" {
  for_each = toset(var.apis)

  project = var.project_id
  service = each.value

  # Both projects this module targets are shared with systems outside the
  # agent fleet (BigQuery/Dataplex pipelines, other hosted apps). Never let
  # a `terraform destroy` or a catalog edit disable an API something else
  # depends on.
  disable_on_destroy         = false
  disable_dependent_services = false
}
