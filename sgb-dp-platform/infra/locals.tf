# Azure DevOps pipeline OIDC tokens have no "repository" claim. The subject is
# p://<org>/<project>/<pipeline>, so trust is scoped by Azure DevOps *pipeline
# name*. These values must match the pipeline names in Azure DevOps exactly.
locals {
  # When `agents-cli deploy --agent-identity` runs in CI, it calls projects.setIamPolicy on
  # ssg-prj-agents-{dev,prod} to bind the baseline runtime roles to the Reasoning Engine's
  # unique Agent Identity principal (agents-cli 1.9.0 AGENT_IDENTITY_ROLES + cloudtrace.agent).
  # Restricting projectIamAdmin via modifiedGrantsByRole ensures the CI deployer can only
  # grant these 8 roles: the 7 Agent Identity baseline roles plus roles/agentregistry.viewer, which the infra
  # pipeline (sgb-dp-agents-infra) grants to the LeanIX discovery service account (AB#53495, AB#55340, AB#54760).
  agent_identity_iam_admin_condition = {
    title       = "agent_identity_baseline_roles_only"
    description = "Allow granting only the Vertex AI Agent Identity baseline runtime roles (including roles/iap.egressor) and the Agent Registry viewer role (LeanIX discovery)."
    expression  = "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/agentregistry.viewer', 'roles/aiplatform.user', 'roles/browser', 'roles/cloudapiregistry.viewer', 'roles/cloudtrace.agent', 'roles/iap.egressor', 'roles/logging.logWriter', 'roles/monitoring.metricWriter', 'roles/serviceusage.serviceUsageConsumer'])"
  }

  # When the agent delivery pipeline deploys or rolls back a Reasoning Engine with Agent Gateway egress,
  # it binds roles/iap.egressor on the central gateway host project (ssg-prj-agent-apps-prod) to the
  # newly provisioned engine's per-engine principal:// URI (#55648).
  agent_gateway_egressor_iam_admin_condition = {
    title       = "agent_gateway_egressor_role_only"
    description = "Allow granting only roles/iap.egressor on ssg-prj-agent-apps-prod so the agent delivery pipeline can authorize new Reasoning Engine identities on the central Agent Gateways (#55648)."
    expression  = "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/iap.egressor'])"
  }

  # The dev/prod probes read only the engine ID files the agent pipeline writes, never the Terraform state next to
  # them in the same bucket (AB#55099, AB#56677).
  probe_engine_state_read_condition = {
    title       = "agent_engine_state_objects_only"
    description = "Read only gs://ssg-tf-state-agents-prod/agent-engines/ (engine IDs), not the Terraform state (AB#55099)."
    expression  = "resource.name.startsWith('projects/_/buckets/ssg-tf-state-agents-prod/objects/agent-engines/')"
  }

  probe_engine_state_dev_read_condition = {
    title       = "agent_engine_state_dev_objects_only"
    description = "Read only gs://ssg-tf-state-agents-dev/agent-engines/ (engine IDs), not the Terraform state (AB#56677)."
    expression  = "resource.name.startsWith('projects/_/buckets/ssg-tf-state-agents-dev/objects/agent-engines/')"
  }

  # ==========================================================================
  # Central CI/CD Service Accounts in ssg-prj-shared-services (#54711, #55168)
  # ==========================================================================
  shared_services_service_accounts = {
    platform_prod = {
      account_id   = "sa-ado-platform-prod"
      display_name = "ADO Runner SA - Platform Control Plane"
      # Dedicated control-plane runner identity for sgb-dp-platform (#55168).
      # Holds strictly IAM, API activation, Cloud Identity, and network/runner
      # infrastructure roles — zero workload deployment roles.
      pipelines = ["sgb-dp-platform"]
      project_roles = [
        "roles/compute.instanceAdmin.v1",
        "roles/compute.networkAdmin",
        "roles/compute.securityAdmin",
        "roles/iam.serviceAccountAdmin",
        "roles/iam.workloadIdentityPoolAdmin",
        "roles/monitoring.alertPolicyEditor",
        "roles/monitoring.notificationChannelEditor",
        "roles/monitoring.uptimeCheckConfigEditor",
        "roles/resourcemanager.projectIamAdmin",
        "roles/secretmanager.admin",
        "roles/serviceusage.serviceUsageAdmin",
        "roles/storage.admin",
      ]
      external_project_roles = {
        (var.network_hub_project_id) = [
          "roles/compute.networkAdmin",
          "roles/compute.securityAdmin",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/serviceusage.serviceUsageAdmin",
        ]
        (var.host_project_id) = [
          "roles/iam.serviceAccountAdmin",
          "roles/iam.workloadIdentityPoolAdmin",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
        ]
        (var.agents_dev_project_id) = [
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageAdmin",
        ]
        (var.agents_prod_project_id) = [
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageAdmin",
        ]
        (var.data_dev_project_id) = [
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/serviceusage.serviceUsageAdmin",
        ]
        (var.data_prod_project_id) = [
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/serviceusage.serviceUsageAdmin",
        ]
      }
    }
    agents_dev = {
      account_id   = "sa-ado-agents-dev"
      display_name = "ADO Runner SA - Agents Dev"
      # sgb-dp-agents is the delivery pipeline (140); sgb-dp-agents-infra runs pipelines/infra.yml (Terraform).
      pipelines = [
        "sgb-dp-agents",
        "sgb-dp-agents-infra",
      ]
      allow_self_openid_token = true
      project_roles = [
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/agentregistry.editor",
          "roles/aiplatform.user",
          "roles/discoveryengine.admin",
          "roles/networkservices.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        (var.agents_dev_project_id) = [
          # Least-privilege predefined roles for sgb-dp-agents and sgb-dp-agents-infra (#55129).
          # Zero basic roles (roles/editor removed).
          "roles/agentregistry.editor",
          "roles/aiplatform.admin",
          "roles/bigquery.admin",
          "roles/browser",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/logging.viewer",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/run.invoker",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_dev_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_identity_iam_admin_condition
          },
        ]
        (var.host_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_gateway_egressor_iam_admin_condition
          },
        ]
      }
    }
    agents_prod = {
      account_id   = "sa-ado-agents-prod"
      display_name = "ADO Runner SA - Agents Prod"
      # sgb-dp-agents is the delivery pipeline (140); sgb-dp-agents-infra runs pipelines/infra.yml (Terraform).
      pipelines = [
        "sgb-dp-agents",
        "sgb-dp-agents-infra",
      ]
      allow_self_openid_token = true
      project_roles = [
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/agentregistry.editor",
          "roles/aiplatform.user",
          "roles/discoveryengine.admin",
          "roles/networkservices.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        (var.agents_prod_project_id) = [
          # Least-privilege predefined roles for sgb-dp-agents and sgb-dp-agents-infra (#55129).
          # Zero basic roles (roles/editor removed).
          "roles/agentregistry.editor",
          "roles/aiplatform.admin",
          "roles/bigquery.admin",
          "roles/browser",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/logging.viewer",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/run.invoker",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_prod_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_identity_iam_admin_condition
          },
        ]
        (var.host_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_gateway_egressor_iam_admin_condition
          },
        ]
      }
    }
    probe_dev = {
      account_id   = "sa-ado-probe-dev"
      display_name = "ADO Runner SA - Dev Agent and MCP Probe"
      # sgb-dp-agents-probe-dev checks the dev agents and MCP servers (AB#56677). Strict 1-to-1 WIF pipeline trust
      # (PLAT-GOV-002 intentional per ADR-006): isolates dev probe OIDC trust from prod sgb-dp-agents-probe. Read and
      # call only; never deploys or changes anything.
      pipelines = [
        "sgb-dp-agents-probe-dev",
      ]
      allow_self_openid_token = true # ID token for the Cloud Run MCP services
      project_roles = [
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/discoveryengine.viewer", # is the engine listed in the dev Gemini Enterprise app
          "roles/serviceusage.serviceUsageConsumer",
        ]
        (var.agents_dev_project_id) = [
          "roles/aiplatform.user", # reasoningEngines.query; no narrower predefined role has it
          "roles/run.invoker",
          "roles/run.viewer",
          "roles/serviceusage.serviceUsageConsumer",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_dev_project_id) = [
          {
            role      = "roles/storage.objectViewer"
            condition = local.probe_engine_state_dev_read_condition
          },
        ]
      }
    }
    probe_prod = {
      account_id   = "sa-ado-probe-prod"
      display_name = "ADO Runner SA - Prod Agent and MCP Probe"
      # sgb-dp-agents-probe checks the prod agents and MCP servers every hour (AB#55099). Read and call only: it
      # queries each engine without a user token (the agents answer "Authorization required"), checks the Cloud Run
      # Ready status and tools/list of each MCP service, and never deploys or changes anything.
      pipelines = [
        "sgb-dp-agents-probe",
      ]
      allow_self_openid_token = true # ID token for the Cloud Run MCP services
      project_roles = [
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/discoveryengine.viewer", # is the engine listed in the prod Gemini Enterprise app
          "roles/serviceusage.serviceUsageConsumer",
        ]
        (var.agents_prod_project_id) = [
          "roles/aiplatform.user", # reasoningEngines.query; no narrower predefined role has it
          "roles/run.invoker",
          "roles/run.viewer",
          "roles/serviceusage.serviceUsageConsumer",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_prod_project_id) = [
          {
            role      = "roles/storage.objectViewer"
            condition = local.probe_engine_state_read_condition
          },
        ]
      }
    }
    finops_probe = {
      account_id   = "sa-ado-finops-probe"
      display_name = "ADO Runner SA - FinOps Cost Anomaly Probe"
      # sgb-dp-finops-anomaly evaluates daily BigQuery serving.finops_daily_costs (AB#56678). Strict 1-to-1 WIF
      # pipeline trust (PLAT-GOV-002 intentional per ADR-006): read-only BigQuery job execution instead of reusing
      # elevated deployment runners; dataset-level roles/bigquery.dataViewer on serving is granted in
      # sgb-dp-data-modelling. Zero write, deploy, state, or billing-account IAM rights.
      pipelines = [
        "sgb-dp-finops-anomaly",
      ]
      project_roles = [
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.data_dev_project_id) = [
          "roles/bigquery.jobUser",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        (var.data_prod_project_id) = [
          "roles/bigquery.jobUser",
          "roles/serviceusage.serviceUsageConsumer",
        ]
      }
    }
    mcp_dev = {
      account_id   = "sa-ado-mcp-dev"
      display_name = "ADO Runner SA - MCP Dev"
      # sgb-dp-mcp is the delivery pipeline (147); sgb-dp-mcp-infra (151) runs pipelines/infra.yml (Terraform).
      pipelines = [
        "sgb-dp-mcp",
        "sgb-dp-mcp-infra",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/agentregistry.editor",
        ]
        (var.agents_dev_project_id) = [
          # Least-privilege predefined roles for sgb-dp-mcp and sgb-dp-mcp-infra (#55129).
          # Zero basic roles (roles/editor removed).
          "roles/agentregistry.editor",
          "roles/artifactregistry.admin",
          "roles/browser",
          "roles/compute.networkViewer",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
          "roles/vpcaccess.admin",
        ]
      }
    }
    mcp_prod = {
      account_id   = "sa-ado-mcp-prod"
      display_name = "ADO Runner SA - MCP Prod"
      # sgb-dp-mcp is the delivery pipeline (147); sgb-dp-mcp-infra (151) runs pipelines/infra.yml (Terraform).
      pipelines = [
        "sgb-dp-mcp",
        "sgb-dp-mcp-infra",
      ]
      external_project_roles = {
        (var.host_project_id) = [
          "roles/agentregistry.editor",
        ]
        (var.agents_prod_project_id) = [
          # Least-privilege predefined roles for sgb-dp-mcp and sgb-dp-mcp-infra (#55129).
          # Zero basic roles (roles/editor removed).
          "roles/agentregistry.editor",
          "roles/artifactregistry.admin",
          "roles/browser",
          "roles/compute.networkViewer",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
          "roles/vpcaccess.admin",
        ]
      }
    }
    data_dev = {
      account_id   = "sa-ado-data-dev"
      display_name = "ADO Runner SA - Data Dev"
      pipelines = [
        "sgb-dp-data-integrations",
        "sgb-dp-data-modelling",
      ]
      external_project_roles = {
        (var.data_dev_project_id) = [
          "roles/bigquery.admin",
          "roles/editor",
          "roles/iam.serviceAccountAdmin",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/run.admin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        # Required by BigQuery Connection API / Connector Infrastructure when creating or
        # updating the SAP Datasphere saphana connection with PSC Network Attachment na-hub-sap-ew4 (ADR-019).
        (var.network_hub_project_id) = [
          "roles/compute.networkAdmin",
        ]
      }
    }
    data_prod = {
      account_id   = "sa-ado-data-prod"
      display_name = "ADO Runner SA - Data Prod"
      pipelines = [
        "sgb-dp-data-integrations",
        "sgb-dp-data-modelling",
      ]
      external_project_roles = {
        (var.data_prod_project_id) = [
          "roles/bigquery.admin",
          "roles/editor",
          "roles/iam.serviceAccountAdmin",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/run.admin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        # Required by BigQuery Connection API / Connector Infrastructure when creating or
        # updating the SAP Datasphere saphana connection with PSC Network Attachment na-hub-sap-ew4 (ADR-019).
        (var.network_hub_project_id) = [
          "roles/compute.networkAdmin",
        ]
      }
    }
  }

  # ==========================================================================
  # Host Project Service Accounts in ssg-prj-agent-apps-prod
  # sa-ado-agent-apps-prod remains exclusively in ssg-prj-agent-apps-prod.
  # Legacy workload SAs in ssg-prj-agent-apps-prod are retained during Phase 1
  # (var.enable_legacy_host_wif_and_sas = true) and decommissioned in Phase 2.
  # ==========================================================================
  legacy_host_workload_service_accounts = {
    agents_dev = {
      account_id   = "sa-ado-agents-dev"
      display_name = "ADO Runner SA - Agents Dev"
      pipelines = [
        "sgb-dp-agents",
        "sgb-dp-agents-infra",
      ]
      allow_self_openid_token = true
      project_roles = [
        "roles/agentregistry.editor",
        "roles/aiplatform.user",
        "roles/discoveryengine.admin",
        "roles/networkservices.admin",
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.agents_dev_project_id) = [
          "roles/agentregistry.editor",
          "roles/aiplatform.admin",
          "roles/bigquery.admin",
          "roles/browser",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/logging.viewer",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/run.invoker",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_dev_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_identity_iam_admin_condition
          },
        ]
        (var.host_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_gateway_egressor_iam_admin_condition
          },
        ]
      }
    }
    agents_prod = {
      account_id   = "sa-ado-agents-prod"
      display_name = "ADO Runner SA - Agents Prod"
      pipelines = [
        "sgb-dp-agents",
        "sgb-dp-agents-infra",
      ]
      allow_self_openid_token = true
      project_roles = [
        "roles/agentregistry.editor",
        "roles/aiplatform.user",
        "roles/discoveryengine.admin",
        "roles/networkservices.admin",
        "roles/serviceusage.serviceUsageConsumer",
      ]
      external_project_roles = {
        (var.agents_prod_project_id) = [
          "roles/agentregistry.editor",
          "roles/aiplatform.admin",
          "roles/bigquery.admin",
          "roles/browser",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/logging.viewer",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/run.invoker",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
        ]
      }
      external_project_conditional_roles = {
        (var.agents_prod_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_identity_iam_admin_condition
          },
        ]
        (var.host_project_id) = [
          {
            role      = "roles/resourcemanager.projectIamAdmin"
            condition = local.agent_gateway_egressor_iam_admin_condition
          },
        ]
      }
    }
    mcp_dev = {
      account_id   = "sa-ado-mcp-dev"
      display_name = "ADO Runner SA - MCP Dev"
      pipelines = [
        "sgb-dp-mcp",
        "sgb-dp-mcp-infra",
      ]
      project_roles = [
        "roles/agentregistry.editor",
      ]
      external_project_roles = {
        (var.agents_dev_project_id) = [
          "roles/agentregistry.editor",
          "roles/artifactregistry.admin",
          "roles/browser",
          "roles/compute.networkViewer",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
          "roles/vpcaccess.admin",
        ]
      }
    }
    mcp_prod = {
      account_id   = "sa-ado-mcp-prod"
      display_name = "ADO Runner SA - MCP Prod"
      pipelines = [
        "sgb-dp-mcp",
        "sgb-dp-mcp-infra",
      ]
      project_roles = [
        "roles/agentregistry.editor",
      ]
      external_project_roles = {
        (var.agents_prod_project_id) = [
          "roles/agentregistry.editor",
          "roles/artifactregistry.admin",
          "roles/browser",
          "roles/compute.networkViewer",
          "roles/iam.serviceAccountAdmin",
          "roles/iam.serviceAccountUser",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/run.admin",
          "roles/serviceusage.serviceUsageAdmin",
          "roles/storage.admin",
          "roles/vpcaccess.admin",
        ]
      }
    }
    data_dev = {
      account_id   = "sa-ado-data-dev"
      display_name = "ADO Runner SA - Data Dev"
      pipelines = [
        "sgb-dp-data-integrations",
        "sgb-dp-data-modelling",
      ]
      external_project_roles = {
        (var.data_dev_project_id) = [
          "roles/bigquery.admin",
          "roles/editor",
          "roles/iam.serviceAccountAdmin",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/run.admin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        # Required by BigQuery Connection API / Connector Infrastructure when creating or
        # updating the SAP Datasphere saphana connection with PSC Network Attachment na-hub-sap-ew4 (ADR-019).
        (var.network_hub_project_id) = [
          "roles/compute.networkAdmin",
        ]
      }
    }
    data_prod = {
      account_id   = "sa-ado-data-prod"
      display_name = "ADO Runner SA - Data Prod"
      pipelines = [
        "sgb-dp-data-integrations",
        "sgb-dp-data-modelling",
      ]
      external_project_roles = {
        (var.data_prod_project_id) = [
          "roles/bigquery.admin",
          "roles/editor",
          "roles/iam.serviceAccountAdmin",
          "roles/logging.configWriter",
          "roles/monitoring.alertPolicyEditor",
          "roles/monitoring.notificationChannelEditor",
          "roles/monitoring.uptimeCheckConfigEditor",
          "roles/resourcemanager.projectIamAdmin",
          "roles/run.admin",
          "roles/secretmanager.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        # Required by BigQuery Connection API / Connector Infrastructure when creating or
        # updating the SAP Datasphere saphana connection with PSC Network Attachment na-hub-sap-ew4 (ADR-019).
        (var.network_hub_project_id) = [
          "roles/compute.networkAdmin",
        ]
      }
    }
  }

  service_accounts = merge(
    {
      agent_apps_prod = {
        account_id   = "sa-ado-agent-apps-prod"
        display_name = "ADO Runner SA - Agent Apps Prod"
        # Scoped strictly to workload resource management inside ssg-prj-agent-apps-prod (#55168).
        # All cross-project IAM, WIF, and API administration roles are segregated into
        # sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com.
        pipelines = ["sgb-dp-agent-apps"]
        project_roles = [
          "roles/agentregistry.editor",
          "roles/aiplatform.user",
          "roles/discoveryengine.admin",
          "roles/networkservices.admin",
          "roles/serviceusage.serviceUsageConsumer",
        ]
        external_project_roles = {}
      }
      pr_reviewer = {
        account_id   = "sa-ado-pr-reviewer"
        display_name = "ADO Runner SA - Antigravity PR Reviewer"
        # Dedicated least-privilege PR Review Agent identity (#55772 / #55773).
        # Authenticates via WIF across all SGB-DP repositories and holds strictly
        # Vertex AI user/consumer and Artifact Registry reader permissions in europe-west1
        # (zero Gemini Enterprise seats, zero static keys, zero data/infra write roles).
        pipelines = [
          "sgb-dp-platform",
          "sgb-dp-data-integrations",
          "sgb-dp-data-modelling",
          "sgb-dp-agents",
          "sgb-dp-agents-infra",
          "sgb-dp-mcp",
          "sgb-dp-mcp-infra",
          "sgb-dp-pipeline-templates",
        ]
        project_roles = []
        external_project_roles = {
          (var.agents_dev_project_id) = [
            "roles/aiplatform.user",
            "roles/artifactregistry.reader",
            "roles/serviceusage.serviceUsageConsumer",
          ]
          (var.data_dev_project_id) = [
            "roles/artifactregistry.reader",
          ]
        }
      }
    },
    {
      for k, v in local.legacy_host_workload_service_accounts : k => v if var.enable_legacy_host_wif_and_sas
    }
  )
}

