# ============================================================================
# Central Shared-Services WIF & Service Account Outputs (#54711, #55168)
# ============================================================================

output "shared_services_project_number" {
  value       = data.google_project.shared_services.number
  description = "Numeric GCP project number for ssg-prj-shared-services (243605214768)"
}

output "shared_services_wif_provider_name" {
  value       = google_iam_workload_identity_pool_provider.shared_services_azure_devops.name
  description = "Central GCP_WIF_PROVIDER value in ssg-prj-shared-services (243605214768) for Azure DevOps variable groups"
}

output "shared_services_service_account_emails" {
  value       = { for name, service_account in module.shared_services_service_accounts : name => service_account.email }
  description = "Central Azure DevOps runner service account emails in ssg-prj-shared-services keyed by workload and environment"
}

output "sa_platform_prod_email" {
  value       = module.shared_services_service_accounts["platform_prod"].email
  description = "Dedicated platform control-plane pipeline service account email in ssg-prj-shared-services (#55168)"
}

output "sa_shared_agents_dev_email" {
  value       = module.shared_services_service_accounts["agents_dev"].email
  description = "Development Agents pipeline service account email in ssg-prj-shared-services"
}

output "sa_shared_agents_prod_email" {
  value       = module.shared_services_service_accounts["agents_prod"].email
  description = "Production Agents pipeline service account email in ssg-prj-shared-services"
}

output "sa_shared_mcp_dev_email" {
  value       = module.shared_services_service_accounts["mcp_dev"].email
  description = "Development MCP pipeline service account email in ssg-prj-shared-services"
}

output "sa_shared_mcp_prod_email" {
  value       = module.shared_services_service_accounts["mcp_prod"].email
  description = "Production MCP pipeline service account email in ssg-prj-shared-services"
}

output "sa_shared_data_dev_email" {
  value       = module.shared_services_service_accounts["data_dev"].email
  description = "Development Data pipelines service account email in ssg-prj-shared-services"
}

output "sa_shared_data_prod_email" {
  value       = module.shared_services_service_accounts["data_prod"].email
  description = "Production Data pipelines service account email in ssg-prj-shared-services"
}

# ============================================================================
# Relocated Self-Hosted Runner VM Outputs (#54712)
# ============================================================================

output "sa_ado_runner_host_email" {
  value       = google_service_account.ado_runner_host.email
  description = "Least-privilege Compute Engine host service account email for vm-ado-runner-shared-01 in ssg-prj-shared-services (#54712)"
}

output "shared_services_runner_vm_name" {
  value       = var.enable_shared_services_runner_vm ? google_compute_instance.ado_runner_shared[0].name : null
  description = "Name of the self-hosted Azure DevOps runner Compute Engine VM in ssg-prj-shared-services (#54712)"
}

# ============================================================================
# Central Network-Hub VPC Outputs (#54713)
# ============================================================================

output "network_hub_project_number" {
  value       = data.google_project.network_hub.number
  description = "Numeric GCP project number for ssg-prj-networking-hub (391212045651)"
}

output "network_hub_vpc_self_link" {
  value       = google_compute_network.network_hub_vpc.self_link
  description = "Self-link of the central hub VPC (vpc-sgb-network-hub) in ssg-prj-networking-hub (#54713)"
}

output "network_hub_transit_subnet_self_link" {
  value       = google_compute_subnetwork.hub_transit_ew1.self_link
  description = "Self-link of the europe-west1 transit subnet (snet-hub-transit-ew1) in ssg-prj-networking-hub (#54713)"
}

# ============================================================================
# Host Project (ssg-prj-agent-apps-prod) & Legacy Phase-1 Outputs
# ============================================================================

output "wif_provider_name" {
  value       = var.enable_legacy_host_wif_and_sas ? google_iam_workload_identity_pool_provider.azure_devops[0].name : google_iam_workload_identity_pool_provider.shared_services_azure_devops.name
  description = "GCP_WIF_PROVIDER value for Azure DevOps variable groups (points to legacy host pool during Phase 1, then shared-services pool in Phase 2)"
}

output "service_account_emails" {
  value       = { for name, service_account in module.service_accounts : name => service_account.email }
  description = "Service account emails hosted in ssg-prj-agent-apps-prod"
}

output "sa_agents_dev_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["agents_dev"].email : module.shared_services_service_accounts["agents_dev"].email
  description = "Development Agents pipeline service account email"
}

output "sa_agents_prod_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["agents_prod"].email : module.shared_services_service_accounts["agents_prod"].email
  description = "Production Agents pipeline service account email"
}

output "sa_agent_apps_prod_email" {
  value       = module.service_accounts["agent_apps_prod"].email
  description = "Production Agent Apps pipeline service account email (exclusively for ssg-prj-agent-apps-prod workloads)"
}

output "sa_mcp_dev_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["mcp_dev"].email : module.shared_services_service_accounts["mcp_dev"].email
  description = "Development MCP pipeline service account email"
}

