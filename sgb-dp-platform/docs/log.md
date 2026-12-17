---
type: Log
title: SGB-SMIT Platform Knowledge Bundle Change Log
description: Append-only chronological changelog tracking modifications and additions to the Open Knowledge Format (OKF) knowledge bundle.
timestamp: 2026-11-18T12:00:00Z
tags:
  - sgb-platform
  - change-log
  - okf-log
---

# SGB-SMIT Platform Knowledge Bundle Change Log

All significant structural additions, conceptual refinements, and updates to the SGB platform knowledge graph are recorded here in reverse chronological order (newest first).

## [2026-12-11] ADR-028 & Arc42 Post-Release Platform Alerting Governance Updates (AB#56679, AB#56076)

### Added
- **`docs/03-decisions/ADR-028-platform-alerting-webhook-residency-and-probe-identities.md`**: Codifies the deployed out-of-band Cloud Monitoring + scheduled read-only webhook probe alerting architecture (`sgb-dp-agents-probe`, `sgb-dp-agents-probe-dev`, `sgb-dp-finops-anomaly`, `sgb-dp-data-probe`), `europe-west1` Secret Manager webhook residency, 1-to-1 read-only WIF probe identities (`sa-ado-probe-{dev,prod}`, `sa-ado-finops-probe`), BigQuery dual-guard FinOps spend anomaly checks, and isolated PR review reminders (`sgb-dp-pr-review-notify` / `GCHAT_WEBHOOK_PR_REVIEWS`).

### Changed
- **Arc42 Chapters (`05_building_block_view.md`, `06_runtime_view.md`, `08_crosscutting_concepts.md`, `09_architecture_decisions.md`, `02-architecture/index.md`) & `docs/03-decisions/README.md`**: Registered `ADR-028` (plus `ADR-026` and `ADR-027` in the summary tables) and documented the live alerting building blocks, runtime sequences, error-recovery matrix, and FinOps anomaly check (`AB#56679`, `AB#56076`).

## [2026-12-11] Platform Alerts Setup & Incident Triage Operational Runbook (AB#56679, AB#56076, ADR-025)

### Added
- **`docs/04-governance-operating-model/runbooks/platform-alerts.md`**: Operational runbook (`Configure and triage platform alerts`) covering one-time Google Workspace authorization (`@Google Cloud Monitoring` in `spaces/AAQAcJVsT5g`), EU Secret Manager (`europe-west1`) and Azure DevOps variable group setup, `[DEV]` vs. `[PROD]` alert triage across SAP Datasphere ingestion, Dataform assertions, MCP Cloud Run services, Vertex AI Agents, hourly `sgb-dp-agents-probe` checks, and `sgb-dp-finops-anomaly` spend spikes, `dev` verification steps, and the Phase 2 ServiceNow ITOM integration boundary.
- **Catalog Indexes (`docs/04-governance-operating-model/index.md`, `docs/index.md`)**: Linked the new runbook under the Governance & Operating Model and root OKF indexes.
- **Why**: Completes operational documentation for `AB#56679` / `AB#56076` under the unified `ADR-025` OKF `docs/` layout with zero manual production drift.

## [2026-12-10] Cloud Networking & Hybrid Connectivity Operational Runbook (AB#56071, ADR-019, ADR-025)

### Added
- **`docs/04-governance-operating-model/runbooks/networking-hybrid-connectivity.md`**: Operational runbook (`Diagnose and recover cloud networking and hybrid connectivity`) covering live `europe-west4` SAP Datasphere static NAT / PSC egress (`ADR-019`), `europe-west1` Cloud NAT monitoring, VPC firewall/PGA/IAP runner triage, documentation-only Cloud Monitoring/Logging filters, the 6-field SGB-SMIT IT / SAP Basis escalation evidence checklist, and clearly badged Target-State / Readiness Templates for planned Cloud VPN/Interconnect, Serverless VPC Access connectors, and hybrid Cloud DNS peering.
- **Catalog Indexes (`docs/04-governance-operating-model/index.md`, `docs/index.md`)**: Linked the new runbook under the Governance & Operating Model and root OKF indexes.
- **Why**: Resolves `AB#56071` under the unified `ADR-025` OKF `docs/` layout while separating live provisioned resources from target-state hybrid components (`ADR-021` zero-drift compliance).

## [2026-12-02] Agent telemetry library renamed to `sgb_agent_monitoring` (AB#56906, ADR-011)

### Changed
- **ADR-011 §1 and addendum**, **ADR-010 layout and related decisions**, **architecture view (`docs/02-architecture/05_building_block_view.md`)** and **`docs/02-architecture/concepts/user-interaction-tracking.md`**: the shared library in `sgb-dp-agents` is `libs/sgb_agent_monitoring` (was `sgb_agent_feedback`).
- Why: the library carries user feedback, turn telemetry for agent health and FinOps billing labels, not feedback only.
- Unchanged: log name `sgb-agent-feedback`, the log sink, dataset `agent_feedback`, table `agent_feedback.sgb_agent_feedback`, secret `sgb-agent-feedback-salt`, the `feedback-sink` module and `with_feedback`. The pipeline check accepts the legacy import name during the transition (removed in a later release once all agent branches have migrated).
- Verified: docs only; `git grep sgb_agent_feedback` finds the package name only as the former name (ADR-010, ADR-011 addendum, this entry); the other hits are the table name.

## [2026-11-30] ADR-014 scope: named users on an agent's own data bucket (AB#56642)

### Changed
- **ADR-014 §5 scope clause**: adds object roles on an agent's own private Cloud Storage bucket to the named-user entitlements, for agents that read the data with the user's own token (ADR-016). Only the slot's `listing_users`, only bucket-level object roles, bucket private and single-agent. New trade-off line: listing and bucket bindings change together.
- **ADR-010 IAM check line** and **`okf/governance/access-control.md` §2**: list the new exception next to listings.
- Why: the agent's runtime service account holds no data roles (ADR-010), so the user's identity is the only path to the data; a shared group would expose confidential data to people who cannot see the agent. First case: Deal Desk v2 (`sgb-dp-agents` PR 18809).
- Verified: docs only; relative links checked against the files in `docs/adrs/`.

