# Per-agent Terraform root for sgb_weld_inspection_agent.
# State is isolated at gs://ssg-tf-state-agents-<env>/agents/sgb_weld_inspection_agent so adding or changing
# this agent never touches shared root infra/ or another agent's branch (One-Agent-Per-Branch Rule).

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = "agent-engineering"
    service     = "agent-platform"
    workstream  = "ws4"
    agent       = var.agent_name
  }
}

provider "google-beta" {
  project = var.project_id
  region  = var.region

  default_labels = {
    environment = var.environment
    managed_by  = "terraform"
    cost_center = var.cost_center
    team        = "agent-engineering"
    service     = "agent-platform"
    workstream  = "ws4"
    agent       = var.agent_name
  }
}

module "agent_registry" {
  source = "../../../infra/terraform/modules/agent-registry"

  project_id     = var.project_id
  region         = var.region
  agent_services = var.agent_services
}
