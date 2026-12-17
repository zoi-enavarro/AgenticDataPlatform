mock_provider "google" {}
mock_provider "google-beta" {}

variables {
  ado_org_name = "4417fe58-9297-445d-83ef-26415d89a263"
}

run "agents_runner_sas_have_conditional_project_iam_admin" {
  command = plan

  assert {
    condition     = length(module.shared_services_service_accounts["agents_dev"].external_conditional_role_bindings) == 2
    error_message = "Expected sa-ado-agents-dev (shared services) to have 2 conditional external project role bindings (workload + gateway host)."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].external_conditional_role_bindings["ssg-prj-agents-dev:roles/resourcemanager.projectIamAdmin:agent_identity_baseline_roles_only"].role == "roles/resourcemanager.projectIamAdmin"
    error_message = "Expected sa-ado-agents-dev (shared services) conditional role to be roles/resourcemanager.projectIamAdmin."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].external_conditional_role_bindings["ssg-prj-agents-dev:roles/resourcemanager.projectIamAdmin:agent_identity_baseline_roles_only"].condition.expression == "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/agentregistry.viewer', 'roles/aiplatform.user', 'roles/browser', 'roles/cloudapiregistry.viewer', 'roles/cloudtrace.agent', 'roles/iap.egressor', 'roles/logging.logWriter', 'roles/monitoring.metricWriter', 'roles/serviceusage.serviceUsageConsumer'])"
    error_message = "Expected sa-ado-agents-dev (shared services) IAM condition expression to restrict modifiedGrantsByRole to the baseline runtime roles."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].external_conditional_role_bindings["ssg-prj-agent-apps-prod:roles/resourcemanager.projectIamAdmin:agent_gateway_egressor_role_only"].role == "roles/resourcemanager.projectIamAdmin" && module.shared_services_service_accounts["agents_dev"].external_conditional_role_bindings["ssg-prj-agent-apps-prod:roles/resourcemanager.projectIamAdmin:agent_gateway_egressor_role_only"].condition.expression == "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/iap.egressor'])"
    error_message = "Expected sa-ado-agents-dev (shared services) to have conditional roles/resourcemanager.projectIamAdmin on ssg-prj-agent-apps-prod restricted to roles/iap.egressor."
  }

  assert {
    condition     = length(module.shared_services_service_accounts["agents_prod"].external_conditional_role_bindings) == 2
    error_message = "Expected sa-ado-agents-prod (shared services) to have 2 conditional external project role bindings (workload + gateway host)."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_prod"].external_conditional_role_bindings["ssg-prj-agents-prod:roles/resourcemanager.projectIamAdmin:agent_identity_baseline_roles_only"].condition.expression == "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/agentregistry.viewer', 'roles/aiplatform.user', 'roles/browser', 'roles/cloudapiregistry.viewer', 'roles/cloudtrace.agent', 'roles/iap.egressor', 'roles/logging.logWriter', 'roles/monitoring.metricWriter', 'roles/serviceusage.serviceUsageConsumer'])"
    error_message = "Expected sa-ado-agents-prod (shared services) IAM condition expression to restrict modifiedGrantsByRole to the baseline runtime roles."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_prod"].external_conditional_role_bindings["ssg-prj-agent-apps-prod:roles/resourcemanager.projectIamAdmin:agent_gateway_egressor_role_only"].role == "roles/resourcemanager.projectIamAdmin" && module.shared_services_service_accounts["agents_prod"].external_conditional_role_bindings["ssg-prj-agent-apps-prod:roles/resourcemanager.projectIamAdmin:agent_gateway_egressor_role_only"].condition.expression == "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/iap.egressor'])"
    error_message = "Expected sa-ado-agents-prod (shared services) to have conditional roles/resourcemanager.projectIamAdmin on ssg-prj-agent-apps-prod restricted to roles/iap.egressor."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].self_openid_token_role == "roles/iam.serviceAccountOpenIdTokenCreator"
    error_message = "Expected sa-ado-agents-dev (shared services) to have self serviceAccountOpenIdTokenCreator enabled for live Cloud Run MCP evaluation."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_prod"].self_openid_token_role == "roles/iam.serviceAccountOpenIdTokenCreator"
    error_message = "Expected sa-ado-agents-prod (shared services) to have self serviceAccountOpenIdTokenCreator enabled for live Cloud Run MCP evaluation."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].external_role_bindings["${var.agents_dev_project_id}:roles/run.invoker"].role == "roles/run.invoker"
    error_message = "Expected sa-ado-agents-dev to have roles/run.invoker on ${var.agents_dev_project_id} in shared services."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_prod"].external_role_bindings["${var.agents_prod_project_id}:roles/run.invoker"].role == "roles/run.invoker"
    error_message = "Expected sa-ado-agents-prod to have roles/run.invoker on ${var.agents_prod_project_id} in shared services."
  }

  assert {
    condition     = module.shared_services_service_accounts["mcp_dev"].self_openid_token_role == null && module.shared_services_service_accounts["data_dev"].self_openid_token_role == null
    error_message = "Expected non-agent runner SAs (mcp_dev, data_dev) to not have self serviceAccountOpenIdTokenCreator enabled."
  }

  assert {
    condition     = contains(module.shared_services_service_accounts["mcp_dev"].pipeline_names, "sgb-dp-mcp") && contains(module.shared_services_service_accounts["mcp_dev"].pipeline_names, "sgb-dp-mcp-infra") && contains(module.shared_services_service_accounts["mcp_prod"].pipeline_names, "sgb-dp-mcp") && contains(module.shared_services_service_accounts["mcp_prod"].pipeline_names, "sgb-dp-mcp-infra")
    error_message = "Expected sa-ado-mcp-dev and sa-ado-mcp-prod to authorize both sgb-dp-mcp and sgb-dp-mcp-infra pipelines via WIF (#55753)."
  }

  assert {
    condition     = length(module.service_accounts) == 2 && contains(keys(module.service_accounts), "agent_apps_prod") && contains(keys(module.service_accounts), "pr_reviewer")
    error_message = "Expected legacy host project runner SAs in ssg-prj-agent-apps-prod to be decommissioned in Phase 2, leaving only sa-ado-agent-apps-prod and sa-ado-pr-reviewer (#54711, #55773)."
  }

  assert {
    condition     = length(google_iam_workload_identity_pool.ado_pool) == 0 && length(google_iam_workload_identity_pool_provider.azure_devops) == 0
    error_message = "Expected legacy host WIF pool (ado-pool) and provider in ssg-prj-agent-apps-prod to be decommissioned in Phase 2 (#54711)."
  }
}

