terraform {
  required_version = ">= 1.9"
  required_providers {
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
  }
  backend "gcs" {
    bucket = "ssg-tf-state-platform-prod"
    prefix = "gemini-enterprise/apps"
  }
}

provider "google-beta" {
  project               = var.project_id
  billing_project       = var.project_id
  user_project_override = true
  region                = "europe-west1"
  default_labels = {
    environment = "prod"
    managed_by  = "terraform"
    cost_center = "sgb-agent-engineering"
    team        = "agent-engineering"
    service     = "gemini-enterprise"
    workstream  = "ws4"
  }
}

# 1. Import block for existing Dev App (ensures zero downtime / zero recreation)
import {
  to = module.gemini_enterprise_dev.google_discovery_engine_search_engine.app
  id = "projects/${var.project_number}/locations/${var.location}/collections/default_collection/engines/${var.dev_engine_id}"
}

module "gemini_enterprise_dev" {
  source         = "../../modules/gemini-enterprise-app"
  project_id     = var.project_number
  location       = var.location
  engine_id      = var.dev_engine_id
  display_name   = "gemini-enterprise-app-dev"
  company_name   = "SGB Smit"
  search_tier    = "SEARCH_TIER_ENTERPRISE"
  search_add_ons = ["SEARCH_ADD_ON_LLM"]
  data_store_ids = ["mcp-salesforce_1791208799632_mcp_data"]
}

# 2. Production Gemini Enterprise App (fresh provisioning with identical feature parity)
module "gemini_enterprise_prod" {
  source         = "../../modules/gemini-enterprise-app"
  project_id     = var.project_number
  location       = var.location
  engine_id      = var.prod_engine_id
  display_name   = "SGB Agent Platform (Production)"
  company_name   = "SGB-SMIT"
  search_tier    = "SEARCH_TIER_ENTERPRISE"
  search_add_ons = ["SEARCH_ADD_ON_LLM"]
  data_store_ids = ["mcp-salesforce_1791208799632_mcp_data"]
}

# 3. Import & codify existing Dual Agent Gateways in ssg-prj-agent-apps-prod (Task #55568)
# Each gateway is linked to its environment-scoped Agent Registry in ssg-prj-agents-dev / ssg-prj-agents-prod.
import {
  to = google_network_services_agent_gateway.dev_gateway
  id = "projects/${var.project_id}/locations/${var.gateway_region}/agentGateways/${var.dev_gateway_name}"
}

resource "google_network_services_agent_gateway" "dev_gateway" {
  provider = google-beta

  project  = var.project_id
  location = var.gateway_region
  name     = var.dev_gateway_name

  protocols = ["MCP"]
  registries = [
    "//agentregistry.googleapis.com/projects/${var.dev_agents_project_id}/locations/${var.gateway_region}"
  ]

  google_managed {
    governed_access_path = "AGENT_TO_ANYWHERE"
  }
}

import {
  to = google_network_services_agent_gateway.prod_gateway
  id = "projects/${var.project_id}/locations/${var.gateway_region}/agentGateways/${var.prod_gateway_name}"
}

resource "google_network_services_agent_gateway" "prod_gateway" {
  provider = google-beta

  project  = var.project_id
  location = var.gateway_region
  name     = var.prod_gateway_name

  protocols = ["MCP"]
  registries = [
    "//agentregistry.googleapis.com/projects/${var.prod_agents_project_id}/locations/${var.gateway_region}"
  ]

  google_managed {
    governed_access_path = "AGENT_TO_ANYWHERE"
  }
}