## [2026-11-19] Restrict the Gemini Enterprise users group to per-engine app access, phase 2 (AB#56274)

### Changed
- **Gemini Enterprise access (`infra/iam_groups.tf`, `infra/variables.tf`, `infra/tests/agent_identity_iam.tftest.hcl`)**:
  - `gemini_enterprise_user_roles` now binds `roles/discoveryengine.agentspaceRestrictedUser` instead of `roles/discoveryengine.agentspaceUser`. The restricted role grants no app access on its own; `agentspaceUser` is granted per engine, so the main group opens the prod app only.
  - The `validation` block now rejects both `agentUser` and `agentspaceUser` at project level, with a plan test for each.
  - The main group keeps its ADR-016 workload roles on `ssg-prj-agents-prod` only. The dev agents project is covered by the dev users group.
- **ADR-016 §2.2 (`docs/adrs/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md`)**: Amended to remove the dev agents project from the main group's workload roles (ADR-009 environment isolation).
- **Docs (`docs/governance/gemini-enterprise-user-access.md`, `okf/governance/access-control.md`)**: Layer 1, the diagram and the onboarding sequence now describe the restricted role and the prod-only workload roles.

## [2026-11-19] Dev-App Access Group for Gemini Enterprise (AB#54784)

### Added
- **Access taxonomy (`okf/governance/access-control.md`)**: Added `grp-sgb-gemini-enterprise-dev-users@sgb-smit.group` for engineers using the Gemini Enterprise dev app, with per-engine access granted by `infra/scripts/grant_engine_user.sh`.
- **User access guide (`docs/governance/gemini-enterprise-user-access.md`)**: New section 5 with the phased rollout, engine grant and `--check` commands, and the engine-recreation note.

## [2026-11-18] Remove project-level `agentUser` from the Gemini Enterprise users group (AB#54784, ADR-014)

### Changed
- **Gemini Enterprise access (`infra/variables.tf`, `infra/tests/agent_identity_iam.tftest.hcl`, `docs/governance/gemini-enterprise-user-access.md`, `okf/governance/access-control.md`)**:
  - Removed `roles/discoveryengine.agentUser` from `gemini_enterprise_user_roles`. Bound at project level on `ssg-prj-agent-apps-prod` it shared every agent listing in both apps with all members of `grp-sgb-gemini-enterprise-users`. The group keeps `roles/discoveryengine.agentspaceUser` and `roles/aiplatform.user`; `agentUser` is granted per listing to the named `listing_users` only (ADR-014).
  - Added a `validation` block that rejects the role in that variable and plan tests that assert the group's project roles and the rejection.
  - Reconciled the governance guide and the access-control specification with ADR-014: no per-agent Google groups, listing access by named users, and the documented exception to the no-direct-user-bindings rule.
- **Verification**: `terraform fmt`, `terraform validate` and `terraform test` (11 runs) pass offline. Live check: with the project-level binding removed an agent not shared with the tester was no longer visible; with it restored the agent was visible again.

---

## [2026-11-12] Finalize Package 01 Cloud Topology & FinOps Handover Documentation & Runbooks (AB#55671)

### Added
- **Handover Package 01 (`docs/handover/sprint-1-2/md/01_GCP_5_Project_Topology_and_Infrastructure.md`, `diagrams/c4_01_gcp_topology_container.{mmd,png}`, `docx/01_GCP_5_Project_Topology_and_Infrastructure.docx`, `pdf/01_GCP_5_Project_Topology_and_Infrastructure.pdf`)**:
  - Documented the 7-project GCP topology under folder `1055853551523`, hub-and-spoke CIDR plan (`10.200.0.0/16`), `europe-west4` PSC network attachment (`na-hub-sap-ew4`) and static NAT (`34.34.91.81`) for SAP Datasphere (`ADR-019`), two-tier IAM and Cloud Identity groups (`D3.1`), FinOps labeling and BigQuery billing export (`D1.3`, `ADR-005`), and Cloud Audit / Monitoring metrics (`D3.3`).
  - Added operational runbooks `RB-01.1` (WIF OIDC Pool & Provider Setup) and `RB-01.2` (FinOps Billing Export & Tag Reconciliation), plus incident playbooks `PB-01.1` (IAM Privilege Escalation Containment) and `PB-01.2` (BigQuery Query Burst & Slot Triage).
  - Refreshed `docs/handover/sprint-1-2/audit_manifest.json` across all six platform repositories.

---

## [2026-11-10] Pin Azure DevOps Pipeline Runners from `ubuntu-latest` to Explicit `ubuntu-26.04` LTS (AB#55897)

### Changed
- **Pipeline Runner Image Pinning & Template Bump (`.azuredevops/azure-pipelines.yml`, `docs/architecture/07_deployment_view.md`, `docs/adrs/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md`)**:
  - Replaced floating `ubuntu-latest` runner image references with explicit `ubuntu-26.04` LTS across `sgb-dp-pipeline-templates` (`v1.4.13`), consumer repository pipeline definitions, and platform architecture documentation (`07_deployment_view.md` §7.1/§7.2.2 and `ADR-008` §6).
  - Updated `sgb-dp-platform/.azuredevops/azure-pipelines.yml` to pin `sgb-dp-pipeline-templates` at `refs/tags/v1.5.0` (which includes `v1.4.13` `ubuntu-26.04` runner pins).

---

## [2026-11-09] Replace Broad `roles/editor` on Agent & MCP CI/CD Deployer SAs with Least-Privilege Predefined Roles (AB#55129)