run "agent_platform_apis_and_gateway_viewer_iam" {
  command = plan

  assert {
    condition     = google_project_service.agents_prod_apis["agentidentity.googleapis.com"].project == "ssg-prj-agents-prod"
    error_message = "Expected agentidentity.googleapis.com to be enabled on ssg-prj-agents-prod."
  }

  assert {
    condition     = google_project_service.agents_prod_apis["agentidentitycredentials.googleapis.com"].project == "ssg-prj-agents-prod"
    error_message = "Expected agentidentitycredentials.googleapis.com to be enabled on ssg-prj-agents-prod."
  }

  assert {
    condition     = google_project_service.agents_prod_apis["cloudapiregistry.googleapis.com"].project == "ssg-prj-agents-prod"
    error_message = "Expected cloudapiregistry.googleapis.com to be enabled on ssg-prj-agents-prod."
  }

  assert {
    condition     = endswith(google_project_iam_member.networkservices_sa_agents_dev_registry["roles/agentregistry.viewer"].member, "@gcp-sa-agentgateway.iam.gserviceaccount.com") && endswith(google_project_iam_member.networkservices_sa_agents_prod_registry["roles/agentregistry.viewer"].member, "@gcp-sa-agentgateway.iam.gserviceaccount.com")
    error_message = "Expected cross-project Agent Registry viewer IAM bindings to target the Agent Gateway service agent (@gcp-sa-agentgateway.iam.gserviceaccount.com)."
  }

  assert {
    condition     = google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-630363036273@gcp-sa-aiplatform-re.iam.gserviceaccount.com"].project == "ssg-prj-agent-apps-prod" && google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-630363036273@gcp-sa-aiplatform-re.iam.gserviceaccount.com"].role == "roles/networkservices.viewer"
    error_message = "Expected prod Reasoning Engine service agent (service-630363036273@gcp-sa-aiplatform-re) to have roles/networkservices.viewer on ssg-prj-agent-apps-prod."
  }

  assert {
    condition     = google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-630363036273@gcp-sa-aiplatform.iam.gserviceaccount.com"].project == "ssg-prj-agent-apps-prod" && google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-630363036273@gcp-sa-aiplatform.iam.gserviceaccount.com"].role == "roles/networkservices.viewer"
    error_message = "Expected prod Vertex AI service agent (service-630363036273@gcp-sa-aiplatform) to have roles/networkservices.viewer on ssg-prj-agent-apps-prod."
  }

  assert {
    condition     = google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-203848094741@gcp-sa-aiplatform-re.iam.gserviceaccount.com"].project == "ssg-prj-agent-apps-prod" && google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-203848094741@gcp-sa-aiplatform-re.iam.gserviceaccount.com"].role == "roles/networkservices.viewer"
    error_message = "Expected dev Reasoning Engine service agent (service-203848094741@gcp-sa-aiplatform-re) to have roles/networkservices.viewer on ssg-prj-agent-apps-prod."
  }

  assert {
    condition     = google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-203848094741@gcp-sa-aiplatform.iam.gserviceaccount.com"].project == "ssg-prj-agent-apps-prod" && google_project_iam_member.vertex_ai_sa_host_gateway_viewer["serviceAccount:service-203848094741@gcp-sa-aiplatform.iam.gserviceaccount.com"].role == "roles/networkservices.viewer"
    error_message = "Expected dev Vertex AI service agent (service-203848094741@gcp-sa-aiplatform) to have roles/networkservices.viewer on ssg-prj-agent-apps-prod."
  }
}

