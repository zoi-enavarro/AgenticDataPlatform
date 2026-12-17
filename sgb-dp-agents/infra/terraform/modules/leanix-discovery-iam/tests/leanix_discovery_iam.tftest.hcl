run "default_roles_are_read_only" {
  command = plan

  variables {
    project_id = "ssg-prj-agents-prod"
  }

  assert {
    condition     = google_service_account.leanix_discovery.account_id == "sa-leanix-discovery"
    error_message = "Expected the sa-leanix-discovery account ID"
  }

  assert {
    condition     = length(google_project_iam_member.leanix_discovery) == 2
    error_message = "Expected browser and agentregistry.viewer bindings"
  }
}

run "write_role_fails_validation" {
  command = plan

  variables {
    project_id = "ssg-prj-agents-prod"
    roles      = ["roles/agentregistry.admin"]
  }

  expect_failures = [var.roles]
}