### Changed
- **Agent & MCP Runner Least-Privilege Hardening (`infra/locals.tf`, `infra/modules/service_accounts/main.tf`, `infra/tests/agent_identity_iam.tftest.hcl`, `docs/02-architecture/07_deployment_view.md`, `docs/02-architecture/concepts/access-control.md`)**:
  - Removed basic role `roles/editor` from `sa-ado-agents-dev` (`agents_dev`), `sa-ado-agents-prod` (`agents_prod`), `sa-ado-mcp-dev` (`mcp_dev`), and `sa-ado-mcp-prod` (`mcp_prod`) on `ssg-prj-agents-dev` and `ssg-prj-agents-prod`.
  - Replaced `roles/editor` on `sa-ado-agents-{dev,prod}` with `roles/aiplatform.admin`, `roles/browser`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/logging.viewer`, `roles/serviceusage.serviceUsageAdmin`, and `roles/storage.admin` alongside existing `roles/agentregistry.editor`, `roles/bigquery.admin`, `roles/logging.configWriter`, `roles/run.admin`, and `roles/run.invoker`.
  - Replaced `roles/editor` on `sa-ado-mcp-{dev,prod}` with `roles/artifactregistry.admin`, `roles/browser`, `roles/compute.networkViewer`, `roles/iam.serviceAccountAdmin`, `roles/iam.serviceAccountUser`, `roles/run.admin`, `roles/serviceusage.serviceUsageAdmin`, `roles/storage.admin`, and `roles/vpcaccess.admin` alongside `roles/agentregistry.editor`.

---

## [2026-11-05] Grant Cross-Project Compute Network Admin IAM on `ssg-prj-networking-hub` for Data CI/CD Runners (ADR-019, AB#55718)

### Changed
- **Data Runner Cross-Project Network Attachment IAM (`infra/locals.tf`, `infra/network_hub.tf`, `infra/tests/network_hub_sap_datasphere.tftest.hcl`, `docs/adrs/ADR-019-sap-datasphere-ew4-network-attachment.md`)**:
  - Granted `roles/compute.networkAdmin` on `ssg-prj-networking-hub` (`var.network_hub_project_id`) to `sa-ado-data-dev` (`data_dev`) and `sa-ado-data-prod` (`data_prod`) in `ssg-prj-shared-services` so the BigQuery Connection API and Google Cloud Connector Infrastructure (`com.google.cloud.hosted.integrationservice`) can execute `compute.networkAttachments.get`, `compute.networkAttachments.update`, and `compute.subnetworks.use` when binding `projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4`.
  - Added `lifecycle.ignore_changes = [producer_accept_lists]` on `google_compute_network_attachment.hub_sap_ew4` so dynamic `producerAcceptLists` updates made by Google's Connector Infrastructure (e.g., tenant project `527806871913`) are preserved across subsequent `sgb-dp-platform` Terraform runs.

---

## [2026-11-05] Authorize `sgb-dp-mcp-infra` Pipeline on Shared-Services MCP Runner SAs (AB#55753)

### Changed
- **MCP Runner Service Account WIF Trust (`infra/locals.tf`, `infra/modules/service_accounts/outputs.tf`, `infra/tests/agent_identity_iam.tftest.hcl`)**:
  - Added `sgb-dp-mcp-infra` (Pipeline Definition `#151`, `sgb-dp-mcp/pipelines/infra.yml`) to `pipelines` for `sa-ado-mcp-dev` (`mcp_dev`) and `sa-ado-mcp-prod` (`mcp_prod`) in `ssg-prj-shared-services`, binding `roles/iam.workloadIdentityUser` to `principalSet://iam.googleapis.com/projects/243605214768/locations/global/workloadIdentityPools/ado-pool/attribute.ado_pipeline/sgb-dp-mcp-infra` alongside `sgb-dp-mcp`.
  - Exposed `pipeline_names` output in `infra/modules/service_accounts` and added unit test assertion in `agent_identity_iam.tftest.hcl`.

---

## [2026-11-05] SAP Datasphere Deterministic Static IP Connectivity via `europe-west4` PSC Network Attachment (ADR-019)

### Added
- **Architecture Decision Record (`docs/adrs/ADR-019-sap-datasphere-ew4-network-attachment.md`)**: Formally ratified the scoped `europe-west4` (Netherlands) regional exception for `EU` multi-region BigQuery `saphana` Private Service Connect (PSC) Network Attachments (`na-hub-sap-ew4`), dedicated egress subnet (`snet-hub-sap-ew4`, `10.200.96.0/24`), Cloud Router (`cr-network-hub-ew4`), and `MANUAL_ONLY` Cloud NAT (`nat-network-hub-sap-ew4` -> static `/32` IPv4 `ip-hub-sap-nat-ew4`) in `ssg-prj-networking-hub`.

### Changed
- **Network-Hub Topology (`okf/architecture/network-hub-topology.md`, `infra/network_hub.tf`)**: Updated the hub-and-spoke topology diagram, EU regional pinning principles, and `10.200.0.0/16` CIDR allocation table (`10.200.96.0/20` block -> `snet-hub-sap-ew4` `10.200.96.0/24` in `europe-west4`).
- **arc42 Architecture Views (`docs/architecture/05_building_block_view.md`, `07_deployment_view.md`, `08_crosscutting_concepts.md`, `09_architecture_decisions.md`)**: Documented the cross-project BigQuery `saphana` federated connection (`sap-datasphere` in `EU`) and Secret Manager credential lifecycle (`sap-datasphere-password` in `europe-west1`) owned by `sgb-dp-data-integrations`, and added the `ADR-019` decision matrix entry.

---

## [2026-11-04] Package 02 CI/CD and Pipeline Architecture Handover Documentation & Runbooks (AB#55672)

### Added
- **Domain Handover Specification (`docs/handover/sprint-1-2/md/02_CI_CD_and_Pipeline_Architecture.md`)**:
  - Full technical handover documentation covering SOW deliverables D1.5 (CI/CD Pipelines), D1.6 (IaC Templates), D2.7 (Release Gating), and D4.6 (Quality Assurance).
  - Codified C4 Level 2 Container and Azure DevOps Pipeline Sequence architectures with full element catalogs.
  - Linked 6 Architecture Decision Records (ADR-008, ADR-009, ADR-010, ADR-013, ADR-014, ADR-016) and 243 indexed Git commits across all 6 platform repositories.
  - Delivered 2 Operational Runbooks:
    - `RB-02.1`: Onboarding a New SGB Microservice to Central ADO Pipeline Templates.
    - `RB-02.2`: Semantic Version Tagging & Automated Release Notes Generation.
  - Delivered 2 Incident Decision Playbooks:
    - `PB-02.1`: Pipeline Worker Pool Exhaustion & WIF Authentication Blackout.
    - `PB-02.2`: Poisoned Container Image Rollback & Artifact Registry Quarantine.