run "control_plane_and_workload_sa_privilege_segregation" {
  command = plan

  assert {
    condition     = length(module.service_accounts["agent_apps_prod"].external_role_bindings) == 0
    error_message = "Expected sa-ado-agent-apps-prod to have zero cross-project IAM role bindings (#55168)."
  }

  assert {
    condition     = !contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/resourcemanager.projectIamAdmin") && !contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/iam.workloadIdentityPoolAdmin") && !contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/iam.serviceAccountAdmin") && !contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/serviceusage.serviceUsageAdmin")
    error_message = "Expected sa-ado-agent-apps-prod to hold zero IAM, WIF, or API administration roles on ssg-prj-agent-apps-prod (#55168)."
  }

  assert {
    condition     = contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/discoveryengine.admin") && contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/aiplatform.user") && contains(module.service_accounts["agent_apps_prod"].project_roles, "roles/agentregistry.editor")
    error_message = "Expected sa-ado-agent-apps-prod to hold only workload deployment roles on ssg-prj-agent-apps-prod (#55168)."
  }

  assert {
    condition     = !contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/editor") && !contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/discoveryengine.admin") && !contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/aiplatform.admin") && !contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/bigquery.admin") && !contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/run.admin")
    error_message = "Expected sa-ado-platform-prod to hold zero workload deployment roles (#55168)."
  }

  assert {
    condition     = !contains(keys(module.shared_services_service_accounts["agents_dev"].external_role_bindings), "ssg-prj-agents-dev:roles/editor") && !contains(keys(module.shared_services_service_accounts["agents_prod"].external_role_bindings), "ssg-prj-agents-prod:roles/editor") && !contains(keys(module.shared_services_service_accounts["mcp_dev"].external_role_bindings), "ssg-prj-agents-dev:roles/editor") && !contains(keys(module.shared_services_service_accounts["mcp_prod"].external_role_bindings), "ssg-prj-agents-prod:roles/editor")
    error_message = "Expected sa-ado-agents-{dev,prod} and sa-ado-mcp-{dev,prod} to hold zero basic roles/editor bindings on agent workload projects (#55129)."
  }

  assert {
    condition     = module.shared_services_service_accounts["agents_dev"].external_role_bindings["ssg-prj-agents-dev:roles/aiplatform.admin"].role == "roles/aiplatform.admin" && module.shared_services_service_accounts["agents_dev"].external_role_bindings["ssg-prj-agents-dev:roles/storage.admin"].role == "roles/storage.admin" && module.shared_services_service_accounts["agents_dev"].external_role_bindings["ssg-prj-agents-dev:roles/iam.serviceAccountAdmin"].role == "roles/iam.serviceAccountAdmin" && module.shared_services_service_accounts["agents_dev"].external_role_bindings["ssg-prj-agents-dev:roles/iam.serviceAccountUser"].role == "roles/iam.serviceAccountUser" && module.shared_services_service_accounts["agents_dev"].external_role_bindings["ssg-prj-agents-dev:roles/serviceusage.serviceUsageAdmin"].role == "roles/serviceusage.serviceUsageAdmin" && module.shared_services_service_accounts["agents_prod"].external_role_bindings["ssg-prj-agents-prod:roles/aiplatform.admin"].role == "roles/aiplatform.admin" && module.shared_services_service_accounts["agents_prod"].external_role_bindings["ssg-prj-agents-prod:roles/storage.admin"].role == "roles/storage.admin" && module.shared_services_service_accounts["agents_prod"].external_role_bindings["ssg-prj-agents-prod:roles/serviceusage.serviceUsageAdmin"].role == "roles/serviceusage.serviceUsageAdmin"
    error_message = "Expected sa-ado-agents-{dev,prod} to hold least-privilege predefined roles (aiplatform.admin, storage.admin, iam.serviceAccountAdmin, iam.serviceAccountUser, serviceusage.serviceUsageAdmin) on ssg-prj-agents-{dev,prod} (#55129)."
  }

  assert {
    condition     = module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/run.admin"].role == "roles/run.admin" && module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/artifactregistry.admin"].role == "roles/artifactregistry.admin" && module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/storage.admin"].role == "roles/storage.admin" && module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/iam.serviceAccountAdmin"].role == "roles/iam.serviceAccountAdmin" && module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/iam.serviceAccountUser"].role == "roles/iam.serviceAccountUser" && module.shared_services_service_accounts["mcp_dev"].external_role_bindings["ssg-prj-agents-dev:roles/serviceusage.serviceUsageAdmin"].role == "roles/serviceusage.serviceUsageAdmin" && module.shared_services_service_accounts["mcp_prod"].external_role_bindings["ssg-prj-agents-prod:roles/run.admin"].role == "roles/run.admin" && module.shared_services_service_accounts["mcp_prod"].external_role_bindings["ssg-prj-agents-prod:roles/artifactregistry.admin"].role == "roles/artifactregistry.admin" && module.shared_services_service_accounts["mcp_prod"].external_role_bindings["ssg-prj-agents-prod:roles/storage.admin"].role == "roles/storage.admin"
    error_message = "Expected sa-ado-mcp-{dev,prod} to hold least-privilege predefined roles (run.admin, artifactregistry.admin, storage.admin, iam.serviceAccountAdmin, iam.serviceAccountUser, serviceusage.serviceUsageAdmin) on ssg-prj-agents-{dev,prod} (#55129)."
  }
}

