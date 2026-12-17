# SGB-DP-PKG-01: GCP Multi-Project Cloud Topology & FinOps Infrastructure

## Document Control & Metadata

| Attribute | Specification |
|:---|:---|
| **Document ID** | SGB-DP-PKG-01 |
| **Document Title** | GCP Multi-Project Cloud Topology & FinOps Infrastructure |
| **Document Version** | 1.0 |
| **Document Status** | Final / Ready for Review |
| **Publication Date** | 2026-11-12 |
| **Classification** | SGB-SMIT Internal / Confidential |
| **Primary Author** | Emerson Navarro (EXT-Navarr@sgb-trafo.de) |
| **Primary Author Role** | Cloud Infrastructure Specialist |
| **Peer Reviewer** | Oliver Annau (EXT-Annau@sgb-trafo.de) |
| **Peer Reviewer Role** | Lead DevOps & Platform Engineer |
| **Sign-Off Authority** | Dr. René Külheim (rene.kuelheim@sgb-smit.group) |
| **Sign-Off Role** | Head of Data & AI, SGB-SMIT Group |
| **Aligned SOW Deliverables** | D1.2, D1.3, D1.4, D3.1, D3.3 |
| **Governing ADRs** | ADR-001, ADR-005, ADR-006, ADR-008, ADR-009, ADR-013, ADR-018, ADR-019, ADR-021 |

---

## 1. Executive Summary & Purpose

### 1.1 Context & Objective
This document describes the Google Cloud Platform (GCP) foundation built for the SGB-SMIT Agentic Data and AI Platform. It covers project separation, network routing, identity management, cost tracking (FinOps), and audit logging.

The platform started with five GCP projects to separate development and production workloads across data and AI. In Sprint 2, SGB added two dedicated foundation projects (`ssg-prj-networking-hub` and `ssg-prj-shared-services`) under Google Cloud folder `1055853551523`. Today, seven platform projects separate network routing, CI/CD identities, data pipelines, AI agents, and workplace apps.

All infrastructure is managed through Terraform in Git. Engineers do not make manual changes in the Google Cloud Console. Azure DevOps pipelines sign in to Google Cloud using short-lived tokens through Workload Identity Federation (WIF), so no static service account keys are stored in code or pipelines. Every cloud resource resides in the European Union and carries standard labels for cost tracking.

### 1.2 Statement of Work (SOW) Alignment
This package covers five infrastructure and security deliverables from the Statement of Work:

| SOW Code | Deliverable Title | SOW Description (Verbatim) | Implementation Summary | Handover Section |
|:---|:---|:---|:---|:---|
| **D1.2** | Ingestion Service Infrastructure and Runtime | Terraform infrastructure and execution runtime for scheduled extraction and data landing pipelines in ssg-prj-data-dev and prod. | Cloud Run v2 job (`job-sap-datasphere-dlt-ingest`), Artifact Registry (`data-integrations`), and BigQuery datasets provisioned via Terraform. | Section 2, Section 3 |
| **D1.3** | Landing Layer Storage Design & FinOps | Storage bucket lifecycle policies object versioning and FinOps tagging across all landing storage zones. | Uniform bucket access, public access prevention, object versioning, and mandatory `ADR-005` FinOps labels enforced in Terraform. | Section 3, Section 4, RB-01.2 |
| **D1.4** | Data Ingestion Verification & Network Security | Serverless VPC Access connectors Private Google Access and VPC Service Controls for data movement. | Central hub VPC (`10.200.0.0/16`), Private Google Access on all subnets, default-deny ingress firewalls, and `europe-west4` PSC attachment (`na-hub-sap-ew4`) with static NAT IP `34.34.91.81`. | Section 2, Section 3 |
| **D3.1** | Two-Tier Cloud IAM Architecture & Google Groups RBAC | Separation of control plane and data plane service accounts with human access restricted exclusively to Google Groups. | Control-plane deployer (`sa-ado-platform-prod`) separated from workload deployers (`sa-ado-*`); human access managed through Cloud Identity groups (`grp-sgb-*`). | Section 4, RB-01.1, PB-01.1 |
| **D3.3** | Audit Logging Cloud Monitoring & Access Telemetry | Centralized audit log routing to BigQuery and Cloud Monitoring alerting for security policy violations. | Organization audit logs (`ssg-audit-logs`), project log writers, and log-based Cloud Monitoring metrics for ingestion errors and volume anomalies. | Section 4, PB-01.1, PB-01.2 |

### 1.3 Target Audience & Operating Roles
This document serves four teams at SGB-SMIT:
- **Platform Infrastructure Engineers**: Maintain Terraform code, VPC networks, WIF pools, and IAM bindings in `sgb-dp-platform`.
- **Data Engineers**: Operate SAP ingestion jobs (`sgb-dp-data-integrations`) and BigQuery Dataform pipelines (`sgb-dp-data-modelling`).
- **AI & MCP Engineers**: Deploy ADK agents and FastMCP services into `ssg-prj-agents-dev` and `ssg-prj-agents-prod`.
- **Security & FinOps Leads**: Review cloud spend, audit IAM permissions, and lead incident response.

---

## 2. Architecture & Design Principles

### 2.1 Multi-Project Cloud Topology (C4 Level 2)
Each environment and domain runs in its own Google Cloud project under folder `1055853551523` (Organization `sgb-smit.group`, ID `800773337081`). This boundary limits blast radius, prevents test workloads from touching production data, and gives finance clear cost totals per domain.

![C4 Level 2 Container Diagram: GCP Multi-Project Cloud Topology](../diagrams/c4_01_gcp_topology_container.png)

#### Platform Project Catalog

