run "valid_groups_pass" {
  command = plan

  variables {
    project_id = "ssg-prj-agent-apps-prod"
    agent_iam_bindings = [
      {
        agent_name  = "demo_agent"
        owner_group = "grp-sgb-agent-demo-agent"
        user_group  = "grp-sgb-agent-demo-agent-users"
      }
    ]
  }

  assert {
    condition     = length(google_project_iam_member.user_group_viewer) == 1
    error_message = "Expected one viewer binding"
  }
}

run "individual_user_principal_fails_validation" {
  command = plan

  variables {
    project_id = "ssg-prj-agent-apps-prod"
    agent_iam_bindings = [
      {
        agent_name  = "demo_agent"
        owner_group = "grp-sgb-agent-demo-agent"
        user_group  = "someone@sgb-smit.group"
      }
    ]
  }

  expect_failures = [var.agent_iam_bindings]
}