run "cost_visibility_apis_and_platform_engineers_group_iam" {
  command = plan

  assert {
    condition     = google_project_service.host_agent_platform_apis["appoptimize.googleapis.com"].project == "ssg-prj-agent-apps-prod" && google_project_service.host_agent_platform_apis["appoptimize.googleapis.com"].disable_on_destroy == false && google_project_service.agents_dev_apis["appoptimize.googleapis.com"].project == "ssg-prj-agents-dev" && google_project_service.agents_dev_apis["appoptimize.googleapis.com"].disable_on_destroy == false && google_project_service.agents_prod_apis["appoptimize.googleapis.com"].project == "ssg-prj-agents-prod" && google_project_service.agents_prod_apis["appoptimize.googleapis.com"].disable_on_destroy == false
    error_message = "Expected appoptimize.googleapis.com to be enabled with disable_on_destroy = false on host, agents-dev, and agents-prod (#55569)."
  }

  assert {
    condition     = google_project_service.host_agent_platform_apis["cloudbilling.googleapis.com"].project == "ssg-prj-agent-apps-prod" && google_project_service.agents_dev_apis["cloudbilling.googleapis.com"].project == "ssg-prj-agents-dev" && google_project_service.agents_prod_apis["cloudbilling.googleapis.com"].project == "ssg-prj-agents-prod"
    error_message = "Expected cloudbilling.googleapis.com to be enabled on host, agents-dev, and agents-prod (#55569)."
  }

  assert {
    condition     = google_project_service.host_agent_platform_apis["recommender.googleapis.com"].project == "ssg-prj-agent-apps-prod" && google_project_service.agents_dev_apis["recommender.googleapis.com"].project == "ssg-prj-agents-dev" && google_project_service.agents_prod_apis["recommender.googleapis.com"].project == "ssg-prj-agents-prod"
    error_message = "Expected recommender.googleapis.com to be enabled on host, agents-dev, and agents-prod (#55569)."
  }

  assert {
    condition     = contains(module.platform_engineers_group.project_roles, "roles/appoptimize.viewer") && contains(module.platform_engineers_group.project_roles, "roles/cloudhub.operator") && contains(module.platform_engineers_group.project_roles, "roles/recommender.viewer") && contains(module.platform_engineers_group.project_roles, "roles/run.viewer") && !contains(module.platform_engineers_group.project_roles, "roles/viewer")
    error_message = "Expected grp-sgb-platform-engineers to hold predefined cost and observability viewer roles on host without basic roles (#55569)."
  }

  assert {
    condition     = module.platform_engineers_group.external_project_roles["ssg-prj-agents-dev:roles/appoptimize.viewer"].project == "ssg-prj-agents-dev" && module.platform_engineers_group.external_project_roles["ssg-prj-agents-dev:roles/cloudhub.operator"].role == "roles/cloudhub.operator" && module.platform_engineers_group.external_project_roles["ssg-prj-agents-prod:roles/appoptimize.viewer"].project == "ssg-prj-agents-prod" && module.platform_engineers_group.external_project_roles["ssg-prj-agents-prod:roles/cloudhub.operator"].role == "roles/cloudhub.operator"
    error_message = "Expected grp-sgb-platform-engineers cost and observability roles to propagate to ssg-prj-agents-dev and ssg-prj-agents-prod (#55569)."
  }
}

run "shared_services_runner_vm_and_secret_manager_configuration" {
  command = plan

  assert {
    condition     = contains(module.shared_services_service_accounts["platform_prod"].project_roles, "roles/secretmanager.admin")
    error_message = "Expected sa-ado-platform-prod to hold roles/secretmanager.admin on ssg-prj-shared-services (#54712)."
  }

  assert {
    condition     = google_secret_manager_secret.ado_runner_pat.replication[0].user_managed[0].replicas[0].location == "europe-west1"
    error_message = "Expected ado_runner_pat Secret Manager replication to be user_managed and pinned to europe-west1 (#54712)."
  }

  assert {
    condition     = google_secret_manager_secret_iam_member.ado_runner_host_secret_accessor.role == "roles/secretmanager.secretAccessor" && google_secret_manager_secret_iam_member.ado_runner_host_secret_accessor.secret_id == "ado-agent-pat" && google_service_account.ado_runner_host.account_id == "sa-ado-runner-host"
    error_message = "Expected sa-ado-runner-host to hold roles/secretmanager.secretAccessor on ado-agent-pat (#54712)."
  }

  assert {
    condition     = google_compute_instance.ado_runner_shared[0].labels["team"] == "data-platform" && google_compute_instance.ado_runner_shared[0].labels["cost_center"] == "sgb-dp" && google_compute_instance.ado_runner_shared[0].labels["workstream"] == "ws3"
    error_message = "Expected ado_runner_shared VM labels to conform to canonical FinOps taxonomy (#54712)."
  }

  assert {
    condition     = google_secret_manager_secret.ado_runner_pat.labels["team"] == "data-platform" && google_secret_manager_secret.ado_runner_pat.labels["cost_center"] == "sgb-dp" && google_secret_manager_secret.ado_runner_pat.labels["workstream"] == "ws3"
    error_message = "Expected ado_runner_pat secret labels to conform to canonical FinOps taxonomy (#54712)."
  }

  assert {
    condition     = contains(keys(google_project_service.shared_services_apis), "secretmanager.googleapis.com") && !contains(keys(google_project_service.network_hub_apis), "secretmanager.googleapis.com")
    error_message = "Expected secretmanager.googleapis.com to be enabled on shared_services but not on network_hub (#54712)."
  }

  assert {
    condition     = google_service_account_iam_member.ado_platform_runner_sa_user.role == "roles/iam.serviceAccountUser"
    error_message = "Expected sa-ado-platform-prod to hold roles/iam.serviceAccountUser on sa-ado-runner-host (#54712)."
  }

  assert {
    condition     = google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.project == "ssg-prj-agent-apps-prod" && google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.secret_id == "ge-oauth-client" && google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.role == "roles/secretmanager.secretAccessor" && length(google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.members) == 2 && contains(google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.members, "serviceAccount:sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com") && contains(google_secret_manager_secret_iam_binding.ge_oauth_client_accessor.members, "serviceAccount:sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com")
    error_message = "Expected ge-oauth-client in ssg-prj-agent-apps-prod to bind roles/secretmanager.secretAccessor exclusively to sa-ado-agents-dev and sa-ado-agents-prod in ssg-prj-shared-services (#55648)."
  }

  assert {
    condition     = google_secret_manager_secret_iam_binding.feedback_salt_dev_accessor.project == "ssg-prj-agents-dev" && google_secret_manager_secret_iam_binding.feedback_salt_dev_accessor.secret_id == "sgb-agent-feedback-salt" && google_secret_manager_secret_iam_binding.feedback_salt_dev_accessor.role == "roles/secretmanager.secretAccessor" && google_secret_manager_secret_iam_binding.feedback_salt_dev_accessor.members == toset(["serviceAccount:sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com"])
    error_message = "Expected sgb-agent-feedback-salt in ssg-prj-agents-dev to bind roles/secretmanager.secretAccessor exclusively to sa-ado-agents-dev@ssg-prj-shared-services.iam.gserviceaccount.com (#55648)."
  }

  assert {
    condition     = google_secret_manager_secret_iam_binding.feedback_salt_prod_accessor.project == "ssg-prj-agents-prod" && google_secret_manager_secret_iam_binding.feedback_salt_prod_accessor.secret_id == "sgb-agent-feedback-salt" && google_secret_manager_secret_iam_binding.feedback_salt_prod_accessor.role == "roles/secretmanager.secretAccessor" && google_secret_manager_secret_iam_binding.feedback_salt_prod_accessor.members == toset(["serviceAccount:sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com"])
    error_message = "Expected sgb-agent-feedback-salt in ssg-prj-agents-prod to bind roles/secretmanager.secretAccessor exclusively to sa-ado-agents-prod@ssg-prj-shared-services.iam.gserviceaccount.com (#55648)."
  }

  assert {
    condition     = module.shared_services_service_accounts["platform_prod"].external_role_bindings["ssg-prj-agent-apps-prod:roles/secretmanager.admin"].role == "roles/secretmanager.admin" && module.shared_services_service_accounts["platform_prod"].external_role_bindings["ssg-prj-agents-dev:roles/secretmanager.admin"].role == "roles/secretmanager.admin" && module.shared_services_service_accounts["platform_prod"].external_role_bindings["ssg-prj-agents-prod:roles/secretmanager.admin"].role == "roles/secretmanager.admin"
    error_message = "Expected sa-ado-platform-prod to hold roles/secretmanager.admin on host, agents-dev, and agents-prod to manage Secret Manager IAM policies (#55648)."
  }
}