| Project ID | Project Number | Tier | Primary Region | Core Purpose |
|:---|:---|:---|:---|:---|
| `ssg-prj-networking-hub` | `391212045651` | Network Hub | `europe-west1`, `europe-west4` | Hosts central transit VPC, Cloud Router, Cloud NAT, and Private Service Connect (PSC) attachment for SAP Datasphere. |
| `ssg-prj-shared-services` | `243605214768` | Identity & CI/CD | `europe-west1` | Hosts the central WIF pool (`ado-pool`), all Azure DevOps deployment service accounts (`sa-ado-*`), and the self-hosted runner VM. |
| `ssg-prj-agent-apps-prod` | `111908506219` | Workplace Host | `europe-west1`, `eu` | Hosts Gemini Enterprise workplace apps, OAuth client secrets, and the platform Terraform state bucket (`ssg-tf-state-platform-prod`). |
| `ssg-prj-data-dev` | `397546924729` | Data (Dev) | `EU`, `europe-west1`, `europe-west3` | Hosts development BigQuery datasets (`prelanding_sap`, `landing_sap`, `staging`, `mart`), `dlt` ingestion jobs, and Dataplex catalog entries. |
| `ssg-prj-data-prod` | `695863413203` | Data (Prod) | `EU`, `europe-west1`, `europe-west3` | Hosts the production BigQuery lakehouse, governed marts, Dataplex policy tags, and the daily FinOps billing export (`gcp_billing_export`). |
| `ssg-prj-agents-dev` | `203848094741` | AI Agents (Dev) | `europe-west1` | Hosts development Vertex AI Reasoning Engines, FastMCP Cloud Run v2 services, and the dev Agent Registry. |
| `ssg-prj-agents-prod` | `630363036273` | AI Agents (Prod) | `europe-west1` | Hosts production Vertex AI Reasoning Engines, FastMCP Cloud Run v2 services, Agent Gateway, and the prod Agent Registry. |

> Note: Organization folder `486259179348` also hosts two corporate administrative projects managed outside workload pipelines: `ssg-audit-logs` (`735411372663`) for organization audit sinks and `ssg-billing` (`688546743470`) for billing administration.

### 2.2 Hub-and-Spoke Network, CIDR Plan & SAP Connectivity
All platform networks allocate non-overlapping private IP ranges from `10.200.0.0/16`. Every subnet enables Private Google Access (`private_ip_google_access = true`) so workloads reach Google APIs without public IP addresses. Both VPCs enforce an explicit default-deny rule (`priority = 65534`) blocking unsolicited inbound internet traffic.

#### Platform CIDR Allocation Plan (`10.200.0.0/16`)

| Tier / Project | VPC Name | Reserved Block | Provisioned Subnet | Subnet CIDR | Region | Purpose |
|:---|:---|:---|:---|:---|:---|:---|
| `ssg-prj-networking-hub` | `vpc-sgb-network-hub` | `10.200.0.0/20` | `snet-hub-transit-ew1` | `10.200.0.0/24` | `europe-west1` | Core hub transit, BGP routing (`ASN 64514`), and Cloud VPN landing. |
| `ssg-prj-networking-hub` | `vpc-sgb-network-hub` | `10.200.96.0/20` | `snet-hub-sap-ew4` | `10.200.96.0/24` | `europe-west4` | Dedicated PSC and static NAT egress subnet for SAP Datasphere (`ADR-019`). |
| `ssg-prj-shared-services` | `vpc-sgb-shared-services` | `10.200.16.0/20` | `snet-shared-runners-ew1` | `10.200.16.0/24` | `europe-west1` | Private subnet for self-hosted Azure DevOps runner VM (`vm-ado-runner-shared-01`). |
| `ssg-prj-data-dev` | Spoke / Shared VPC | `10.200.32.0/20` | `10.200.32.0/24` (planned) | `10.200.32.0/24` | `europe-west1` | Reserved range for dev data ingestion connectors. |
| `ssg-prj-data-prod` | Spoke / Shared VPC | `10.200.48.0/20` | `10.200.48.0/24` (planned) | `10.200.48.0/24` | `europe-west1` | Reserved range for prod data ingestion connectors. |
| `ssg-prj-agents-dev` | Spoke / Shared VPC | `10.200.64.0/20` | `10.200.64.0/24` (planned) | `10.200.64.0/24` | `europe-west1` | Reserved range for dev Cloud Run and Agent Engine egress. |
| `ssg-prj-agents-prod` | Spoke / Shared VPC | `10.200.80.0/20` | `10.200.80.0/24` (planned) | `10.200.80.0/24` | `europe-west1` | Reserved range for prod Cloud Run and Agent Gateway egress. |
| Expansion Reserve | Unallocated | `10.200.112.0/20+` | Reserved | `10.200.112.0/20+` | `europe-west1` | Reserved for future PSC endpoints or additional domain spokes. |

#### Deterministic SAP Datasphere Egress (`ADR-019`)
SAP Datasphere enforces a strict IP allowlist on TCP port `443`. When BigQuery runs a federated query in the `EU` multi-region, Google executes that connection from `europe-west4` (Netherlands). To guarantee a fixed source IP address, `ssg-prj-networking-hub` routes BigQuery connection traffic through a dedicated `europe-west4` path:

```text
[ BigQuery Federated Query (EU) in ssg-prj-data-dev / ssg-prj-data-prod ]
        |
        v  Uses BigQuery Connection (eu.sap-datasphere)
[ BigQuery Connection Service Agent (service-<project_number>@gcp-sa-bigqueryconnection) ]
        |
        v  Enters hub VPC via manual-accept PSC Network Attachment
[ PSC Attachment: na-hub-sap-ew4 (snet-hub-sap-ew4, 10.200.96.0/24, europe-west4) ]
        |
        v  Translates private IP through manual Cloud NAT (nat-network-hub-sap-ew4)
[ Static External IP: ip-hub-sap-nat-ew4 (34.34.91.81) ]
        |
        v  Encrypted TLS 1.2+ over TCP 443
[ SAP Datasphere HANA Cloud Endpoint (Allowlisted to 34.34.91.81/32) ]
```

### 2.3 Governing Architecture Decision Records (ADRs)

