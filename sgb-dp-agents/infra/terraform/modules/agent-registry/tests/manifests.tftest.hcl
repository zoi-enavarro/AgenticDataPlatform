run "creates_one_service_per_manifest_entry" {
  command = plan

  variables {
    project_id = "ssg-prj-agents-dev"
    agent_services = [
      {
        agent_name   = "demo_agent"
        service_name = "catalog-demo_agent-docx_templater"
        protocol     = "JSONRPC"
        env_var      = "DOCX_MCP_URL"
      }
    ]
  }

  assert {
    condition     = length(google_agent_registry_service.catalog) == 1
    error_message = "Expected exactly one Agent Registry service for one manifest entry"
  }
}

run "empty_manifest_list_creates_nothing" {
  command = plan

  variables {
    project_id     = "ssg-prj-agents-dev"
    agent_services = []
  }

  assert {
    condition     = length(google_agent_registry_service.catalog) == 0
    error_message = "Expected zero Agent Registry services when agent_services is empty"
  }
}