run "pr_reviewer_least_privilege_wif_and_vertex_iam" {
  command = plan

  assert {
    condition     = local.service_accounts["pr_reviewer"].account_id == "sa-ado-pr-reviewer" && local.service_accounts["pr_reviewer"].display_name == "ADO Runner SA - Antigravity PR Reviewer"
    error_message = "Expected pr_reviewer in local.service_accounts to define account_id sa-ado-pr-reviewer (#55773)."
  }

  assert {
    condition     = contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-platform") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-data-integrations") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-data-modelling") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-agents") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-agents-infra") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-mcp") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-mcp-infra") && contains(module.service_accounts["pr_reviewer"].pipeline_names, "sgb-dp-pipeline-templates")
    error_message = "Expected sa-ado-pr-reviewer to bind WIF across all SGB-DP repositories (#55773)."
  }

  assert {
    condition     = length(module.service_accounts["pr_reviewer"].project_roles) == 0 && length(module.service_accounts["pr_reviewer"].external_role_bindings) == 4
    error_message = "Expected sa-ado-pr-reviewer to hold zero host project roles and exactly 4 external project role bindings (#55773)."
  }

  assert {
    condition     = module.service_accounts["pr_reviewer"].external_role_bindings["ssg-prj-agents-dev:roles/aiplatform.user"].role == "roles/aiplatform.user" && module.service_accounts["pr_reviewer"].external_role_bindings["ssg-prj-agents-dev:roles/serviceusage.serviceUsageConsumer"].role == "roles/serviceusage.serviceUsageConsumer" && module.service_accounts["pr_reviewer"].external_role_bindings["ssg-prj-agents-dev:roles/artifactregistry.reader"].role == "roles/artifactregistry.reader" && module.service_accounts["pr_reviewer"].external_role_bindings["ssg-prj-data-dev:roles/artifactregistry.reader"].role == "roles/artifactregistry.reader"
    error_message = "Expected sa-ado-pr-reviewer to hold strictly aiplatform.user, serviceusage.serviceUsageConsumer, and artifactregistry.reader on ssg-prj-agents-dev and artifactregistry.reader on ssg-prj-data-dev (#55773)."
  }
}