| ADR | Title | Status | Infrastructure Impact |
|:---|:---|:---|:---|
| **ADR-001** | Google-Native Data Platform Stack | Accepted | Standardizes on serverless Google Cloud services (BigQuery, Cloud Run, Dataform, Vertex AI) in EU regions. |
| **ADR-002** | Data Ingestion Orchestration via Cloud Run Jobs | Accepted | Runs scheduled `dlt` batch extractors as serverless Cloud Run v2 jobs (`D1.2`). |
| **ADR-005** | Central FinOps Dashboard via BigQuery Billing Export | Accepted | Enforces mandatory Terraform cost labels and routes daily billing exports into `ssg-prj-data-prod.gcp_billing_export` (`D1.3`). |
| **ADR-006** | Pragmatic Greenfield Governance and Access Control | Accepted | Restricts human permissions to Google Groups and enforces Dataplex catalog governance (`D3.1`). |
| **ADR-008** | Centralized IaC and Application CI/CD Pipeline Architecture | Accepted | Eliminates static JSON keys using Azure DevOps OIDC Workload Identity Federation (`D3.1`). |
| **ADR-009** | Agent Platform Environments Isolation and Promotion | Accepted | Isolates `dev` and `prod` projects and blocks direct commits to `main`. |
| **ADR-013** | Detached Agent Gateway Posture | Accepted | Keeps dev Reasoning Engines detached (`agentGatewayConfig: {}`) while requiring gateway attachment in prod. |
| **ADR-018** | Agent Identity, Gateway & MCP IAM | Accepted | Removes broad `roles/editor` grants and enforces least-privilege deployer roles (`AB#55129`). |
| **ADR-019** | SAP Datasphere `europe-west4` PSC Network Attachment | Accepted | Provisions `na-hub-sap-ew4` and static NAT IP `34.34.91.81` in `ssg-prj-networking-hub` (`D1.4`). |
| **ADR-021** | SOW Documentation Handover and Playbook Framework | Proposed | Defines the structure for Markdown, Word, and PDF handover packages, runbooks, and playbooks. |

---

## 3. Repository & Implementation Inventory

### 3.1 Platform Infrastructure Codebase (`sgb-dp-platform`)
Core cloud topology, IAM groups, WIF pools, service accounts, and hub networking live in `sgb-dp-platform/infra/`. The pipeline entry `.azuredevops/azure-pipelines.yml` extends `pipelines/terraform.yml@templates` (`v1.5.2`) and stores remote state in GCS bucket `ssg-tf-state-platform-prod` (`ssg-prj-agent-apps-prod`).

```text
sgb-dp-platform/
├── .azuredevops/
│   └── azure-pipelines.yml                        # CI/CD entry pinned to sgb-dp-pipeline-templates v1.5.2
└── infra/
    ├── terraform.tf                               # Terraform >= 1.5, Google ~> 5.0, GCS backend, default labels
    ├── variables.tf                               # Project IDs, WIF settings, group memberships, network toggles
    ├── locals.tf                                  # Least-privilege IAM role maps and CEL condition definitions
    ├── data.tf                                    # Organization lookup for sgb-smit.group
    ├── project_services.tf                        # Enables required GCP APIs across all 7 platform projects
    ├── iam_groups.tf                              # Cloud Identity groups (platform, data, gemini-enterprise)
    ├── service_accounts.tf                        # Control-plane, workload deployer, and PR reviewer SAs
    ├── workload_identity.tf                       # Central WIF pool (ado-pool) and OIDC provider (azure-devops)
    ├── network_hub.tf                             # Hub VPC, Cloud Router/NAT, firewall, and SAP ew4 PSC + NAT
    ├── runner_vm.tf                               # Shared-services VPC, runner VM, host SA, and PAT secret
    ├── outputs.tf                                 # Exported WIF provider, SA emails, VPCs, and static NAT IP
    ├── environments/
    │   └── prod.tfvars                            # Authoritative group owners, members, and SAP project allowlist
    ├── modules/
    │   ├── iam_group/                             # Reusable Cloud Identity group and membership module
    │   └── service_accounts/                      # Reusable service account provisioning module
    ├── scripts/
    │   └── runner_startup.sh.tftpl                # Boot script installing Docker, gcloud, Terraform, and ADO agent
    └── tests/
        ├── agent_identity_iam.tftest.hcl          # Unit tests verifying zero roles/editor and CEL IAM guardrails
        └── network_hub_sap_datasphere.tftest.hcl  # Unit tests verifying SAP ew4 NAT IP and PSC attachment rules
```

Companion ingestion and lakehouse resources (`D1.2`, `D1.3`) are managed in:
- **`sgb-dp-data-integrations/infra/main.tf`**: Provisions GCS validation storage, Secret Manager secret `sap-datasphere-password`, BigQuery connection `sap-datasphere`, Artifact Registry `data-integrations`, Cloud Run v2 job `job-sap-datasphere-dlt-ingest`, dataset `prelanding_sap`, and log-based Cloud Monitoring metrics.
- **`sgb-dp-data-modelling/infra/main.tf`**: Provisions BigQuery Medallion datasets (`landing_sap`, `staging`, `staging_assertions`, `mart`), Dataform service account `sa-dataform-runner`, and declarative dataset IAM bindings.

### 3.2 Commit Traceability Matrix
Key infrastructure commits on `main` traced to Azure DevOps work items:

| Commit SHA | Date | Author | Summary & Work Item | Repository |
|:---|:---|:---|:---|:---|
| `650b2a2` | 2026-11-12 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merged PR 18370: bump `sgb-dp-pipeline-templates` to `v1.5.2` (`AB#55921`) | `sgb-dp-platform` |
| `462b3b3` | 2026-11-11 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merged PR 18301: provision `sa-ado-pr-reviewer` WIF identity & `code-review` skill (`AB#55773`) | `sgb-dp-platform` |
| `c694496` | 2026-11-09 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merge PR 18295: enforce least-privilege IAM for agent and MCP deployer SAs (`AB#55129`) | `sgb-dp-platform` |
| `fe3ae0a` | 2026-11-05 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merge PR 18226: grant network attachment access to BigQuery connection service agents (`AB#55718`) | `sgb-dp-platform` |
| `ba37917` | 2026-11-05 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merge PR 18185: provision `europe-west4` PSC network attachment and static NAT for SAP (`AB#55718`) | `sgb-dp-platform` |
| `9a3d2c0` | 2026-11-05 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merge PR 18210: scope Secret Manager accessor bindings (`AB#55648`) | `sgb-dp-platform` |
| `1bad3df` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | Merge PR 18199: grant `serviceAccountUser` on runner host SA to platform deployer (`AB#54712`) | `sgb-dp-platform` |
| `d276cfb` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | Merge PR 18137: configure self-hosted runner VM and Secret Manager PAT startup (`AB#54712`) | `sgb-dp-platform` |
| `14dd386` | 2026-11-04 | Oliver Annau (EXT-Annau@sgb-trafo.de) | Merge PR 18190: decommission legacy host WIF pool and migrate to `ssg-prj-shared-services` (`AB#54711`) | `sgb-dp-platform` |
| `449db5b` | 2026-11-02 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merge PR 18128: enable Cloud Billing, Recommender, and App Optimize cost visibility (`AB#55569`) | `sgb-dp-platform` |
| `9f8c74b` | 2026-11-02 | Emerson Navarro (EXT-Navarr@sgb-trafo.de) | Merged PR 18127: bind `gcp-sa-agentgateway` service agent for Agent Registry (`AB#55568`) | `sgb-dp-platform` |