- **Compiled Deliverables & C4 Diagrams**:
  - Compiled Word deliverable (`docs/handover/sprint-1-2/docx/02_CI_CD_and_Pipeline_Architecture.docx`) and high-resolution vector PDF (`docs/handover/sprint-1-2/pdf/02_CI_CD_and_Pipeline_Architecture.pdf`).
  - Rendered C4 Container diagram (`docs/handover/sprint-1-2/diagrams/c4_02_cicd_pipeline_container.png`) and Pipeline Sequence diagram (`docs/handover/sprint-1-2/diagrams/c4_02_ado_cicd_pipeline_sequence.png`).
  - Added target filtering and pipeline sequence diagram support to `build_sprint_1_2_handover.py` and `verify_handover_compliance.py`.

---

### Changed
- **Runner Host VM Identity & Deployer IAM (`infra/runner_vm.tf`, `infra/tests/agent_identity_iam.tftest.hcl`)**:
  - Bound `roles/iam.serviceAccountUser` on `sa-ado-runner-host` (`google_service_account.ado_runner_host`) to the platform CI/CD deployer identity `sa-ado-platform-prod` (`google_service_account_iam_member.ado_platform_runner_sa_user`).
  - Added explicit `depends_on` from `google_compute_instance.ado_runner_shared` to `google_service_account_iam_member.ado_platform_runner_sa_user` ensuring IAM propagation before Compute Engine instance creation.
  - Added unit test assertion in `agent_identity_iam.tftest.hcl` verifying the `roles/iam.serviceAccountUser` binding.

---

## [2026-11-04] Azure DevOps Self-Hosted Runner VM Relocation & Startup Hardening (AB#54712)

### Changed
- **Runner VM Startup Script & Secret Manager Hardening (`infra/scripts/runner_startup.sh.tftpl`, `infra/runner_vm.tf`, `infra/locals.tf`, `infra/project_services.tf`)**:
  - Enforced EU Data Residency via `user_managed` Secret Manager regional replication in `europe-west1` for `ado-agent-pat`.
  - Added Secret Manager retrieval retry loop (30 attempts, 10s intervals) during VM startup to gracefully handle out-of-band PAT population.
  - Eliminated plain-text PAT leakage in process tables and auth logs: restricted startup log to `0600` permissions (`install -m 0600 /dev/null "$LOG_FILE"`) and executed agent configuration and unregistration via `runuser -u "$AGENT_USER" --` passing `VSTS_AGENT_INPUT_TOKEN` without sudo/PAM audit exposure in `/var/log/auth.log`.
  - Hardened metadata security against non-root and container escape: positioned metadata firewall rules before the boot marker so they apply on every reboot, and added a drop rule on the `DOCKER-USER` chain to prevent bridge-networked Docker build containers from accessing `169.254.169.254`.
  - Switched Azure CLI installation to verified Microsoft apt repository keyring and removed unused `kubectl` dependency.
  - Aligned VM and secret resource labels with canonical FinOps taxonomy (`team = "data-platform"`, `cost_center = "sgb-dp"`, `workstream = "ws3"`).
  - Scoped `secretmanager.googleapis.com` API enablement strictly to `ssg-prj-shared-services` (`shared_services_platform_apis`) rather than enabling it across networking hub.
  - Bound `roles/secretmanager.admin` to control-plane SA `sa-ado-platform-prod` on `ssg-prj-shared-services`.
  - Added comprehensive automated test assertions in `infra/tests/agent_identity_iam.tftest.hcl` verifying Secret Manager replication, IAM accessor bindings, FinOps tags, and API scoping.
- **arc42 Section 7.2.2 (`docs/02-architecture/07_deployment_view.md`)**:
  - Documented `sa-ado-runner-host` identity with resource-scoped `roles/secretmanager.secretAccessor` on `ado-agent-pat` and referenced active `Gemini-Enterprise` agent pool.

---

## [2026-11-04] Decommissioning Legacy Host WIF Pool and Runner SAs (AB#54711)

### Changed
- **Workload Identity Federation & Runner SAs (`infra/environments/prod.tfvars`, `infra/variables.tf`, `infra/tests/agent_identity_iam.tftest.hcl`)**:
  - Set `enable_legacy_host_wif_and_sas = false` (default and prod tfvars) to decommission the legacy WIF pool (`ado-pool`) and legacy runner service accounts in `ssg-prj-agent-apps-prod` following 100% successful cutover and pipeline verification across all domain variable groups (`agents-dev`, `agents-prod`, `mcp-dev`, `mcp-prod`, `data-dev`, `data-prod`, `platform-prod`).
  - Runner service accounts across all domains now authenticate exclusively through the central WIF pool in `ssg-prj-shared-services` (`projects/243605214768/locations/global/workloadIdentityPools/ado-pool/providers/azure-devops`) with identities `sa-ado-*@ssg-prj-shared-services.iam.gserviceaccount.com`.
  - Updated `agent_identity_iam.tftest.hcl` test assertions to validate `module.shared_services_service_accounts` and verify that legacy host resources are completely decommissioned.

---

## [2026-11-02] Group-Level Governance & Platform Access Control Component Cards, Playbooks, and Runbooks (AB#55639, AB#55188)