run "probe_prod_is_read_only_and_state_read_is_limited_to_agent_engines" {
  command = plan

  assert {
    condition     = module.shared_services_service_accounts["probe_prod"].pipeline_names == toset(["sgb-dp-agents-probe"])
    error_message = "Expected sa-ado-probe-prod to authorize only the sgb-dp-agents-probe pipeline via WIF (AB#55099)."
  }

  assert {
    condition     = module.shared_services_service_accounts["probe_prod"].project_roles == toset(["roles/serviceusage.serviceUsageConsumer"]) && module.shared_services_service_accounts["probe_prod"].self_openid_token_role == "roles/iam.serviceAccountOpenIdTokenCreator"
    error_message = "Expected sa-ado-probe-prod to hold only serviceUsageConsumer on ssg-prj-shared-services plus the self OpenID token role for the Cloud Run MCP services (AB#55099)."
  }

  assert {
    condition     = toset(keys(module.shared_services_service_accounts["probe_prod"].external_role_bindings)) == toset(["${var.host_project_id}:roles/discoveryengine.viewer", "${var.host_project_id}:roles/serviceusage.serviceUsageConsumer", "${var.agents_prod_project_id}:roles/aiplatform.user", "${var.agents_prod_project_id}:roles/run.invoker", "${var.agents_prod_project_id}:roles/run.viewer", "${var.agents_prod_project_id}:roles/serviceusage.serviceUsageConsumer"])
    error_message = "Expected sa-ado-probe-prod to hold only read and call roles on the host project and the prod agents project, with no deploy, admin or editor role (AB#55099)."
  }

  assert {
    condition     = toset(keys(module.shared_services_service_accounts["probe_prod"].external_conditional_role_bindings)) == toset(["${var.agents_prod_project_id}:roles/storage.objectViewer:agent_engine_state_objects_only"])
    error_message = "Expected sa-ado-probe-prod to hold exactly one conditional binding, roles/storage.objectViewer on the prod agents project (AB#55099)."
  }

  assert {
    condition     = module.shared_services_service_accounts["probe_prod"].external_conditional_role_bindings["${var.agents_prod_project_id}:roles/storage.objectViewer:agent_engine_state_objects_only"].condition.expression == "resource.name.startsWith('projects/_/buckets/ssg-tf-state-agents-prod/objects/agent-engines/')"
    error_message = "Expected the sa-ado-probe-prod bucket read to be limited to objects under agent-engines/ of ssg-tf-state-agents-prod, never the Terraform state (AB#55099)."
  }
}

run "probe_dev_is_read_only_and_state_read_is_limited_to_agent_engines" {
  command = plan

  assert {
    condition     = module.shared_services_service_accounts["probe_dev"].pipeline_names == toset(["sgb-dp-agents-probe-dev"])
    error_message = "Expected sa-ado-probe-dev to authorize strictly the dedicated sgb-dp-agents-probe-dev pipeline via WIF (AB#56677)."
  }

  assert {
    condition     = module.shared_services_service_accounts["probe_dev"].project_roles == toset(["roles/serviceusage.serviceUsageConsumer"]) && module.shared_services_service_accounts["probe_dev"].self_openid_token_role == "roles/iam.serviceAccountOpenIdTokenCreator"
    error_message = "Expected sa-ado-probe-dev to hold only serviceUsageConsumer on ssg-prj-shared-services plus the self OpenID token role for the Cloud Run MCP services (AB#56677)."
  }

  assert {
    condition     = toset(keys(module.shared_services_service_accounts["probe_dev"].external_role_bindings)) == toset(["${var.host_project_id}:roles/discoveryengine.viewer", "${var.host_project_id}:roles/serviceusage.serviceUsageConsumer", "${var.agents_dev_project_id}:roles/aiplatform.user", "${var.agents_dev_project_id}:roles/run.invoker", "${var.agents_dev_project_id}:roles/run.viewer", "${var.agents_dev_project_id}:roles/serviceusage.serviceUsageConsumer"])
    error_message = "Expected sa-ado-probe-dev to hold only read and call roles on the host project and the dev agents project, with no deploy, admin or editor role (AB#56677)."
  }

  assert {
    condition     = toset(keys(module.shared_services_service_accounts["probe_dev"].external_conditional_role_bindings)) == toset(["${var.agents_dev_project_id}:roles/storage.objectViewer:agent_engine_state_dev_objects_only"])
    error_message = "Expected sa-ado-probe-dev to hold exactly one conditional binding, roles/storage.objectViewer on the dev agents project (AB#56677)."
  }

  assert {
    condition     = module.shared_services_service_accounts["probe_dev"].external_conditional_role_bindings["${var.agents_dev_project_id}:roles/storage.objectViewer:agent_engine_state_dev_objects_only"].condition.expression == "resource.name.startsWith('projects/_/buckets/ssg-tf-state-agents-dev/objects/agent-engines/')"
    error_message = "Expected the sa-ado-probe-dev bucket read to be limited to objects under agent-engines/ of ssg-tf-state-agents-dev, never the Terraform state (AB#56677)."
  }
}

run "finops_probe_is_read_only_bigquery_job_user" {
  command = plan

  assert {
    condition     = local.shared_services_service_accounts["finops_probe"].account_id == "sa-ado-finops-probe" && module.shared_services_service_accounts["finops_probe"].pipeline_names == toset(["sgb-dp-finops-anomaly"])
    error_message = "Expected sa-ado-finops-probe to authorize only the sgb-dp-finops-anomaly pipeline via WIF (AB#56678)."
  }

  assert {
    condition     = module.shared_services_service_accounts["finops_probe"].project_roles == toset(["roles/serviceusage.serviceUsageConsumer"]) && module.shared_services_service_accounts["finops_probe"].self_openid_token_role == null && length(module.shared_services_service_accounts["finops_probe"].external_conditional_role_bindings) == 0
    error_message = "Expected sa-ado-finops-probe to hold only serviceUsageConsumer on ssg-prj-shared-services and zero conditional or OpenID token bindings (AB#56678)."
  }

  assert {
    condition     = toset(keys(module.shared_services_service_accounts["finops_probe"].external_role_bindings)) == toset(["${var.data_dev_project_id}:roles/bigquery.jobUser", "${var.data_dev_project_id}:roles/serviceusage.serviceUsageConsumer", "${var.data_prod_project_id}:roles/bigquery.jobUser", "${var.data_prod_project_id}:roles/serviceusage.serviceUsageConsumer"])
    error_message = "Expected sa-ado-finops-probe to hold strictly bigquery.jobUser and serviceusage.serviceUsageConsumer on ssg-prj-data-dev and ssg-prj-data-prod, with dataset dataViewer scoped exclusively to serving in sgb-dp-data-modelling (AB#56678)."
  }
}

