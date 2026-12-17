provider "google" {
  project = "ssg-prj-agent-apps-prod"
}

resource "google_project_service" "agent_registry" {
  project = "ssg-prj-agent-apps-prod"
  service = "agentregistry.googleapis.com"

  disable_on_destroy = false
}
