# Per-agent egress allowlist entries in the regional Agent Registry.
# One google_agent_registry_service per hostname. Service IDs are namespaced
# by agent_name so multiple agents can register the same hostname without
# colliding. This module creates NO gateway - the central gateway is created
# once by the sibling agent-gateway module.
locals {
  # Registry service IDs must be DNS-ish: lowercase alphanumerics and hyphens.
  # Readable prefix, truncated to 20 chars, plus a 6-char hash of the FULL
  # hostname. The hash is not decoration: Cloud Run URLs routinely share long
  # prefixes, so truncation alone would let two distinct hostnames collapse to
  # the same service_id and collide at apply time - a bug that only shows up
  # once the fleet has several agents. Total length stays under 63:
  # agent_name (<=31) + 1 + 20 + 1 + 6 = 59.
  host_clean = {
    for host in var.hostnames :
    host => substr(
      replace(
        replace(
          replace(
            replace(host, ".googleapis.com", ""),
            ".a.run.app", ""
          ),
          ".", "-"
        ),
        "_", "-"
      ),
      0, 20
    )
  }

  host_suffix = {
    for host in var.hostnames :
    host => "${local.host_clean[host]}-${substr(md5(host), 0, 6)}"
  }
}

resource "google_agent_registry_service" "egress_destination" {
  provider = google-beta

  for_each = toset(var.hostnames)

  project    = var.project_id
  location   = var.region
  service_id = "${var.agent_name}-${local.host_suffix[each.value]}"

  display_name = "${var.agent_name} egress: ${each.value}"
  description  = "Egress allowlist entry for agent ${var.agent_name}; permits outbound calls to ${each.value} through the central Agent Gateway."

  mcp_server_spec {
    type = "NO_SPEC"
  }

  interfaces {
    protocol_binding = "JSONRPC"
    url              = "https://${each.value}"
  }
}
