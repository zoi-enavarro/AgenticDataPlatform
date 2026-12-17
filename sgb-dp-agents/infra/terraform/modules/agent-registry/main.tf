terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 6.0"
    }
  }
}

locals {
  services_by_name = { for s in var.agent_services : s.service_name => s }

  service_defaults = {
    "aiplatform.mtls.googleapis.com" = {
      suffix       = "aiplatform"
      display_name = "Vertex AI model calls (baseline egress)"
      description  = "Baseline platform allowlist entry — agent model calls, required before Agent Gateway attachment"
    }
    "europe-west1-aiplatform.mtls.googleapis.com" = {
      suffix       = "aiplatform-eu"
      display_name = "Vertex AI regional model calls (baseline egress)"
      description  = "Baseline platform allowlist entry — regional Vertex AI calls in europe-west1, required before Agent Gateway attachment"
    }
    "aiplatform.googleapis.com" = {
      suffix       = "aiplatform-std"
      display_name = "Vertex AI standard model calls"
      description  = "Vertex AI standard API endpoint (aiplatform.googleapis.com)"
    }
    "europe-west1-aiplatform.googleapis.com" = {
      suffix       = "aiplatform-eu-std"
      display_name = "Vertex AI regional standard model calls"
      description  = "Vertex AI regional standard API endpoint (europe-west1-aiplatform.googleapis.com)"
    }
    "aiplatform.eu.rep.mtls.googleapis.com" = {
      suffix       = "aiplatform-eurep-mtls"
      display_name = "Vertex AI EU REP mTLS model calls"
      description  = "Vertex AI EU REP mTLS API endpoint (aiplatform.eu.rep.mtls.googleapis.com)"
    }
    "aiplatform.eu.rep.googleapis.com" = {
      suffix       = "aiplatform-eurep-std"
      display_name = "Vertex AI EU REP standard model calls"
      description  = "Vertex AI EU REP standard API endpoint (aiplatform.eu.rep.googleapis.com)"
    }
    "eu-aiplatform.googleapis.com" = {
      suffix       = "aiplatform-eu-multi-std"
      display_name = "Vertex AI EU multi-region standard model calls"
      description  = "Vertex AI EU multi-region standard API endpoint (eu-aiplatform.googleapis.com)"
    }
    "eu-aiplatform.mtls.googleapis.com" = {
      suffix       = "aiplatform-eu-multi-mtls"
      display_name = "Vertex AI EU multi-region mTLS model calls"
      description  = "Vertex AI EU multi-region mTLS API endpoint (eu-aiplatform.mtls.googleapis.com)"
    }
    "cloudresourcemanager.googleapis.com" = {
      suffix       = "cloudresourcemanager"
      display_name = "Cloud Resource Manager API"
      description  = "Cloud Resource Manager API egress, required for project metadata resolution"
    }
    "cloudresourcemanager.mtls.googleapis.com" = {
      suffix       = "cloudresourcemanager-mtls"
      display_name = "Cloud Resource Manager mTLS API"
      description  = "Cloud Resource Manager mTLS API egress"
    }
    "cloudtrace.mtls.googleapis.com" = {
      suffix       = "cloudtrace"
      display_name = "Cloud Trace calls (baseline egress)"
      description  = "Baseline platform allowlist entry — Cloud Trace API egress, required before Agent Gateway attachment"
    }
    "logging.googleapis.com" = {
      suffix       = "logging"
      display_name = "Cloud Logging calls (baseline egress)"
      description  = "Baseline platform allowlist entry — Cloud Logging API egress, required before Agent Gateway attachment"
    }
    "logging.mtls.googleapis.com" = {
      suffix       = "logging-mtls"
      display_name = "Cloud Logging mTLS calls"
      description  = "Cloud Logging mTLS API egress"
    }
    "telemetry.googleapis.com" = {
      suffix       = "telemetry"
      display_name = "Cloud Telemetry calls (baseline egress)"
      description  = "Baseline platform allowlist entry — Cloud Telemetry API egress, required before Agent Gateway attachment"
    }
    "telemetry.mtls.googleapis.com" = {
      suffix       = "telemetry-mtls"
      display_name = "Cloud Telemetry mTLS calls"
      description  = "Cloud Telemetry mTLS API egress"
    }
    "monitoring.googleapis.com" = {
      suffix       = "monitoring"
      display_name = "Cloud Monitoring calls (baseline egress)"
      description  = "Baseline platform allowlist entry — Cloud Monitoring API egress, required before Agent Gateway attachment"
    }
    "storage.googleapis.com" = {
      suffix       = "storage"
      display_name = "Cloud Storage API"
      description  = "Google Cloud Storage API egress, required for uploading contract reports to GCS buckets"
    }
    "iamcredentials.googleapis.com" = {
      suffix       = "iamcredentials"
      display_name = "IAM Credentials Service"
      description  = "IAM Credentials API egress, required for V4 signed download URL generation"
    }
    "iamcredentials.mtls.googleapis.com" = {
      suffix       = "iamcredentials-mtls"
      display_name = "IAM Credentials mTLS Service"
      description  = "IAM Credentials mTLS API egress"
    }
    "oauth2.googleapis.com" = {
      suffix       = "oauth2"
      display_name = "Google OAuth2 Token Service"
      description  = "Google OAuth2 Token API egress, required for auth token exchanges"
    }
    "sts.googleapis.com" = {
      suffix       = "sts"
      display_name = "Security Token Service"
      description  = "Google Security Token Service egress"
    }
    "sts.mtls.googleapis.com" = {
      suffix       = "sts-mtls"
      display_name = "Security Token Service mTLS"
      description  = "Google Security Token Service mTLS egress"
    }
    "www.googleapis.com" = {
      suffix       = "googleapis"
      display_name = "Google APIs Root"
      description  = "Google APIs Root domain egress"
    }
  }

  # Avoid duplicate Agent Registry URLs when a hostname is already registered via var.agent_services
  catalog_fqdns = toset([for s in var.agent_services : s.fqdn])

  egress_map = {
    for host in var.egress_hostnames :
    host => contains(keys(local.service_defaults), host) ? local.service_defaults[host] : {
      suffix       = substr(replace(replace(replace(host, ".googleapis.com", ""), ".a.run.app", ""), ".", "-"), 0, 40)
      display_name = "Baseline egress: ${host}"
      description  = "Baseline platform allowlist entry for ${var.agent_display_name} outbound calls, required for Agent Gateway attachment."
    }
    if !contains(local.catalog_fqdns, host)
  }
}

