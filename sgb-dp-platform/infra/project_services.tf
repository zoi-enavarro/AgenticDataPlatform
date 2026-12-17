locals {
  foundational_platform_apis = toset([
    "artifactregistry.googleapis.com",
    "cloudidentity.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "compute.googleapis.com",
    "iam.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "servicenetworking.googleapis.com",
  ])
  shared_services_platform_apis = toset([
    "artifactregistry.googleapis.com",
    "cloudidentity.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "compute.googleapis.com",
    "iam.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "secretmanager.googleapis.com",
    "servicenetworking.googleapis.com",
  ])
  agent_platform_apis = toset([
    "agentidentity.googleapis.com",
    "agentidentitycredentials.googleapis.com",
    "agentregistry.googleapis.com",
    "aiplatform.googleapis.com",
    "appoptimize.googleapis.com",
    "cloudapiregistry.googleapis.com",
    "cloudbilling.googleapis.com",
    "iap.googleapis.com",
    "monitoring.googleapis.com",
    "networksecurity.googleapis.com",
    "networkservices.googleapis.com",
    "recommender.googleapis.com",
    "secretmanager.googleapis.com",
  ])
  discoveryengine_sa_roles = toset([
    "roles/agentregistry.viewer",
    "roles/aiplatform.user",
    "roles/cloudapiregistry.viewer",
    "roles/discoveryengine.serviceAgent",
    "roles/iap.egressor",
  ])
  networkservices_sa_registry_roles = toset([
    "roles/agentregistry.viewer",
    "roles/cloudapiregistry.viewer",
  ])
  vertex_ai_dev_service_agents = toset([
    "serviceAccount:service-${data.google_project.agents_dev.number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com",
    "serviceAccount:service-${data.google_project.agents_dev.number}@gcp-sa-aiplatform.iam.gserviceaccount.com",
  ])
  vertex_ai_prod_service_agents = toset([
    "serviceAccount:service-${data.google_project.agents_prod.number}@gcp-sa-aiplatform-re.iam.gserviceaccount.com",
    "serviceAccount:service-${data.google_project.agents_prod.number}@gcp-sa-aiplatform.iam.gserviceaccount.com",
  ])
  vertex_ai_gateway_viewer_service_agents = toset([
    # ssg-prj-agents-dev (203848094741)
    "serviceAccount:service-203848094741@gcp-sa-aiplatform-re.iam.gserviceaccount.com",
    "serviceAccount:service-203848094741@gcp-sa-aiplatform.iam.gserviceaccount.com",
    # ssg-prj-agents-prod (630363036273)
    "serviceAccount:service-630363036273@gcp-sa-aiplatform-re.iam.gserviceaccount.com",
    "serviceAccount:service-630363036273@gcp-sa-aiplatform.iam.gserviceaccount.com",
  ])
}

data "google_project" "host" {
  project_id = var.host_project_id
}

data "google_project" "agents_dev" {
  project_id = var.agents_dev_project_id
}

data "google_project" "agents_prod" {
  project_id = var.agents_prod_project_id
}


data "google_project" "network_hub" {
  project_id = var.network_hub_project_id
}

data "google_project" "shared_services" {
  project_id = var.shared_services_project_id
}

resource "google_project_service" "network_hub_apis" {
  for_each           = local.foundational_platform_apis
  project            = var.network_hub_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "shared_services_apis" {
  for_each           = local.shared_services_platform_apis
  project            = var.shared_services_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "host_iam_api" {
  project            = var.host_project_id
  service            = "iam.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "host_cloudidentity_api" {
  project            = var.host_project_id
  service            = "cloudidentity.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "host_discoveryengine_api" {
  project            = var.host_project_id
  service            = "discoveryengine.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "host_agent_platform_apis" {
  for_each           = local.agent_platform_apis
  project            = var.host_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "agents_dev_apis" {
  for_each           = local.agent_platform_apis
  project            = var.agents_dev_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "agents_prod_apis" {
  for_each           = local.agent_platform_apis
  project            = var.agents_prod_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "data_monitoring_apis" {
  for_each = {
    data_dev  = var.data_dev_project_id
    data_prod = var.data_prod_project_id
  }
  project            = each.value
  service            = "monitoring.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_iam_member" "discoveryengine_sa_agents_dev" {
  for_each = local.discoveryengine_sa_roles
  project  = var.agents_dev_project_id
  role     = each.value
  member   = "serviceAccount:service-${data.google_project.host.number}@gcp-sa-discoveryengine.iam.gserviceaccount.com"

  depends_on = [google_project_service.host_discoveryengine_api]
}

resource "google_project_iam_member" "discoveryengine_sa_agents_prod" {
  for_each = local.discoveryengine_sa_roles
  project  = var.agents_prod_project_id
  role     = each.value
  member   = "serviceAccount:service-${data.google_project.host.number}@gcp-sa-discoveryengine.iam.gserviceaccount.com"

  depends_on = [google_project_service.host_discoveryengine_api]
}

resource "google_project_iam_member" "vertex_ai_sa_host_gateway_viewer" {
  for_each = local.vertex_ai_gateway_viewer_service_agents
  project  = var.host_project_id
  role     = "roles/networkservices.viewer"
  member   = each.value

  depends_on = [
    google_project_service.agents_dev_apis,
    google_project_service.agents_prod_apis,
  ]
}

resource "google_project_iam_member" "discoveryengine_sa_host_iap_egressor" {
  project = var.host_project_id
  role    = "roles/iap.egressor"
  member  = "serviceAccount:service-${data.google_project.host.number}@gcp-sa-discoveryengine.iam.gserviceaccount.com"

  depends_on = [
    google_project_service.host_discoveryengine_api,
    google_project_service.host_agent_platform_apis,
  ]
}

resource "google_project_iam_member" "networkservices_sa_agents_dev_registry" {
  for_each = local.networkservices_sa_registry_roles
  project  = var.agents_dev_project_id
  role     = each.value
  member   = "serviceAccount:service-${data.google_project.host.number}@gcp-sa-agentgateway.iam.gserviceaccount.com"

  depends_on = [
    google_project_service.host_agent_platform_apis,
    google_project_service.agents_dev_apis,
  ]
}

resource "google_project_iam_member" "networkservices_sa_agents_prod_registry" {
  for_each = local.networkservices_sa_registry_roles
  project  = var.agents_prod_project_id
  role     = each.value
  member   = "serviceAccount:service-${data.google_project.host.number}@gcp-sa-agentgateway.iam.gserviceaccount.com"

  depends_on = [
    google_project_service.host_agent_platform_apis,
    google_project_service.agents_prod_apis,
  ]
}

resource "google_project_iam_member" "vertex_ai_sa_host_iap_egressor" {
  for_each = local.vertex_ai_gateway_viewer_service_agents
  project  = var.host_project_id
  role     = "roles/iap.egressor"
  member   = each.value

  depends_on = [
    google_project_service.host_agent_platform_apis,
    google_project_service.agents_dev_apis,
    google_project_service.agents_prod_apis,
  ]
}

resource "google_project_iam_member" "vertex_ai_sa_agents_dev_iap_egressor" {
  for_each = local.vertex_ai_dev_service_agents
  project  = var.agents_dev_project_id
  role     = "roles/iap.egressor"
  member   = each.value

  depends_on = [google_project_service.agents_dev_apis]
}

resource "google_project_iam_member" "vertex_ai_sa_agents_prod_iap_egressor" {
  for_each = local.vertex_ai_prod_service_agents
  project  = var.agents_prod_project_id
  role     = "roles/iap.egressor"
  member   = each.value

  depends_on = [google_project_service.agents_prod_apis]
}