### 3.3 Deployed Cloud Resources Inventory

| Resource Category | Resource Identifier | Host Project | Purpose |
|:---|:---|:---|:---|
| **Hub VPC & Transit** | `vpc-sgb-network-hub` / `snet-hub-transit-ew1` | `ssg-prj-networking-hub` | Central hub VPC (`GLOBAL` routing), Cloud Router `cr-network-hub-ew1`, and NAT `nat-network-hub-ew1`. |
| **SAP Egress Path** | `snet-hub-sap-ew4` / `na-hub-sap-ew4` / `34.34.91.81` | `ssg-prj-networking-hub` | `europe-west4` subnet, manual-accept PSC attachment, and static NAT IP `ip-hub-sap-nat-ew4`. |
| **WIF Pool & Provider** | `ado-pool` / `azure-devops` | `ssg-prj-shared-services` | Central OIDC federation trusting `https://vstoken.dev.azure.com/4417fe58-9297-445d-83ef-26415d89a263`. |
| **Self-Hosted Runner** | `vm-ado-runner-shared-01` (`e2-standard-4`) | `ssg-prj-shared-services` | Private Ubuntu 22.04 runner in `europe-west1-b` (`Gemini-Enterprise` pool, Shielded VM, OS Login). |
| **Control-Plane SA** | `sa-ado-platform-prod@ssg-prj-shared-services...` | `ssg-prj-shared-services` | Executes `sgb-dp-platform` Terraform across all 7 projects and Cloud Identity groups. |
| **Workload Deployer SAs** | `sa-ado-{agents,mcp,data}-{dev,prod}@ssg-prj-shared-services...` | `ssg-prj-shared-services` | Six domain-isolated CI/CD service accounts scoped to single target projects. |
| **App & Review SAs** | `sa-ado-agent-apps-prod`, `sa-ado-pr-reviewer` | `ssg-prj-agent-apps-prod` | Workplace app deployment identity and read-only Vertex AI PR reviewer identity (`AB#55773`). |
| **Cloud Identity Groups** | `grp-sgb-{platform-engineers,data-engineers,gemini-enterprise-users}` | `sgb-smit.group` (`C01hjkk6r`) | Corporate Google Groups governing human RBAC across GCP projects and Gemini Enterprise. |
| **Platform Secrets** | `ado-agent-pat`, `ge-oauth-client`, `sgb-agent-feedback-salt` | Shared / Host / Agents | Regional Secret Manager secrets (`europe-west1`) storing runner PAT, OAuth credentials, and telemetry salt. |
| **Ingestion Runtime** | `job-sap-datasphere-dlt-ingest` / `eu.sap-datasphere` | `ssg-prj-data-{dev,prod}` | Cloud Run v2 `dlt` ingestion job (`2 vCPU`, `4 GiB`) and federated SAP HANA connection. |

---

## 4. Security, FinOps Governance & Compliance

### 4.1 Two-Tier Cloud IAM & Google Groups RBAC (`D3.1`)
Human users never receive direct IAM bindings on individual projects or datasets (except controlled Gemini Enterprise listing previews). Instead, access is separated into two clear tiers:

1. **Human Access via Cloud Identity Groups**:
   - `grp-sgb-platform-engineers@sgb-smit.group`: Holds read-only `roles/viewer` across workload projects plus FinOps cost visibility roles (`roles/appoptimize.viewer`, `roles/recommender.viewer`, `roles/cloudhub.operator`, `roles/run.viewer`). Cannot mutate production resources manually.
   - `grp-sgb-data-engineers@sgb-smit.group`: Holds dataset and BigQuery job permissions in `ssg-prj-data-dev` and read/troubleshooting access in `ssg-prj-data-prod`.
   - `grp-sgb-gemini-enterprise-users@sgb-smit.group`: Controls workplace access to Gemini Enterprise in `ssg-prj-agent-apps-prod`.