### Added
- **Component Cards (`docs/04-governance-operating-model/components/`)**:
  - `governance-enforcement.md`: Company and group-level governance enforcement across the Hub-and-Spoke model (Platform decides *how*; Domain decides *what* and *which*) via the six mandatory checkpoints, automated CI/CD gates, and four-eyes controls.
  - `data-product-owner.md`: Group-level functional Data product owner role (`Controlling`, `SCM`, `S&OP`) accountable for catalog publication, exception-based column sensitivity (`Internal` by default; `Public` not used; flagging only `Confidential` and `Restricted` columns), operating-company row visibility (Regensburg and Netherlands), and consumer group approvals.
  - `data-products.md`: Source-agnostic analytical fact and dimension tables in the BigQuery `mart` dataset and serving views (`serving_*`) built via Dataform (`sgb-dp-data-modelling`) and registered in Google Knowledge Catalog.
  - `platform-team.md`: Central platform engineering role (`Platform Engineers` in `grp-sgb-platform-engineers@sgb-smit.group` and `Data Engineers` in `grp-sgb-data-engineers@sgb-smit.group`), responsibilities, and read-only production posture.
  - `infosec.md`: Group security governance role, data confidentiality classification (`Internal` by default; `Confidential` and `Restricted` flagged by exception), and quarterly access audit mandate.
  - `architecture-board.md`: Group architectural governance authority over the arc42 dossier, ADRs, Google-native service guardrails, and LeanIX EAM alignment.
  - `workforce-identity-scim.md`: Corporate `@sgb-smit.group` identity directory in Google Cloud Identity (`customers/C01hjkk6r`) and Tier 1 group lifecycle management.
  - `checkpoint-identity.md`: Mandatory Identity checkpoint enforcing `@sgb-smit.group` group memberships, Workload Identity Federation, dedicated workload service accounts, and zero static keys.
  - `checkpoint-access-control.md`: Mandatory Access control checkpoint enforcing the Two-Tier IAM split, Zero-Human-Write on managed BigQuery datasets, `serving_*` authorized views, and column-level security.
  - `release-route.md`: Standard `dev` to `prod` promotion route enforcing automated CI checks, four-eyes Pull Request review, and four-eyes production environment approval.
- **Playbooks (`docs/04-governance-operating-model/playbooks/`)**:
  - `govern-company-data.md`: End-to-end source-agnostic company and group-level data governance process (`Govern company data`) for consolidating operating-company data (Regensburg and Netherlands) into `staging` and `mart`, applying exception-based column sensitivity (`Internal` by default; `Confidential` and `Restricted` flagged by the Data product owner), enforcing operating-company row isolation, and publishing governed Data Products in Google Knowledge Catalog.
  - `manage-platform-and-data-access.md`: End-to-end access control people process (`Manage platform and data access`) for onboarding, modifying, quarterly auditing, and offboarding user and group access across Gemini Enterprise, GCP projects, and BigQuery datasets.
- **Runbooks (`docs/04-governance-operating-model/runbooks/` and `sgb-dp-data-modelling/docs/runbooks/`)**:
  - `update-cloud-identity-group-membership.md`: Deterministic procedure (`Update Cloud Identity group membership`) for adding or removing `@sgb-smit.group` users in `sgb-dp-platform/infra/environments/prod.tfvars`.
  - `provision-cloud-identity-access-group.md`: Deterministic procedure (`Provision Cloud Identity access group`) for provisioning a new organization-level `grp-sgb-*@sgb-smit.group` group in `sgb-dp-platform/infra/iam_groups.tf`.
  - `sgb-dp-data-modelling/docs/runbooks/mask-or-attach-policy-tags-in-dataform.md` (planned): Deterministic procedure (`Mask or attach policy tags in Dataform`) for profiling sensitive columns via Google Cloud Sensitive Data Protection (DLP) and enforcing Dataplex policy tags, view column masking, and company row filters in Dataform `.sqlx`.
  - `sgb-dp-data-modelling/docs/runbooks/grant-bigquery-dataset-and-serving-view-access.md` (planned): Deterministic procedure (`Grant BigQuery dataset and serving view access`) for binding an existing Cloud Identity group to a BigQuery dataset or `serving_*` authorized view in `ssg-prj-data-{dev,prod}`.

### Changed
- **Governance & Operating Model Index (`docs/04-governance-operating-model/index.md`)**: Linked the 10 new component cards in the component map, populated the Playbooks and Runbooks tables, added the ISO/GDPR/NIS2/AI-Act compliance matrix, and linked `faq.md`.
- **Governance & Operating Model FAQ (`docs/04-governance-operating-model/faq.md`)**: Added business-focused FAQ covering governance delivery speed, operating-company visibility, exception-based data classification, access management, AI agent guardrails, and regulatory compliance.
- **ADR Template & Register (`docs/03-decisions/README.md`, `.agents/templates/adr-template.md`)**: Added standardized OKF `ArchitectureDecision` authoring template in `.agents/templates/adr-template.md` and linked it from `docs/03-decisions/README.md` and `docs/02-architecture/09_architecture_decisions.md`.
- **Glossary (`docs/01-overview/glossary.md`)**: Added `Authorized Dataset`, `Row-Level Access Policy`, and `Two-Tier IAM Split (Tier 1 / Tier 2)`.

## [2026-11-02] Numbered Handbook Layout for docs/ (ADR-025 amended, ADR-020 amended)

### Changed
- **Layout**: `docs/` reorganized into five numbered areas in reading order: `01-overview/`, `02-architecture/` (with `concepts/`), `03-decisions/`, `04-governance-operating-model/`, `05-standards/`. Topic folders `agents/`, `data/`, `standards/` and `architecture/` removed.
- **Moved** `architecture/00_architecture_two_pager.md` to `01-overview/two-pager.md` and `architecture/12_glossary.md` to `01-overview/glossary.md`; technical concepts from `architecture/`, `agents/`, `data/` and `governance-operating-model/` to `02-architecture/concepts/`; `adrs/` to `03-decisions/`; `governance-operating-model/open-knowledge-standards.md` to `05-standards/open-knowledge-format.md`. All in-repository links rewritten.
- **Glossary (`docs/01-overview/glossary.md`)**: Added component card, checkpoint, playbook, runbook, agent skill, ADR, concept, and layer.
- **ADR-020**: Runbooks live in the repository whose system they operate; no separate policies folder.
- **ADR-025**: Decision records the numbered layout and the rule that areas are appended, never renumbered.

## [2026-11-02] Unified docs/ OKF Bundle (ADR-025), Mandatory Runbook Skills, and SGB-SMIT Corporate Identity Standard

### Added
- **Architecture Decision Record (`docs/03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md`)**: `docs/` is the single OKF bundle; every document carries OKF frontmatter; new types `ArchitectureDecision`, `ArchitectureChapter`, `Reference`.
- **Standard (`docs/05-standards/sgb-corporate-identity.md`)**: SGB-SMIT corporate identity palette and diagram authoring rules; referenced from `AGENTS.md` rule 16.