resource "google_agent_registry_service" "catalog" {
  provider = google-beta
  for_each = local.services_by_name

  project    = var.project_id
  location   = var.region
  service_id = substr(each.value.service_name, 0, 63)

  display_name = substr(each.key, 0, 63)
  description  = "Tool catalog entry generated from ${each.value.agent_name}/agent.yaml (${each.value.fqdn})."

  mcp_server_spec {
    type = "NO_SPEC"
  }

  interfaces {
    protocol_binding = each.value.protocol
    url              = "https://${each.value.fqdn}"
  }
}

resource "google_agent_registry_service" "egress_destination" {
  provider = google-beta
  for_each = local.egress_map

  project    = var.project_id
  location   = var.region
  service_id = substr("${var.agent_display_name}-${each.value.suffix}", 0, 63)

  display_name = each.value.display_name
  description  = each.value.description

  mcp_server_spec {
    type = "NO_SPEC"
  }

  interfaces {
    # GCP agentregistry.googleapis.com requires protocol_binding = "JSONRPC" for mcp_server_spec services
    # (the backend API rejects "HTTP_JSON" with Error code 3: instance not found in required enum, and the
    # google-beta Terraform provider schema rejects "REST").
    protocol_binding = "JSONRPC"
    url              = "https://${each.key}"
  }
}

