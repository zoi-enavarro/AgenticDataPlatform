# The ONE central Agent Gateway for the whole agent fleet.
# Deliberately a singleton: instantiate this module exactly once, from
# infra/terraform/platform/agent-gateway. Per-agent egress allowlist entries
# live in the sibling agent-egress-destinations module, NOT here.
resource "google_network_services_agent_gateway" "gateway" {
  provider = google-beta

  project  = var.project_id
  location = var.region
  name     = var.gateway_name

  # Verified 2026-09-21: the google-beta provider DOES expose `registries`.
  # A gateway must link to exactly ONE (regional) Agent Registry.
  registries = var.registry_ids

  google_managed {
    governed_access_path = "AGENT_TO_ANYWHERE"
  }
}