### Changed
- **Moved** `okf/` into `docs/` (`index.md`, `log.md`, `agents/`, `architecture/`, `data/`, `governance-operating-model/`), `docs/governance/gemini-enterprise-user-access.md` into `docs/governance-operating-model/`, and governance templates to `.agents/templates/governance/`; updated all links.
- **Frontmatter**: Added `type` and `title` (and `status` derived from the ADR status) to all ADRs, arc42 chapters, and remaining documents.
- **ADR-020**: Every runbook is wrapped by exactly one agent skill, recorded in the new `skill` frontmatter key; reading diagram updated.
- **ADR-007**: Marked as amended by ADR-025.
- **ADR-025**: Two sanctioned bundle patterns: `docs/` in the platform repository, `.okf/` plus human `docs/` in code repositories; each `AGENTS.md` names its bundle root.

## [2026-11-02] Governance & Operating Model Knowledge Structure (ADR-020)

### Added
- **Architecture Decision Record (`docs/03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md`)**: Component cards, playbooks and runbooks as OKF concepts in `docs/04-governance-operating-model/`, type-based paths, OKF v0.2 trust and lifecycle fields for SGB sign-off, four extension keys, mandatory skill per runbook, Word export.
- **Governance index (`docs/04-governance-operating-model/index.md`)**: Reading guide, concept definitions, inline Mermaid reading diagram, and component map of the blueprint.
- **Templates (`.agents/templates/governance/`)**: `component-card.md`, `playbook.md`, `runbook.md`.

### Changed
- **Moved** `okf/governance/` to `okf/governance-operating-model/` (`access-control.md`, `open-knowledge-standards.md`); updated all incoming links.
- **OKF Standards (`docs/05-standards/open-knowledge-format.md`)**: Added concept types `Component`, `Playbook`, `Runbook`.
- **Root index (`docs/index.md`)** and **ADR registries**: Linked the governance index and registered ADR-020.

---

## [2026-11-02] Agent & MCP Cost Visibility Telemetry and Cross-Project Agent Registry IAM (AB#55569, AB#55568, AB#55168)

### Changed
- **Agent Platform APIs (`infra/project_services.tf`)**: Enabled `appoptimize.googleapis.com`, `cloudbilling.googleapis.com`, and `recommender.googleapis.com` across `ssg-prj-agent-apps-prod`, `ssg-prj-agents-dev`, and `ssg-prj-agents-prod` to populate Cloud Hub App Optimize, Cloud Run Cost/Utilization tabs, and active FinOps rightsizing recommendations for MCP servers and Vertex AI Reasoning Engines (`AB#55569`).
- **Platform Engineers Observability & Cost Visibility IAM (`infra/variables.tf`, `infra/iam_groups.tf`, `docs/02-architecture/concepts/access-control.md`)**: Granted `roles/appoptimize.viewer`, `roles/cloudhub.operator`, `roles/recommender.viewer`, and `roles/run.viewer` (alongside `roles/iam.securityReviewer`, `roles/logging.viewer`, and `roles/monitoring.viewer`) to `grp-sgb-platform-engineers@sgb-smit.group` across `ssg-prj-agent-apps-prod`, `ssg-prj-networking-hub`, `ssg-prj-shared-services`, `ssg-prj-agents-dev`, and `ssg-prj-agents-prod` (`AB#55569`).
- **Cross-Project Agent Registry IAM (`infra/agent_identity_iam.tf`)**: Bound `roles/agentregistry.viewer` on `ssg-prj-agents-dev` and `ssg-prj-agents-prod` for `sa-ado-agent-apps-prod` and the central Gemini Enterprise Discovery Engine service agent (`service-111908506219@gcp-sa-discoveryengine.iam.gserviceaccount.com`) inside the `sgb-dp-platform` control plane, adhering to the `AB#55168` runner privilege boundary (`AB#55568`).
- **arc42 Section 8.2 & 8.4 (`docs/02-architecture/08_crosscutting_concepts.md`), `ADR-005`, and `ADR-006`**: Documented service-level Cloud Hub and App Optimize FinOps telemetry alongside BigQuery billing exports and updated the Platform Engineer baseline role specification.

---

## [2026-10-30] Shared Feedback Table Rolled Out Through the Infra Pipeline (ADR-011, AB#55354)