run "gemini_enterprise_users_group_roles_are_restricted_and_scoped" {
  command = plan

  assert {
    condition     = module.gemini_enterprise_users_group.project_roles == toset(["roles/discoveryengine.agentspaceRestrictedUser", "roles/aiplatform.user"])
    error_message = "Expected the Gemini Enterprise users group to hold only agentspaceRestrictedUser and aiplatform.user at project level (agentspaceUser is granted per engine, AB#56274); roles/discoveryengine.agentUser is granted per listing to named users (ADR-014)."
  }
}

run "project_level_agent_user_is_rejected" {
  command = plan

  variables {
    gemini_enterprise_user_roles = ["roles/discoveryengine.agentspaceRestrictedUser", "roles/discoveryengine.agentUser"]
  }

  expect_failures = [var.gemini_enterprise_user_roles]
}

run "project_level_agentspace_user_is_rejected" {
  command = plan

  variables {
    gemini_enterprise_user_roles = ["roles/discoveryengine.agentspaceRestrictedUser", "roles/discoveryengine.agentspaceUser"]
  }

  expect_failures = [var.gemini_enterprise_user_roles]
}

run "gemini_enterprise_dev_users_group_roles_are_restricted_and_scoped" {
  command = plan

  assert {
    condition     = module.gemini_enterprise_dev_users_group.project_roles == toset(["roles/discoveryengine.agentspaceRestrictedUser", "roles/aiplatform.user"])
    error_message = "Expected the dev users group to hold only agentspaceRestrictedUser and aiplatform.user at project level; agentspaceUser on the dev engine is granted per engine (AB#54784)."
  }

  assert {
    condition     = toset(keys(module.gemini_enterprise_dev_users_group.external_project_roles)) == toset(["${var.agents_dev_project_id}:roles/aiplatform.user", "${var.agents_dev_project_id}:roles/serviceusage.serviceUsageConsumer"])
    error_message = "Expected the dev users group to hold workload roles only on the dev agents project (ADR-009, ADR-016)."
  }
}

run "dev_group_project_level_agent_user_is_rejected" {
  command = plan

  variables {
    gemini_enterprise_dev_user_roles = ["roles/discoveryengine.agentspaceRestrictedUser", "roles/discoveryengine.agentUser"]
  }

  expect_failures = [var.gemini_enterprise_dev_user_roles]
}

run "dev_group_project_level_agentspace_user_is_rejected" {
  command = plan

  variables {
    gemini_enterprise_dev_user_roles = ["roles/discoveryengine.agentspaceUser", "roles/aiplatform.user"]
  }

  expect_failures = [var.gemini_enterprise_dev_user_roles]
}

run "gemini_enterprise_users_group_has_workload_roles_only_on_prod_agents_project" {
  command = plan

  assert {
    condition     = toset(keys(module.gemini_enterprise_users_group.external_project_roles)) == toset(["${var.agents_prod_project_id}:roles/aiplatform.user", "${var.agents_prod_project_id}:roles/serviceusage.serviceUsageConsumer"])
    error_message = "Expected the Gemini Enterprise users group to hold workload roles only on the prod agents project; ssg-prj-agents-dev is covered by the dev users group (ADR-009, AB#56274)."
  }
}