output "sa_mcp_prod_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["mcp_prod"].email : module.shared_services_service_accounts["mcp_prod"].email
  description = "Production MCP pipeline service account email"
}

output "sa_data_dev_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["data_dev"].email : module.shared_services_service_accounts["data_dev"].email
  description = "Development Data pipelines service account email"
}

output "sa_data_prod_email" {
  value       = var.enable_legacy_host_wif_and_sas ? module.service_accounts["data_prod"].email : module.shared_services_service_accounts["data_prod"].email
  description = "Production Data pipelines service account email"
}

output "gemini_enterprise_user_group_email" {
  value       = module.gemini_enterprise_users_group.group_email
  description = "Cloud Identity Group email granting Gemini Enterprise & Agent Platform access in ssg-prj-agent-apps-prod"
}

output "gemini_enterprise_user_group_id" {
  value       = module.gemini_enterprise_users_group.group_id
  description = "Cloud Identity Group resource ID for Gemini Enterprise users"
}

output "gemini_enterprise_dev_user_group_email" {
  value       = module.gemini_enterprise_dev_users_group.group_email
  description = "Cloud Identity Group email for engineers allowed to use the Gemini Enterprise dev app"
}

output "gemini_enterprise_dev_user_group_id" {
  value       = module.gemini_enterprise_dev_users_group.group_id
  description = "Cloud Identity Group resource ID for Gemini Enterprise dev app users"
}

output "platform_engineers_group_email" {
  value       = module.platform_engineers_group.group_email
  description = "Cloud Identity Group email for SGB Platform Engineers"
}

output "platform_engineers_group_id" {
  value       = module.platform_engineers_group.group_id
  description = "Cloud Identity Group resource ID for SGB Platform Engineers"
}

output "data_engineers_group_email" {
  value       = module.data_engineers_group.group_email
  description = "Cloud Identity Group email for SGB Data Engineers"
}

output "data_engineers_group_id" {
  value       = module.data_engineers_group.group_id
  description = "Cloud Identity Group resource ID for SGB Data Engineers"
}

output "data_internal_readers_group_email" {
  value       = module.data_internal_readers_group.group_email
  description = "Cloud Identity Security Group email for baseline Knowledge Catalog discovery and Internal Data Product access in ssg-prj-data-prod"
}

output "data_internal_readers_group_id" {
  value       = module.data_internal_readers_group.group_id
  description = "Cloud Identity Security Group resource ID for SGB Data Internal Readers"
}

output "data_conf_controlling_group_email" {
  value       = module.data_conf_controlling_group.group_email
  description = "Cloud Identity Security Group email for Confidential Sales and Controlling Data Product access (members managed by Knowledge Catalog Governance Workflows)"
}

output "data_conf_controlling_group_id" {
  value       = module.data_conf_controlling_group.group_id
  description = "Cloud Identity Security Group resource ID for SGB Data Confidential Controlling Readers"
}

# ============================================================================
# SAP Datasphere Federated Connectivity Outputs (europe-west4 — ADR-019)
# ============================================================================

output "sap_datasphere_nat_static_ip" {
  description = "Static external IPv4 address (/32) in europe-west4 for allowlisting in SAP Datasphere"
  value       = google_compute_address.hub_sap_nat_ip_ew4.address
}

output "sap_datasphere_network_attachment_id" {
  description = "Canonical Network Attachment URI in ssg-prj-networking-hub (europe-west4) for BigQuery EU saphana connections"
  value       = "projects/${var.network_hub_project_id}/regions/${var.sap_datasphere_region}/networkAttachments/${google_compute_network_attachment.hub_sap_ew4.name}"
}

output "sap_datasphere_subnet_self_link" {
  description = "Self-link of the dedicated SAP Datasphere egress subnet snet-hub-sap-ew4"
  value       = google_compute_subnetwork.hub_sap_ew4.self_link
}

# ============================================================================
# Shared Cloud Monitoring Notification Channels & Webhook Conventions (#56675)
# ============================================================================

output "monitoring_email_notification_channels" {
  description = "Cloud Monitoring email notification channel resource names for Platform and Data Engineers"
  value = {
    platform = { for k, ch in google_monitoring_notification_channel.platform_email : k => ch.name }
    data     = { for k, ch in google_monitoring_notification_channel.data_email : k => ch.name }
  }
}

output "monitoring_google_chat_notification_channels" {
  description = "Cloud Monitoring Google Chat Space notification channel resource names keyed by platform project"
  value = {
    space = { for k, ch in google_monitoring_notification_channel.platform_google_chat_space : k => ch.name }
  }
}

output "monitoring_notification_channel_conventions" {
  description = "Standardized engineering email groups and EU Secret Manager secret IDs for Platform Alerts (#56675)"
  value = {
    platform_engineers_email          = var.platform_engineers_group_email
    data_engineers_email              = var.data_engineers_group_email
    platform_alerts_webhook_secret_id = google_secret_manager_secret.platform_alerts_webhook_url.secret_id
    pr_reviews_webhook_secret_id      = google_secret_manager_secret.pr_reviews_webhook_url.secret_id
  }
}