2. **Automated CI/CD Service Account Tier**:
   - **Tier 1 Control Plane (`sa-ado-platform-prod`)**: Provisions foundational APIs, WIF bindings, groups, and hub networks.
   - **Tier 2 Workload Plane (`sa-ado-{agents,mcp,data}-{dev,prod}`)**: Scoped strictly to their target project. Agent and MCP deployers (`sa-ado-agents-{dev,prod}` and `sa-ado-mcp-{dev,prod}`) hold zero `roles/owner` or `roles/editor` grants (`AB#55129`), while `sa-ado-data-{dev,prod}` retain `roles/editor` and `roles/resourcemanager.projectIamAdmin` on `ssg-prj-data-{dev,prod}` (plus `roles/compute.networkAdmin` on `ssg-prj-networking-hub` for `ADR-019`) to provision BigQuery, Dataform, Dataplex, and PSC infrastructure. Where `sa-ado-agents-{dev,prod}` must bind runtime roles during deployment, `roles/resourcemanager.projectIamAdmin` is restricted by a CEL condition (`iam.googleapis.com/modifiedGrantsByRole`) to an explicit 9-role allowlist (`roles/agentregistry.viewer`, `roles/aiplatform.user`, `roles/browser`, `roles/cloudapiregistry.viewer`, `roles/cloudtrace.agent`, `roles/iap.egressor`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/serviceusage.serviceUsageConsumer`), plus a dedicated conditional grant allowing `roles/iap.egressor` on `ssg-prj-agent-apps-prod`.

### 4.2 Keyless Workload Identity Federation (`ADR-008`)
All Azure DevOps pipelines authenticate through WIF pool `ado-pool` and provider `azure-devops` in `ssg-prj-shared-services` (`243605214768`):
- **Attribute Condition**: `assertion.sub.startsWith('p://SGBSMIT/')` rejects any token outside the SGBSMIT Azure DevOps organization.
- **Pipeline Isolation**: Each service account trusts only its matching pipeline (`attribute.ado_pipeline/<pipeline-name>`). For example, `sa-ado-platform-prod` only accepts tokens from `sgb-dp-platform`.
- **Short Token Lifetime**: Google Security Token Service (STS) issues OAuth access tokens valid for 60 minutes. No service account JSON keys exist in CI/CD.

### 4.3 FinOps Cost Governance & Landing Storage Policies (`D1.3`, `ADR-005`)
Every Terraform-managed resource that supports labels must carry the standard FinOps label set:

| Label Key | Allowed Values | Purpose |
|:---|:---|:---|
| `environment` | `dev`, `prod` | Separates development testing costs from production run costs. |
| `managed_by` | `terraform` | Confirms the resource is governed by Git and CI/CD. |
| `cost_center` | `sgb-dp` | Assigns cloud spend to the SGB Data & AI Platform budget. |
| `team` | `data-platform`, `agent-engineering` | Tracks spend by engineering domain. |
| `service` | `iam`, `networking`, `bigquery`, `storage`, `cloud-run-job`, `devops-runner` | Breaks down costs by technical component. |
| `repository` | `sgb-dp-platform`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`, etc. | Links every cloud resource back to its source Git repository. |

- **Storage Hardening (`D1.3`)**: Cloud Storage buckets enforce `uniform_bucket_level_access = true`, `public_access_prevention = "enforced"`, object `versioning` for state and recovery protection, and `ADR-005` cost labels.
- **Billing Export & Console Visibility**: Enterprise billing records export daily to BigQuery dataset `gcp_billing_export` in `ssg-prj-data-prod` (`ADR-005`). In addition, `cloudbilling.googleapis.com`, `recommender.googleapis.com`, and `appoptimize.googleapis.com` are enabled (`AB#55569`) so platform engineers can inspect per-service Cloud Run and Vertex AI utilization directly in Google Cloud Console.

### 4.4 Audit Logging, Cloud Monitoring & Access Telemetry (`D3.3`)
- **Centralized Audit Logs**: Google Cloud Admin Activity logs are always enabled across all 7 projects and routed to the corporate audit project `ssg-audit-logs` (`735411372663`). Because organization policy `constraints/iam.managed.allowedPolicyMembers` blocks legacy public storage analytics groups, GCS and BigQuery access auditing uses native Cloud Audit Logs.
- **Workload Operational Metrics**: `sgb-dp-data-integrations` provisions log-based Cloud Monitoring metrics `sap_datasphere_ingest_table_failures` and `sap_datasphere_ingest_volume_anomalies` to detect failed table loads or unexpected row-count drops immediately.

### 4.5 External References Registry

| Reference Title | Vendor | Product & Stage | Last Verified | SGB Platform Alignment |
|:---|:---|:---|:---|:---|
| **Workload Identity Federation with Azure DevOps** | Google Cloud | Cloud IAM (GA) | 2026-10-28 | Replaces static JSON keys with short-lived OIDC tokens in `ssg-prj-shared-services` (`ADR-008`). |
| **Private Service Connect Network Attachments** | Google Cloud | VPC Networking (GA) | 2026-11-05 | Connects `EU` BigQuery `saphana` connections to `na-hub-sap-ew4` and static NAT `34.34.91.81` (`ADR-019`). |
| **IAM Conditions on Role Grants** | Google Cloud | Cloud IAM (GA) | 2026-11-09 | Restricts workload deployer `projectIamAdmin` roles via CEL `modifiedGrantsByRole` (`AB#55129`). |
| **Cloud Billing Export to BigQuery** | Google Cloud | Cloud Billing (GA) | 2026-11-02 | Feeds daily SKU and label-level spend into `ssg-prj-data-prod.gcp_billing_export` (`ADR-005`). |
| **Terraform GCS Backend** | HashiCorp | Terraform 1.5+ (GA) | 2026-11-04 | Stores versioned, state-locked `.tfstate` files in `ssg-tf-state-platform-prod`. |

---

## 5. Operational Runbooks & Incident Decision Playbooks

### 5.1 Runbook RB-01.1: Zero-Trust WIF OIDC Pool & Provider Federation Setup
- **Procedure ID**: `RB-01.1`
- **Target Role**: Platform Infrastructure Engineer
- **When to Use**: Onboarding a new Azure DevOps pipeline to Google Cloud or verifying WIF trust in `ssg-prj-shared-services`.
- **Target Project**: `ssg-prj-shared-services` (`243605214768`)

#### Step 1: Verify the Central WIF Pool and OIDC Provider
Confirm that pool `ado-pool` and provider `azure-devops` are `ACTIVE` and locked to the SGBSMIT organization:

```bash
gcloud iam workload-identity-pools providers describe azure-devops \
  --project=ssg-prj-shared-services \
  --location=global \
  --workload-identity-pool=ado-pool \
  --format="yaml(name,state,AttributeCondition,attributeCondition,oidc)"
```

Expected output:
```yaml
attributeCondition: assertion.sub.startsWith('p://SGBSMIT/')
name: projects/243605214768/locations/global/workloadIdentityPools/ado-pool/providers/azure-devops
oidc:
  allowedAudiences:
  - api://AzureADTokenExchange
  issuerUri: https://vstoken.dev.azure.com/4417fe58-9297-445d-83ef-26415d89a263
state: ACTIVE
```

#### Step 2: Declare the Service Account and Pipeline Binding in Terraform
Never add WIF bindings manually in the console. Add the service account definition and its `pipelines` list to `local.shared_services_service_accounts` in `sgb-dp-platform/infra/locals.tf`; `module "shared_services_service_accounts"` in `sgb-dp-platform/infra/service_accounts.tf` automatically binds `roles/iam.workloadIdentityUser` on `google_iam_workload_identity_pool.shared_services_ado_pool.name`:

```hcl
# In sgb-dp-platform/infra/locals.tf (under local.shared_services_service_accounts):
"sa-ado-new-workload-dev" = {
  display_name = "ADO Deployer - New Workload (Dev)"
  description  = "Service Account for Azure DevOps to deploy New Workload Dev"
  pipelines    = ["sgb-dp-new-workload"]
  project_roles = [
    { project = var.target_project_id, role = "roles/run.admin" }
  ]
}
```

#### Step 3: Validate Locally and Open a Pull Request
Run Terraform format, validation, and unit tests before pushing your branch:

```bash
cd sgb-dp-platform/infra
terraform init -backend=false
terraform fmt -check
terraform validate
terraform test
```

Expected output: `Success! The configuration is valid.` and all `.tftest.hcl` assertions passing. Merge via a 4-eyes Pull Request so pipeline `sgb-dp-platform` (`#141`) applies the binding.

#### Step 4: Verify the Live IAM Binding After Apply
Confirm that only the intended pipeline subject can impersonate the service account:

```bash
gcloud iam service-accounts get-iam-policy \
  sa-ado-platform-prod@ssg-prj-shared-services.iam.gserviceaccount.com \
  --project=ssg-prj-shared-services \
  --format="table(bindings.role,bindings.members)"
```

Expected output shows `roles/iam.workloadIdentityUser` bound to `principalSet://iam.googleapis.com/projects/243605214768/locations/global/workloadIdentityPools/ado-pool/attribute.ado_pipeline/sgb-dp-platform`.

#### Step 5: Rollback Procedure
To revoke access for a pipeline immediately, remove the `google_service_account_iam_member` block via Pull Request (or run `gcloud iam service-accounts remove-iam-policy-binding` during a SEV-1 incident per `PB-01.1`, followed by a matching Terraform PR).

---

### 5.2 Runbook RB-01.2: Cloud FinOps Billing Export & Cost Allocation Tag Reconciliation
- **Procedure ID**: `RB-01.2`
- **Target Role**: Platform Infrastructure Engineer / FinOps Lead
- **When to Use**: Monthly before finance close, or whenever unattributed spend exceeds 5% of total platform spend.
- **Target Scope**: Folder `1055853551523` (all 7 platform projects) and `ssg-prj-data-prod.gcp_billing_export`

#### Step 1: Scan Live Cloud Resources for Missing Mandatory Labels
Use Cloud Asset Inventory across folder `1055853551523` to list any label-capable resources missing `cost_center` or `environment`:

```bash
gcloud asset search-all-resources \
  --scope="folders/1055853551523" \
  --asset-types="compute.googleapis.com/Instance,compute.googleapis.com/Address,storage.googleapis.com/Bucket,bigquery.googleapis.com/Dataset,run.googleapis.com/Service,run.googleapis.com/Job,secretmanager.googleapis.com/Secret" \
  --query="NOT labels.cost_center:* OR NOT labels.environment:*" \
  --format="table(project,assetType,name,labels)"
```

Expected output: `Listed 0 items.` (or a short list of legacy/system-managed resources to remediate).

#### Step 2: Reconcile Monthly Spend by Project, Team, and Cost Center in BigQuery
Run the FinOps reconciliation query against the BigQuery billing export in `ssg-prj-data-prod` to compare attributed vs. unattributed net spend over the past 30 days:

```bash
bq query --project_id=ssg-prj-data-prod --use_legacy_sql=false '
SELECT
  project.id AS project_id,
  IFNULL((SELECT value FROM UNNEST(labels) WHERE key = "cost_center"), "UNATTRIBUTED") AS cost_center,
  IFNULL((SELECT value FROM UNNEST(labels) WHERE key = "team"), "UNATTRIBUTED") AS team,
  IFNULL((SELECT value FROM UNNEST(labels) WHERE key = "environment"), "UNATTRIBUTED") AS environment,
  ROUND(SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) AS c), 0)), 2) AS net_cost_eur
FROM
  `ssg-prj-data-prod.gcp_billing_export.gcp_billing_export_v1_*`
WHERE
  _PARTITIONTIME >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
  AND project.id LIKE "ssg-prj-%"
GROUP BY 1, 2, 3, 4
ORDER BY net_cost_eur DESC'
```

Expected output: A breakdown table where workload resources report `cost_center = sgb-dp`. Project-wide shared charges (such as support fees or unlabelled networking SKUs) appear under `UNATTRIBUTED` mapped cleanly to their `project_id`.

#### Step 3: Remediate Unlabeled Resources in Terraform
1. Locate the resource repository using its project and asset type (`sgb-dp-platform`, `sgb-dp-data-integrations`, `sgb-dp-data-modelling`, `sgb-dp-agents`, or `sgb-dp-mcp`).
2. Add `labels = merge(local.base_labels, { service = "<component>" })` to the Terraform resource block.
3. Submit a Pull Request and apply through Azure DevOps. Do not edit labels manually in the console, as the next Terraform run will overwrite manual edits.

---

### 5.3 Playbook PB-01.1: Multi-Project IAM Privilege Escalation & Rogue Service Account Containment
- **Playbook ID**: `PB-01.1`
- **Severity**: **SEV-1 (Critical)** — Unauthorized IAM role grant, static key creation, or rogue OIDC token exchange.
- **Audience**: Platform Leads, Security Gatekeepers, Cloud Infrastructure Engineers

```text
[ Trigger: Unauthorized setIamPolicy, SA Key Creation, or Unusual WIF Impersonation ]
                                |
                                v
        [ Step 1: Immediate Containment (Within 15 Minutes) ]
        - Disable affected Service Account OR disable WIF Provider
        - Delete any unauthorized static SA JSON keys immediately
                                |
                                v
        [ Step 2: Scope Investigation via Cloud Audit Logs ]
        - Identify caller IP, principalEmail, and modified IAM bindings
        - Check all 7 projects under folder 1055853551523 for lateral grants
                                |
                                v
        [ Decision: Was WIF Compromised OR Was a Single SA Misused? ]
              /                                             \
   [ WIF Pool / ADO Breach ]                       [ Single SA Misuse ]
              |                                             |
   - Keep provider azure-devops disabled           - Keep only target SA disabled
   - Audit ADO branch & pipeline edits             - Reconcile IAM policy via Terraform
              \                                             /
                                v
        [ Step 4: Clean Recovery & Post-Incident Review ]
        - Re-apply clean state from sgb-dp-platform main
        - Re-enable SA/WIF after Dr. René Külheim sign-off
```

#### Trigger Conditions
- Any grant of `roles/owner`, `roles/editor`, or unconditional `roles/resourcemanager.projectIamAdmin` outside `sa-ado-platform-prod`.
- Creation of any static service account key (`google.iam.admin.v1.CreateServiceAccountKey`) outside documented exceptions.
- WIF impersonation from an unknown Azure DevOps pipeline or unexpected caller IP.

#### Immediate Containment Commands
Disable the suspect service account immediately to stop active token minting (or disable the WIF provider if multiple pipelines are affected):

```bash
# Option A: Freeze a single compromised service account
gcloud iam service-accounts disable \
  <SUSPECT_SA>@ssg-prj-shared-services.iam.gserviceaccount.com \
  --project=ssg-prj-shared-services

# Option B: Freeze the entire Azure DevOps OIDC provider during a pipeline breach
gcloud iam workload-identity-pools providers update-oidc azure-devops \
  --project=ssg-prj-shared-services \
  --location=global \
  --workload-identity-pool=ado-pool \
  --disabled
```

#### Triage & Remediation Phases

| Phase | Target | Action | Verification |
|:---|:---|:---|:---|
| **1. Freeze Identity** | `ssg-prj-shared-services` | Disable the affected service account or WIF provider `azure-devops`. | New `gcloud` or STS token requests fail immediately with `403 Permission Denied`. |
| **2. Audit Trail Review** | Cloud Logging (`cloudaudit.googleapis.com/activity`) | Filter `protoPayload.methodName:("SetIamPolicy" OR "CreateServiceAccountKey")` across the last 24 hours. | Full list of changed roles, caller emails, and timestamps recorded. |
| **3. Revoke Rogue Grants** | Affected `ssg-prj-*` projects | Remove unauthorized role bindings and delete any rogue service account keys (`gcloud iam service-accounts keys delete`). | `get-iam-policy` matches `sgb-dp-platform/infra/locals.tf`. |
| **4. Restore via IaC** | `sgb-dp-platform` (`#141`) | Run `Plan_Prod` and `Apply_Prod` from verified `main` to confirm zero drift before re-enabling the account. | `terraform plan` reports `No changes. Your infrastructure matches the configuration.` |

#### Escalation & RACI Matrix

| Stakeholder | RACI | Incident Responsibility |
|:---|:---|:---|
| **Emerson Navarro** | **Accountable (A)** | Disables compromised GCP identities, inspects Cloud Audit Logs, and restores clean IAM state via Terraform. |
| **Oliver Annau** | **Responsible (R)** | Audits Azure DevOps pipeline runs, variable groups, and repository history for unauthorized changes. |
| **Dr. René Külheim** | **Consulted (C)** | Approves org-wide WIF freeze if needed and signs off before re-enabling production access. |
| **SGB Corporate IT Security** | **Informed (I)** | Receives incident timeline, audit log extract, and root-cause report. |

---

### 5.4 Playbook PB-01.2: BigQuery Uncapped Query Burst & Slot Starvation Triage
- **Playbook ID**: `PB-01.2`
- **Severity**: **SEV-2 (High)** — Runaway on-demand query spend or slot contention delaying production Dataform marts and Gemini Enterprise responses.
- **Audience**: Data Platform Leads, Cloud Infrastructure Engineers, FinOps Leads

```text
[ Trigger: Daily BigQuery Spend Spike > 3x Baseline OR Queries Queued > 5 Min ]
                                |
                                v
        [ Step 1: Identify Top Running & Expensive Jobs ]
        - Query region-eu.INFORMATION_SCHEMA.JOBS_BY_PROJECT
        - Pinpoint user_email, job_id, and total_bytes_billed
                                |
                                v
        [ Step 2: Immediate Cost & Queue Relief ]
        - Cancel runaway active jobs (bq cancel <job_id>)
        - Apply per-project or per-user daily byte cap if loop continues
                                |
                                v
        [ Decision: Source of Runaway Workload? ]
              /                                        \
   [ Ad-Hoc User / Agent Tool ]               [ Dataform / dlt Pipeline ]
              |                                        |
   - Enforce maximumBytesBilled               - Pause scheduled job trigger
   - Add partition filter to query            - Fix missing partition clause in SQLX
              \                                        /
                                v
        [ Step 4: Verify Normal Latency & Close Incident ]
```

#### Trigger Conditions
- Cloud Billing anomaly alert or daily BigQuery scan volume exceeding `5 TB` in `ssg-prj-data-dev` or `ssg-prj-data-prod`.
- Production Dataform workflow or Gemini Enterprise BigQuery tool timing out due to concurrent query queuing.

#### Immediate Triage & Cancellation Commands
Identify the heaviest queries in `EU` over the last 2 hours and cancel any active runaway job:

```bash
# 1. List top 10 jobs by billed bytes in EU
bq query --project_id=ssg-prj-data-prod --location=EU --use_legacy_sql=false '
SELECT
  creation_time,
  job_id,
  state,
  user_email,
  ROUND(total_bytes_processed / POW(1024, 4), 3) AS tb_processed,
  ROUND(total_slot_ms / 1000, 1) AS slot_seconds
FROM
  `region-eu`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE
  creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 HOUR)
ORDER BY total_bytes_processed DESC
LIMIT 10'

# 2. Cancel an active runaway query immediately
bq cancel --location=EU <PROJECT_ID>:<JOB_ID>
```

#### Triage & Containment Phases

| Phase | Target | Action | Follow-Up Fix |
|:---|:---|:---|:---|
| **1. Job Identification** | `region-eu.INFORMATION_SCHEMA.JOBS_BY_PROJECT` | Locate the exact `job_id`, `user_email`, and SQL text scanning full unpartitioned tables. | Capture job ID and query hash in the Azure DevOps bug ticket. |
| **2. Active Job Termination** | `ssg-prj-data-dev` or `ssg-prj-data-prod` | Run `bq cancel --location=EU` on hung or looping queries. | Verify active slot utilization drops to normal baseline. |
| **3. Quota Guardrail** | Google Cloud Quotas (`bigquery.googleapis.com`) | Apply a temporary `QueryUsagePerUserPerDay` or `QueryUsagePerDay` byte cap if automated retries keep firing. | Set `maximumBytesBilled` in the calling script or MCP tool config. |
| **4. Query Optimization** | `sgb-dp-data-modelling` / `sgb-dp-mcp` | Add partition pruning (`WHERE _PARTITIONDATE = ...`) and clustering keys via Pull Request. | Validate dry-run byte estimate (`bq query --dry_run`) before merging. |

#### Escalation & RACI Matrix

| Stakeholder | RACI | Incident Responsibility |
|:---|:---|:---|
| **Emerson Navarro** | **Accountable (A)** | Applies project/user BigQuery quota caps and coordinates infrastructure containment. |
| **Nithin Kumara Narayanaswamy Teekaramanaa** | **Responsible (R)** | Cancels runaway Dataform or ad-hoc jobs and patches unpartitioned SQLX models. |
| **Dr. René Külheim** | **Consulted (C)** | Approves any temporary quota raise if a legitimate business backfill requires higher scan limits. |
| **Domain Data Consumers** | **Informed (I)** | Notified if ad-hoc query caps are lowered during containment. |

---

## 6. Live Demonstration & Verification Checklist

### 6.1 Demonstration Protocol
Run these five live checks with Dr. René Külheim and SGB stakeholders to confirm production readiness:
1. **Check 1 — 7-Project Isolation & EU Residency**: List all projects under folder `1055853551523` and verify that VPC subnets, Cloud Run jobs, and BigQuery datasets reside in EU locations (`europe-west1`, `europe-west3`, `europe-west4`, `EU`).
2. **Check 2 — Keyless WIF & Least-Privilege Deployers (`AB#55129`)**: Inspect `ado-pool` in `ssg-prj-shared-services` and run `terraform test` in `sgb-dp-platform/infra` to show that agent and MCP workload deployer SAs hold zero broad `roles/editor` grants, `sa-ado-agents-*` `projectIamAdmin` is restricted by the 9-role CEL allowlist, and zero static JSON keys exist.
3. **Check 3 — SAP Datasphere PSC & Static NAT (`34.34.91.81`)**: Inspect `na-hub-sap-ew4` in `ssg-prj-networking-hub` and execute a live federated `EXTERNAL_QUERY` check from `ssg-prj-data-dev` to SAP Datasphere.
4. **Check 4 — Google Groups RBAC (`D3.1`)**: Inspect `grp-sgb-platform-engineers` and `grp-sgb-data-engineers` memberships and verify they match `infra/environments/prod.tfvars`.
5. **Check 5 — FinOps Labels & Billing Reconciliation (`D1.3`)**: Run the `RB-01.2` asset label scan and BigQuery cost query to show live cost attribution under `cost_center = sgb-dp`.

### 6.2 Acceptance Matrix

| Verification Target | CLI Command / Console Path | Expected Result | Status |
|:---|:---|:---|:---|
| **7-Project Folder Structure** | `gcloud projects list --filter="parent.id=1055853551523"` | Returns all 7 `ssg-prj-*` platform projects cleanly isolated by role and environment. | PASS |
| **Terraform Unit Tests** | `terraform test` in `sgb-dp-platform/infra` | `agent_identity_iam.tftest.hcl` and `network_hub_sap_datasphere.tftest.hcl` pass 100%. | PASS |
| **Keyless WIF Federation** | `gcloud iam workload-identity-pools providers describe azure-devops` | State `ACTIVE` in `ssg-prj-shared-services` with `assertion.sub.startsWith('p://SGBSMIT/')`. | PASS |
| **Least-Privilege Deployers** | `infra/locals.tf` & `gcloud projects get-iam-policy` | Zero `roles/editor` on `sa-ado-{agents,mcp}-*`; `sa-ado-agents-*` `projectIamAdmin` constrained by 9-role CEL allowlist. | PASS |
| **SAP Static NAT & PSC** | `gcloud compute network-attachments describe na-hub-sap-ew4 --region=europe-west4` | `ACCEPT_MANUAL` attachment active with static NAT IP `34.34.91.81` (`ip-hub-sap-nat-ew4`). | PASS |
| **Default-Deny Firewalls** | `gcloud compute firewall-rules list --project=ssg-prj-networking-hub` | `fw-network-hub-deny-all-ingress` active at priority `65534`; zero open SSH/RDP ports. | PASS |
| **FinOps Label Compliance** | `ADR-005` labels across `sgb-dp-platform`, `data-integrations`, `data-modelling` | Resources carry `environment`, `managed_by=terraform`, `cost_center=sgb-dp`, and `team`. | PASS |
| **Audit & Ingestion Metrics** | `gcloud logging metrics list --project=ssg-prj-data-dev` | `sap_datasphere_ingest_table_failures` and `sap_datasphere_ingest_volume_anomalies` active. | PASS |

---

## 7. Formal Sign-Off & Approval Block

| Sign-Off Role | Name & Title | Corporate Email | Signature & Decision | Date |
|:---|:---|:---|:---|:---|
| **Sign-Off Authority** | **Dr. René Külheim** — Head of Data & AI | `rene.kuelheim@sgb-smit.group` | ☐ ACCEPTED / ☐ REJECTED | ____________ |
| **Primary Author** | **Emerson Navarro** — Cloud Infrastructure Specialist | `EXT-Navarr@sgb-trafo.de` | ☑ SUBMITTED | 2026-11-12 |
| **Peer Reviewer** | **Oliver Annau** — Lead DevOps & Platform Engineer | `EXT-Annau@sgb-trafo.de` | ☐ PENDING REVIEW | ____________ |
| **Platform Architect** | **Daniel Rauser** — Lead Data & AI Platform Architect | `EXT-Rauser@sgb-trafo.de` | ☐ PENDING REVIEW | ____________ |
