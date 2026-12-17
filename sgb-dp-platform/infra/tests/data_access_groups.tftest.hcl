mock_provider "google" {}
mock_provider "google-beta" {}

variables {
  ado_org_name = "4417fe58-9297-445d-83ef-26415d89a263"
}

run "data_access_groups_are_security_groups_with_zero_host_roles" {
  command = plan

  assert {
    condition     = module.data_internal_readers_group.group_email == "grp-sgb-data-internal-readers@sgb-smit.group"
    error_message = "Expected data_internal_readers_group to provision grp-sgb-data-internal-readers@sgb-smit.group."
  }

  assert {
    condition     = module.data_conf_controlling_group.group_email == "grp-sgb-data-conf-controlling@sgb-smit.group"
    error_message = "Expected data_conf_controlling_group to provision grp-sgb-data-conf-controlling@sgb-smit.group."
  }

  assert {
    condition     = length(module.data_internal_readers_group.project_roles) == 0 && length(module.data_conf_controlling_group.project_roles) == 0
    error_message = "Expected data consumer groups to bind zero IAM roles on the host project (data project bindings live in sgb-dp-data-modelling)."
  }

  assert {
    condition     = length(var.data_internal_readers_members) == 0 && length(var.data_conf_controlling_members) == 0
    error_message = "Expected data_internal_readers_members and data_conf_controlling_members to remain empty in Terraform so Knowledge Catalog Governance Workflows manages consumer memberships without drift."
  }
}