run "cloud_monitoring_apis_runner_iam_and_shared_channels" {
  command = plan

  assert {
    condition = alltrue([
      google_project_service.network_hub_apis["monitoring.googleapis.com"].disable_on_destroy == false,
      google_project_service.shared_services_apis["monitoring.googleapis.com"].disable_on_destroy == false,
      google_project_service.host_agent_platform_apis["monitoring.googleapis.com"].disable_on_destroy == false,
      google_project_service.agents_dev_apis["monitoring.googleapis.com"].disable_on_destroy == false,
      google_project_service.agents_prod_apis["monitoring.googleapis.com"].disable_on_destroy == false,
      google_project_service.data_monitoring_apis["data_dev"].service == "monitoring.googleapis.com" && google_project_service.data_monitoring_apis["data_dev"].disable_on_destroy == false,
      google_project_service.data_monitoring_apis["data_prod"].service == "monitoring.googleapis.com" && google_project_service.data_monitoring_apis["data_prod"].disable_on_destroy == false,
    ])
    error_message = "Expected monitoring.googleapis.com enabled (disable_on_destroy = false) across all 7 platform projects (#56675)."
  }

  assert {
    condition = alltrue(concat(
      [for r in ["roles/monitoring.alertPolicyEditor", "roles/monitoring.notificationChannelEditor", "roles/monitoring.uptimeCheckConfigEditor"] : contains(module.shared_services_service_accounts["platform_prod"].project_roles, r)],
      flatten([for p in [var.network_hub_project_id, var.host_project_id, var.agents_dev_project_id, var.agents_prod_project_id, var.data_dev_project_id, var.data_prod_project_id] :
        [for r in ["roles/monitoring.alertPolicyEditor", "roles/monitoring.notificationChannelEditor", "roles/monitoring.uptimeCheckConfigEditor"] : module.shared_services_service_accounts["platform_prod"].external_role_bindings["${p}:${r}"].role == r]
      ]),
      flatten([for s, p in { agents_dev = var.agents_dev_project_id, agents_prod = var.agents_prod_project_id, mcp_dev = var.agents_dev_project_id, mcp_prod = var.agents_prod_project_id, data_dev = var.data_dev_project_id, data_prod = var.data_prod_project_id } :
        [for r in ["roles/monitoring.alertPolicyEditor", "roles/monitoring.notificationChannelEditor", "roles/monitoring.uptimeCheckConfigEditor"] : module.shared_services_service_accounts[s].external_role_bindings["${p}:${r}"].role == r]
      ]),
      [
        module.shared_services_service_accounts["mcp_dev"].external_role_bindings["${var.agents_dev_project_id}:roles/logging.configWriter"].role == "roles/logging.configWriter",
        module.shared_services_service_accounts["mcp_prod"].external_role_bindings["${var.agents_prod_project_id}:roles/logging.configWriter"].role == "roles/logging.configWriter",
      ]
    ))
    error_message = "Expected runner SAs to hold least-privilege Cloud Monitoring editor roles across target projects (#56675)."
  }

  assert {
    condition = alltrue([
      alltrue([for s in [google_secret_manager_secret.platform_alerts_webhook_url, google_secret_manager_secret.pr_reviews_webhook_url] : s.replication[0].user_managed[0].replicas[0].location == "europe-west1" && s.labels["environment"] == "prod" && s.labels["managed_by"] == "terraform" && s.labels["cost_center"] == "sgb-dp" && s.labels["team"] == "data-platform"]),
      google_secret_manager_secret_iam_binding.platform_alerts_webhook_accessor.members == toset([for id in ["agents-dev", "agents-prod", "mcp-dev", "mcp-prod", "data-dev", "data-prod"] : "serviceAccount:sa-ado-${id}@ssg-prj-shared-services.iam.gserviceaccount.com"]),
      google_secret_manager_secret_iam_binding.pr_reviews_webhook_accessor.members == toset(["serviceAccount:sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com", "serviceAccount:sa-ado-pr-reviewer@ssg-prj-agent-apps-prod.iam.gserviceaccount.com"]),
    ])
    error_message = "Expected EU webhook secrets, FinOps labels, and secretAccessor bindings (#56675)."
  }

  assert {
    condition = alltrue([
      length(google_monitoring_notification_channel.platform_email) == 4 && length(google_monitoring_notification_channel.data_email) == 2,
      google_monitoring_notification_channel.platform_email["agents_dev"].display_name == "[DEV] SGB Platform Engineers (grp-sgb-platform-engineers@sgb-smit.group)" && google_monitoring_notification_channel.platform_email["agents_prod"].display_name == "[PROD] SGB Platform Engineers (grp-sgb-platform-engineers@sgb-smit.group)",
      google_monitoring_notification_channel.data_email["data_dev"].display_name == "[DEV] SGB Data Engineers (grp-sgb-data-engineers@sgb-smit.group)" && google_monitoring_notification_channel.data_email["data_dev"].project == var.data_dev_project_id && google_monitoring_notification_channel.data_email["data_dev"].labels["email_address"] == "grp-sgb-data-engineers@sgb-smit.group" && google_monitoring_notification_channel.data_email["data_dev"].user_labels["team"] == "data-platform",
      google_monitoring_notification_channel.data_email["data_prod"].display_name == "[PROD] SGB Data Engineers (grp-sgb-data-engineers@sgb-smit.group)" && google_monitoring_notification_channel.data_email["data_prod"].project == var.data_prod_project_id && google_monitoring_notification_channel.data_email["data_prod"].user_labels["environment"] == "prod",
      length(google_monitoring_notification_channel.platform_google_chat_space) == 0,
    ])
    error_message = "Expected [DEV]/[PROD] Platform (4) and Data (2) email channels with FinOps labels (#56675)."
  }
}

run "optional_google_chat_notification_channels_activate_cleanly" {
  command = plan

  variables {
    platform_alerts_google_chat_space_id = "AAAATEST123"
  }

  assert {
    condition = alltrue([
      length(google_monitoring_notification_channel.platform_google_chat_space) == 6,
      google_monitoring_notification_channel.platform_google_chat_space["agents_dev"].display_name == "[DEV] SGB Platform Alerts Google Chat Space" && google_monitoring_notification_channel.platform_google_chat_space["agents_dev"].labels["space"] == "spaces/AAAATEST123",
      google_monitoring_notification_channel.platform_google_chat_space["data_prod"].display_name == "[PROD] SGB Platform Alerts Google Chat Space" && google_monitoring_notification_channel.platform_google_chat_space["data_prod"].user_labels["team"] == "data-platform",
    ])
    error_message = "Expected optional Google Chat Space channels across all 6 projects with spaces/ prefix, [DEV]/[PROD], and FinOps labels (#56675)."
  }
}