### Changed
- **ADR-011**: documents that the sink, row access policies and reader grants are applied by the pipeline `sgb-dp-agents-infra` (never from a laptop), the two-step first apply per environment (`feedback_table_ready`), that a new agent or a changed `feedback_readers` list needs a run of that pipeline, that in-chat `/feedback` stores the defaults `neutral` and `other`, and the current instruction wording for `submit_feedback` (only when the user says so).
- **Architecture view (`docs/02-architecture/05_building_block_view.md`)**: the feedback table is `agent_feedback.sgb_agent_feedback` (was `agent_feedback.events`).
- **Runner role limit (AB#54760)**: the dev and prod runner service accounts may now grant `roles/agentregistry.viewer` (platform PR 18042), which the agent platform needs for LeanIX discovery.

## [2026-10-20] Agent Evaluation Standard — Unified Multi-Turn Eval Suite, Three-Pillar Scorecard, and Automated Baseline Benchmarking (ADR-017, AB#55138)

### Added
- **Architecture Decision Record (`docs/adrs/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md`)**:
  - Defined the "One Command, Two Files, Three Headline Scores" developer UX contract (`agent.yaml` retaining `quality:` with an optional sibling `eval:` block + `tests/eval/<name>.evalset.json`, executed via `uv run tasks.py eval <name>` and `--full` with `SGB_FEEDBACK_DISABLED=true`).
  - Standardized a single unified multi-turn `.evalset.json` schema supporting document attachments (`inline_data` and restricted GCS `file_data` fixtures), turn rubrics, `"gate": true` selection, and inline deterministic `expect` assertions (replacing separate `labels/*.yaml` files).
  - Replaced manual `capabilities.yaml` files with automatic Python tool-coverage introspection on `root_agent.tools` in `tasks.py check` / `agent_check.py`.
  - Consolidated evaluation scoring into the three `#55138` headline pillars (`Factual Correctness & Groundedness` 45%, `Tool Calling & Extraction Precision` 25%, `Semantic Completeness & Policy Compliance` 30%) delivered across Phase 1 (inline `expect` + existing ADK `tool_trajectory_avg_score` and `rubric_based_final_response_quality_v1` in `europe-west1`, with pillar floors calibrated after the first baseline runs) and Phase 2 (custom EU Gemini judges, PDF vision groundedness, and $pass^3$ consistency).
  - Replaced manual `versions.yaml` files with automatic baseline scorecard persistence (`gs://ssg-tf-state-agents-<env>/eval-baselines/<name>/latest.json`), candidate-vs-baseline delta reporting, and alignment with scheduled evaluation against golden datasets into BigQuery `agent_eval_metrics` (`#55099`).

### Changed
- **ADR-016 (`docs/adrs/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md`)**: Linked Path 1 (`ADK_LOCAL_DEV=1`) to ADR-017 as the authoritative in-process execution path for pre-deploy gating and full benchmark evaluations against real Dev MCP servers.
- **ADR Registries (`docs/adrs/README.md`, `docs/architecture/index.md`, `docs/architecture/09_architecture_decisions.md`)**: Registered `ADR-017` across the ADR index and arc42 Chapter 09 summary matrix.

### Context
- Motivated by the 2026-10-20 `sgb_contract_agent` evaluation review, where a single-turn smoke test missed multi-turn stage-handshake defects, attachment grounding errors, domain classification issues, and unverified downstream MCP `.docx` side effects, while simplifying the evaluation architecture so every agent adopts it without per-agent boilerplate.

---

## [2026-10-20] Gemini Enterprise User OAuth Delegation, Dual-Path Authentication, and Mandatory MCP Authorization (ADR-016, AB#54694)

### Added
- **Architecture Decision Record (`docs/adrs/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md`)**: Formally accepted the platform-wide Gemini Enterprise OAuth 2.0 user delegation architecture (`projects/111908506219/locations/eu/authorizations/sgb-ge-user-auth` backed by Secret Manager `ge-oauth-client`), dual-path token resolution gated by `ADK_LOCAL_DEV` (Path 1 WIF Service Account / local ADC for CI evaluation vs. Path 2 human-in-the-loop Gemini Enterprise OAuth consent), and mandatory `user_authorization: true` static gate enforcement for all pro-code agents wrapping MCP servers (`tools.mcp`).

### Changed
- **ADR Registries (`docs/adrs/README.md`, `docs/architecture/index.md`, `docs/architecture/09_architecture_decisions.md`)**: Registered `ADR-016` across the ADR index and arc42 Chapter 09 summary matrix.

---

## [2026-10-20] Platform Identity, Group Taxonomy, and Two-Tier IAM Responsibility Split (AB#54689)

### Added
- **Governance Policy (`okf/governance/access-control.md`)**: Codified the canonical Two-Tier IAM Responsibility Split (`sgb-dp-platform` as the central organization-level Cloud Identity group and human membership control plane under `customers/C01hjkk6r`, and workload repositories `sgb-dp-data-modelling`, `sgb-dp-agents`, and `sgb-dp-mcp` as consumers referencing `group:grp-sgb-*@sgb-smit.group` for project and BigQuery dataset IAM bindings), standard `@sgb-smit.group` group taxonomy, onboarding/offboarding lifecycle, and Zero-Human-Write BigQuery dataset access matrices (AB#54690, AB#54691, AB#54692).

### Changed
- **Repository Architecture (`okf/architecture/repository-architecture.md`)**: Documented `infra/` directories across `sgb-dp-platform`, `sgb-dp-data-modelling`, and `sgb-dp-mcp` and clarified the boundary between organization-level Cloud Identity group provisioning and project/dataset-scoped IAM bindings.
- **arc42 Section 8.2 (`docs/architecture/08_crosscutting_concepts.md`) & `ADR-006`**: Updated to reflect the Two-Tier IAM repository ownership split and Zero-Human-Write dataset permissions.

---

## [2026-10-19] Architecture Decision Records: Named-User Sharing (ADR-014), Skills-First & Continuous Eval (ADR-015), and Platform Delivery Updates (ADR-009, ADR-010, ADR-011)

### Added
- **Architecture Decision Record (`docs/adrs/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md`)**: Formally established the per-environment named-user sharing model (`listing_users`) for Gemini Enterprise agent listings, retiring legacy Google Group sharing (`user_group`) and top-level listing configurations.
- **Architecture Decision Record (`docs/adrs/ADR-015-skills-first-architecture-and-continuous-evaluation.md`)**: Formally codified the Skills-First 3-Tier Precedence Hierarchy (ADK Native Code vs Antigravity Skills vs System Prompts) and the continuous scheduled evaluation lifecycle for autonomous agents.

### Changed
- **Agents Monorepo and Delivery Pipelines (`docs/adrs/ADR-010-agents-monorepo-mcp-split-and-delivery-pipelines.md`)**: Documented per-agent infrastructure isolation (`infra/<agent-name>/`), retired ad-hoc `tools.apis` in favor of reusable MCP server products (`sgb-dp-mcp`), aligned manifest contract with ADR-014 `listing_users`, and recorded empirical findings from the Agent Identity evaluation spike (`T32` / `#55095`): validated Reasoning Engine principal identity (`principal://agents.global.org-800773337081.system.id.goog/...`) on Cloud Storage and Vertex AI RAG corpus without user credential forwarding, diagnosed/resolved urllib3 mTLS handshake bug, and unblocked tasks T31 and T34.
- **Agent Platform Environments and Promotion Lifecycle (`docs/adrs/ADR-009-agent-platform-environments-isolation-and-promotion.md`)**: Codified the mandatory four-eyes production release gatekeepers (Daniel Rauser and Omar Safi) with `requesterCannotBeApprover: true`.
- **Pipeline Architecture & Gatekeeper Verification (`okf/architecture/pipeline-ci-cd.md`)**: Documented the automated ADO pre-flight check gate (`agent_deploy.py check-approval`) enforcing `requesterCannotBeApprover: true` prior to GCP WIF token exchange and outlined required `System.AccessToken` permissions.
- **Standard Agent Feedback and Telemetry (`docs/adrs/ADR-011-standard-agent-feedback-and-telemetry.md`)**: Updated with verified `@sgb-smit.group` deciders and sign-off requirements.
- **ADR Index Table (`docs/adrs/README.md`)**: Added ADR-014 and ADR-015 entries and updated ADR-009, ADR-010, ADR-011 status.

### Context
- Codified architecture decisions from the 2026-10-19 SGB Platform Alignment Meeting (AB#55096) across platform governance, access control, and agent delivery lifecycles.

---

## [2026-10-15] Canonical arc42 Dossier Consolidation, Regional Standardization (europe-west1), and FinOps Label Alignment

### Changed
- **Canonical arc42 Architecture Dossier (`docs/architecture/01..12`)**: Consolidated `docs/ci-cd/pipeline-implementation-guide.md`, `docs/ci-cd/README.md`, and `docs/architecture/08_agent_platform_scaling_and_gemini_enterprise.md` into the canonical 12-chapter arc42 dossier (Chapters 03, 05, 06, 07, 08, 09, 10, and 11), removing the duplicate `08_*` chapter and standalone `docs/ci-cd/` directory.
- **Regional Standardization (`europe-west1` Belgium)**: Standardized all regional GCP compute, storage, VPC, and agent runtime resources on `europe-west1` (Belgium) alongside `EU` multi-region for BigQuery across all OKF specifications, arc42 chapters, ADRs, agent personas, and Terraform configuration. `europe-west1` was selected for lower GCP regional compute and storage pricing while remaining 100% within the European Union compliance perimeter and eliminating cross-region migration between Phase 0 and Phase 1.
- **Mandatory FinOps Tagging Alignment**: Standardized the four mandatory FinOps labels across `AGENTS.md`, `.agents/harness/config.json`, OKF specifications, arc42 Section 8.4, and ADRs (`ADR-005`, `ADR-009`, `ADR-010`, `ADR-011`) to `environment`, `managed_by`, `cost_center`, and `team`.

### Context
- Completed during architectural review of PR #17663 (Work Item #53487) to enforce a strict 1-to-1 arc42 dossier structure, optimize regional GCP infrastructure cost within the EU, and eliminate FinOps label drift across repositories.

---

## [2026-10-08] Agent and MCP Delivery Pipeline Architecture

### Added
- **Technical Concept (`okf/agents/agent-delivery-pipeline.md`)**: Codified canonical delivery lifecycle, single-engine topology (dev `environments.dev.live` and prod `environments.prod.live`, eliminating canary engines), multi-stage Azure DevOps pipeline automation (`pipelines/agent.yml`), Agent Registry registration (`ssg-agent-gateway-*`), Gemini Enterprise app publishing (`gemini-enterprise-app-dev_1789459096736` and `gemini-enterprise-app-prod`), and Cloud Run MCP server continuous delivery.

### Context
- Standardized agent delivery automation across SGB platform following review of the legal flagship agent and MCP delivery pipelines.

---

## [2026-10-02] Conversational Upload Deduplication and Promotion Model

### Added
- **Architecture Decision Record (`docs/adrs/ADR-012-conversational-upload-dedup-and-promotion-model.md`)**: Formally decided the business-key-driven deduplication mechanism, unregistered-table quarantine path, and automatic promotion model for conversational data uploads.

### Changed
- **Agent CSV Data Ingestion (`okf/data/agent-csv-ingestion.md`)**: Added §4 resolving the previously open "no explicit dedup-key mechanism" gap — catalog-declared business key, Dataform incremental `uniqueKey` merge for registered tables, and a schema-auto-detected quarantine dataset + Azure DevOps task for unregistered-table uploads. Added a "Duplicate Business Records" row to the risk table.

### Context
- Resolved via brainstorming session with Daniel on 2026-10-02, formalizing and extending the existing design concept rather than replacing it.

---

## [2026-09-30] Centralized IaC & CI/CD Pipeline Architecture Documentation

### Added
- **Pipeline Architecture Concept Node (`okf/architecture/pipeline-ci-cd.md`)**: Documented centralized template architecture, Workload Identity Federation (WIF) OIDC authentication, dynamic GCS state backend injection, and deterministic six-stage lifecycle.
- **Architecture Decision Record (`docs/adrs/ADR-008-centralized-iac-and-application-ci-cd-pipeline-architecture.md`)**: Accepted ADR-008 capturing architectural rationale, alternatives considered, and security consequences.
- **Pipeline Implementation Guide**: Authored comprehensive technical implementation guide including stage progression sequence diagrams, WIF token exchange flows, consumer scenarios, and operational troubleshooting (subsequently consolidated into `docs/architecture/06_runtime_view.md` and `docs/architecture/08_crosscutting_concepts.md` on 2026-10-15).

---

## [2026-09-23] Initial Open Knowledge Format (OKF) Bundle Bootstrap

### Added
- **Root Catalog (`okf/index.md`)**: Initialized root OKF index conformant to Google Cloud OKF specification v0.1.
- **Repository Architecture (`okf/architecture/repository-architecture.md`)**: Codified decoupled repository architecture separating Platform, Pipelines, Agents, MCPs, Data Integrations, and Data Modelling from whiteboard design.
- **Platform Infrastructure (`okf/architecture/platform-infrastructure.md`)**: Formalized 5-project GCP topology, networking, VPN, and firewall rules.
- **Pro-Code and Citizen Collaboration Model (`okf/agents/pro-code-collaboration.md`)**: Defined collaboration boundaries between business users authoring prompts and engineers building runtimes.
- **User Interaction Tracking (`okf/agents/user-interaction-tracking.md`)**: Formalized GDPR-compliant telemetry to measure agent usage and guide platform adoption.
- **Agent CSV Data Ingestion (`okf/data/agent-csv-ingestion.md`)**: Documented architectural pattern for conversational CSV uploads and BigQuery ingestion.
- **Open Knowledge Format Standards (`okf/governance/open-knowledge-standards.md`)**: Defined OKF authoring, metadata schema, and linking guidelines for SGB repositories.
- **Architecture Decision Record (`docs/adrs/ADR-007-open-knowledge-format-and-repository-architecture.md`)**: Formally accepted OKF and multi-repo decoupling as ADR-007.

### Context
- Captured following the 1:1 strategy alignment session and whiteboard architecture review on 2026-09-23 between Nithin and Daniel.
