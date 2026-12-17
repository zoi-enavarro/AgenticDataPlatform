terraform {
  backend "gcs" {
    bucket = "ssg-prj-agents-dev-tfstate"
    prefix = "legal-agent/agents-project"
  }
}
