# Agent feedback, completions and Agent Identity IAM (AB#55354, AB#55340). One root for dev and prod: the pipeline
# (pipelines/infra.yml -> sgb-dp-agents-infra) runs this directory with environments/<env>.tfvars. These resources used
# to live in infra/terraform/environments/agents-dev|prod, which no pipeline ever applied.

locals {
  agents_dir = "${path.module}/../agents"
  manifests  = [for f in sort(tolist(fileset(local.agents_dir, "*/agent.yaml"))) : yamldecode(file("${local.agents_dir}/${f}"))]

  # One shared log sink and table; each agent's feedback_readers become its row access policy (module feedback-sink).
  feedback_agents = [
    for m in local.manifests : { agent_name = m.name, readers = tolist(try(m.feedback_readers, [])) }
  ]

  agent_identity_baseline_roles = toset([
    "roles/aiplatform.user",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/cloudtrace.agent",
    "roles/serviceusage.serviceUsageConsumer",
    "roles/iap.egressor",
  ])

  manifest_live_engines = [
    for m in local.manifests : {
      agent_name = m.name
      engine_id  = tostring(m.environments[var.environment].live.engine)
      region     = try(m.environments[var.environment].live.region, var.region)
    }
    if try(tostring(m.environments[var.environment].live.engine), "") != ""
  ]
  live_engines = length(var.live_engines) > 0 ? var.live_engines : local.manifest_live_engines

  agent_identity_baseline_bindings = merge([
    for e in local.live_engines : {
      for role in local.agent_identity_baseline_roles : "${e.agent_name}:${role}" => {
        agent_name = e.agent_name
        engine_id  = e.engine_id
        region     = e.region
        role       = role
        member     = "principal://agents.global.org-${var.organization_id}.system.id.goog/resources/aiplatform/projects/${var.project_number}/locations/${e.region}/reasoningEngines/${e.engine_id}"
      }
    }
  ]...)
}

# 1. Operational feedback: the agent_feedback dataset and the one shared log sink
module "feedback_sink" {
  source                    = "./terraform/modules/feedback-sink"
  project_id                = var.project_id
  dataset_id                = var.dataset_id
  location                  = var.data_location
  partition_expiration_days = 90
  agents                    = local.feedback_agents
  feedback_table_ready      = var.feedback_table_ready
}

# 2. Completions GCS bucket and BigQuery external table / view
module "completions_storage" {
  source          = "./terraform/modules/completions-storage"
  project_id      = var.project_id
  bucket_name     = var.completions_bucket_name
  bucket_location = var.data_location
  dataset_id      = module.feedback_sink.dataset_id
  lifecycle_days  = 30

  # v_completions reads v_interactions, which exists only after the second apply.
  feedback_table_ready = var.feedback_table_ready

  depends_on = [module.feedback_sink]
}

# 3. Baseline runtime IAM bindings for Vertex AI Reasoning Engine Agent Identities (AB#55340)
resource "google_project_iam_member" "agent_identity_baseline" {
  provider = google-beta
  for_each = local.agent_identity_baseline_bindings

  project = var.project_id
  role    = each.value.role
  member  = each.value.member
}

# --- Adopt what already exists -------------------------------------------------------------------------------------
# The dataset, the completions bucket and table (and the views, once they are managed) were created by the old
# environment roots, which kept their own state (agents/dev, agents/prod). Import them here so the first run of the
# pipeline does not fail with "already exists". An import block for a resource that is already in the state is skipped.

import {
  to = module.feedback_sink.google_bigquery_dataset.agent_feedback
  id = "projects/${var.project_id}/datasets/${var.dataset_id}"
}

import {
  to = module.completions_storage.google_storage_bucket.completions
  id = var.completions_bucket_name
}

import {
  to = module.completions_storage.google_bigquery_table.ext_completions
  id = "projects/${var.project_id}/datasets/${var.dataset_id}/tables/ext_completions"
}

# Prod only: the sink `sgb-agent-feedback` was created by hand and the prod state of this root is still empty (first
# pipeline apply of prod). Without this import the apply fails with "already exists". Dev has it in its state already.
# The apply changes it in place to a unique writer identity; the dataset grants for that identity are created in the
# same apply (module feedback-sink), and the project's Logging service agent keeps its dataEditor grant.
import {
  for_each = var.environment == "prod" ? toset(["sink"]) : toset([])
  to       = module.feedback_sink.google_logging_project_sink.feedback_sink
  id       = "projects/${var.project_id}/sinks/sgb-agent-feedback"
}

# The old per-agent views carry the same names as the new ones. They are only managed once feedback_table_ready = true,
# so they are adopted then and rewritten in place by that apply.
import {
  for_each = var.feedback_table_ready ? toset(["v_interactions"]) : toset([])
  to       = module.feedback_sink.google_bigquery_table.v_interactions[0]
  id       = "projects/${var.project_id}/datasets/${var.dataset_id}/tables/v_interactions"
}

import {
  for_each = var.feedback_table_ready ? toset(["v_feedback"]) : toset([])
  to       = module.feedback_sink.google_bigquery_table.v_feedback[0]
  id       = "projects/${var.project_id}/datasets/${var.dataset_id}/tables/v_feedback"
}

import {
  for_each = var.feedback_table_ready ? toset(["v_completions"]) : toset([])
  to       = module.completions_storage.google_bigquery_table.v_completions[0]
  id       = "projects/${var.project_id}/datasets/${var.dataset_id}/tables/v_completions"
}

# Prod only: the LeanIX discovery service account and its roles were created by hand with the old prod root. Dev already
# has them in this state (created by the first pipeline run), so nothing is imported there.
import {
  for_each = var.environment == "prod" ? toset(["sa"]) : toset([])
  to       = module.leanix_discovery_iam.google_service_account.leanix_discovery
  id       = "projects/${var.project_id}/serviceAccounts/sa-leanix-discovery@${var.project_id}.iam.gserviceaccount.com"
}

import {
  for_each = var.environment == "prod" ? toset(["browser"]) : toset([])
  to       = module.leanix_discovery_iam.google_project_iam_member.leanix_discovery["roles/browser"]
  id       = "${var.project_id} roles/browser serviceAccount:sa-leanix-discovery@${var.project_id}.iam.gserviceaccount.com"
}

import {
  for_each = var.environment == "prod" ? toset(["registry"]) : toset([])
  to       = module.leanix_discovery_iam.google_project_iam_member.leanix_discovery["roles/agentregistry.viewer"]
  id       = "${var.project_id} roles/agentregistry.viewer serviceAccount:sa-leanix-discovery@${var.project_id}.iam.gserviceaccount.com"
}
