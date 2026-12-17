---
type: Index
title: Governance & Operating Model
description: Entry point for the SGB-SMIT Governance & Operating Model (SOW D1.1, D1.2), indexing component cards, mandatory checkpoints, playbooks, runbooks, standards compliance, and frequently asked questions.
owner_role: Platform team
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T14:00:00Z
stale_after: 2027-05-02T00:00:00Z
tags:
  - governance
  - operating-model
  - index
  - sgb-smit
---

# Governance & Operating Model

Entry point for the Governance & Operating Model of the SGB Agentic Data and AI Platform (SOW D1.1, D1.2). It describes, for every component of the blueprint, what it is and the simplest way we realize it today following Google best practice. Structure and rules are fixed in [ADR-020](../03-decisions/ADR-020-governance-and-operating-model-knowledge-structure-on-okf.md).

## How to read this

Start with the component you care about, follow its links to the playbooks that use it, and from a playbook step to the runbook that executes it. Nobody needs to read everything; reading the sections in the order of this page gives the complete document (this is also the order of the Word export for SGB).

```mermaid
flowchart TB
    classDef darkBlue fill:#00316C,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef primaryBlue fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef darkTeal fill:#004558,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef teal fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;
    classDef accent fill:#FFFFFF,stroke:#EB6209,color:#00316C,stroke-width:1.5px;

    idx["index.md: Reading guide, concept types, and component map"]:::darkBlue

    cards["COMPONENT CARDS (components/): What this box is and how we realize it (Audience: everyone)"]:::primaryBlue
    playbooks["PLAYBOOKS (playbooks/): Who does what, in what order, and who decides (Audience: owners & business roles)"]:::darkTeal
    runbooks["RUNBOOKS (runbooks/): How one step is executed; verifiable (Audience: engineers & agents)"]:::teal
    skills["SKILLS (sgb-dp-agents, ADR-015): One agent skill per runbook; references the runbook"]:::darkBlue

    idx --> cards
    idx --> playbooks
    idx --> runbooks

    playbooks -->|"names roles"| cards
    playbooks -->|"links one runbook"| runbooks
    runbooks -->|"wrapped as skill"| skills

    subgraph example["EXAMPLE PATH"]
        direction LR
        ex_card["COMPONENT CARD: Access control checkpoint"]:::accent --> ex_pb["PLAYBOOK: Manage platform and data access"]:::accent --> ex_step["PLAYBOOK STEP: Connect group to Data Product"]:::accent --> ex_rb["RUNBOOK: Grant BigQuery dataset and serving view access"]:::accent
    end

    skills ~~~ example
    style example fill:#F6F6F6,stroke:#EB6209,stroke-width:1.5px,color:#00316C
```

| Concept | Question it answers | Audience | Folder |
| :--- | :--- | :--- | :--- |
| **Component card** | What is this box of the blueprint and how do we realize it? | Everyone | `components/` |
| **Playbook** | Who does what, in which order, and who decides? | Owners, leads, business roles | `playbooks/` |
| **Runbook** | How exactly is one step executed? One outcome, verifiable, wrapped as an agent skill. | Engineers and agents | `runbooks/` here for systems this repository operates; otherwise the owning repository's bundle (`.okf/runbooks/`) |

Rules:
- A playbook step names the roles involved and links to at most one runbook.
- A runbook has exactly one outcome and contains no business decisions.
- Every playbook and runbook uses a verb-first imperative name where the frontmatter `title`, H1 heading, link text, diagram label (`Runbook: <Title>`), and filename (`<slug>.md`, plus the `skill` slug for runbooks) match 1-to-1 (for example, `Govern company data` ↔ `govern-company-data.md`; `Update Cloud Identity group membership` ↔ `update-cloud-identity-group-membership.md`).
- A runbook lives in the repository whose system it operates on (for example IAM groups and Terraform in `sgb-dp-platform`, Dataform and BigQuery IAM in `sgb-dp-data-modelling`, agent deployment in `sgb-dp-agents`). Playbooks always live here and link to runbooks across repositories.
- Every runbook is wrapped by exactly one agent skill (ADR-015), recorded in its `skill` frontmatter key (marked `(planned)` while the runbook is `status: draft` until the skill lands in `sgb-dp-agents`). The skill references the runbook and never duplicates it.
- `status: draft` means the concept is in the proposal-comment phase with SGB; `status: stable` means SGB signed it off (recorded in `verified`).
- Everything documented here is in scope. Open discussions about a component are noted inside its card, not on this page.

## Component map

Planned component cards, grouped by the layers of the blueprint. Roles appear in the layer where they act, so roles are spread across layers. The *Card* column becomes a link once the card exists.

- **Kind**: `role` (people and their decision rights), `capability` (something the platform provides), `checkpoint` (a mandatory control, see below).

### L1 Consumers

| Component | Kind | Scope & Key Details | Card |
| :--- | :--- | :--- | :--- |
| Key users & ambassadors | role | Business-unit champions driving adoption and feedback in Gemini Enterprise | `key-users-ambassadors` |
| Community & support | capability | Shared enablement channels, templates, and user support model | `community-support` |
| Governance enforcement | capability | Automated policy-as-code (100% EU Organization Policies, Checkov/Gitleaks CI gates, Dataplex policy tags, BigQuery authorized views) | [`governance-enforcement`](components/governance-enforcement.md) |
| Training & onboarding | capability | Enablement sessions (`E1`–`E4`) for business users and citizen builders | `training-onboarding` |

### L2 Domain teams

| Component | Kind | Scope & Key Details | Card |
| :--- | :--- | :--- | :--- |
| Process owner | role | End-to-end business process owner defining operational KPIs and agent workflows | `process-owner` |
| Solution owner (named overseer) | role | Named human accountable for a shared AI agent in `agent-registry` (EU AI Act Art. 14) | `solution-owner` |
| Agent builders | role | Citizen developers (Gemini Enterprise no-code) and pro-code engineers (`sgb-dp-agents`) | `agent-builders` |

### L3 Data & API products

| Component | Kind | Scope & Key Details | Card |
| :--- | :--- | :--- | :--- |
| Data product owner | role | Named group-level business domain owners (**Controlling**: Kevin Gichimu; **SCM**: Ferdinand Legat; **S&OP**: Daniel Voit & Girish Jois) and their 4 decision rights (what gets published, exception sensitivity, company vs. group row visibility, and consumer group access) | [`data-product-owner`](components/data-product-owner.md) |
| Data products | capability | Four-tier Medallion progression (`landing_*` → `staging` → `mart` → `serving_*`), AD/Google Workspace-governed `staging` views with selective company row filtering, federated company data engineering, and exception-based column sensitivity (`Internal` default, `Confidential`, `Restricted`) | [`data-products`](components/data-products.md) |
| Source systems | capability | Operational ERP, CRM, and manufacturing systems (e.g., SAP ECC Regensburg, ERP Netherlands) feeding `landing_<source>` | `source-systems` |
| API products (custom MCP connectors) | capability | Governed Cloud Run MCP servers (`sgb-dp-mcp`) exposing live system actions to Gemini Enterprise | `api-products` |

### L4 Platform & runtime

| Component | Kind | Scope & Key Details | Card |
| :--- | :--- | :--- | :--- |
| Platform team | role | Technical owner of the platform foundation (`landing_*`, `staging`, `mart`), Dataform pipelines, and Terraform IAM (`grp-sgb-platform-engineers@sgb-smit.group` & `grp-sgb-data-engineers@sgb-smit.group`) | [`platform-team`](components/platform-team.md) |
| Infosec | role | Corporate information security (`grp-sgb-security-auditors@sgb-smit.group`); defines security rules, reviews `Restricted` exceptions, conducts quarterly access audits, and triggers 2-hour incident revocation | [`infosec`](components/infosec.md) |
| Architecture board | role | Governance forum deciding cross-cutting ADRs, new business domains, third-party tools, and LeanIX EAM registration | [`architecture-board`](components/architecture-board.md) |
| Lakehouse | capability | Google Cloud Storage + BigQuery (`EU`) + Dataform + Google Knowledge Catalog (Dataplex) | `lakehouse` |
| Connectors & ingestion | capability | Serverless Cloud Run Jobs (`sgb-dp-data-integrations`) extracting operational data into `landing_<source>` | `connectors-ingestion` |
| Workforce identity & SCIM | capability | Entra ID synchronization to `@sgb-smit.group` Google Cloud Identity, two-tier IAM group boundary, and keyless Workload Identity Federation (WIF) | [`workforce-identity-scim`](components/workforce-identity-scim.md) |
| Agent runtime | capability | Vertex AI Agent Engine (`europe-west1` / `europe-west3`) and Gemini Enterprise (`eu`) | `agent-runtime` |
| Agent registry | capability | Central catalog of deployed agents, owners, and evaluation status (`ADR-010`) | `agent-registry` |
| Logging & observability | capability | Cloud Audit Logs and pseudonymized interaction telemetry (`ADR-011`) | `logging-observability` |
| Token meters | capability | Per-agent token consumption tracking and cost attribution | `token-meters` |
| Alerts & hard caps | capability | Automated budget alerts and runtime rate/spend circuit-breakers | `alerts-hard-caps` |
| Model Armor / SDP | capability | Runtime prompt/response safety screening and Cloud DLP column profiling | `model-armor-sdp` |

### Mandatory checkpoints

The checkpoints are the six controls every agent and data product passes on its way from `dev` to `prod`. They are what makes self-service safe: inside the checkpoints, domain teams build without asking for permission; the checkpoints are the only places where the platform enforces rules. Each checkpoint card states what it guarantees and where it is enforced; the anchors below are the current starting points.

| Checkpoint | Guarantees before go-live | Current anchor | Card |
| :--- | :--- | :--- | :--- |
| Identity | Every human and workload acts under a known, managed identity; no individual grants. | Cloud Identity groups and service accounts ([access control](../02-architecture/concepts/access-control.md), ADR-006) | [`checkpoint-identity`](components/checkpoint-identity.md) |
| Access control | Access is granted to groups by role and least privilege; consumers read governed views only. | Group-based IAM, `serving_*` views ([access control](../02-architecture/concepts/access-control.md), ADR-006) | [`checkpoint-access-control`](components/checkpoint-access-control.md) |
| Logging | Every access and every agent interaction is recorded and attributable. | Cloud Audit Logs, agent telemetry (ADR-011) | `checkpoint-logging` |
| Registration | Every shared agent has a registry entry with owner before users can reach it. | Agent Registry registration in the delivery pipeline (ADR-010) | `checkpoint-registration` |
| Evaluation | An agent meets its quality baseline before promotion to `prod`. | Pre-deploy evaluation gate, `EvalGate` pipeline stage (ADR-017) | `checkpoint-evaluation` |
| Content controls | Prompts and responses are screened for unsafe or sensitive content. | Model Armor / SDP (`model-armor-sdp`) | `checkpoint-content-controls` |

### Cross-cutting

| Component | Kind | Card |
| :--- | :--- | :--- |
| Standard release route `dev` → `prod` (ADR-009) | capability | [`release-route`](components/release-route.md) |
| Cost lane | capability | `cost-lane` |

## Playbooks

| Playbook | Owner role | Outcome |
| :--- | :--- | :--- |
| [Govern company data](playbooks/govern-company-data.md) | [Data product owner](components/data-product-owner.md) | Source-agnostic process to consolidate SGB-SMIT operating-company data (for example Regensburg and Netherlands) into `staging` and `mart`, apply exception-based column sensitivity (`Internal` by default, flagging only `Confidential` and `Restricted`), enforce operating-company row isolation, and publish data products in Google Knowledge Catalog. |
| [Manage platform and data access](playbooks/manage-platform-and-data-access.md) | [Platform team](components/platform-team.md) | Governs onboarding, modification, quarterly audit, and offboarding of `@sgb-smit.group` user and group access across Gemini Enterprise, GCP projects, and BigQuery datasets. |

## Runbooks

| Runbook | Repository | Owner role | Outcome |
| :--- | :--- | :--- | :--- |
| [Update Cloud Identity group membership](runbooks/update-cloud-identity-group-membership.md) | `sgb-dp-platform` | [Platform team](components/platform-team.md) | Adds or removes an `@sgb-smit.group` user in `infra/environments/prod.tfvars` and applies the membership in Google Cloud Identity (`customers/C01hjkk6r`). |
| [Provision Cloud Identity access group](runbooks/provision-cloud-identity-access-group.md) | `sgb-dp-platform` | [Platform team](components/platform-team.md) | Creates a new organization-level `grp-sgb-*@sgb-smit.group` group in `infra/iam_groups.tf` and binds baseline host-project roles. |
| [Diagnose and recover cloud networking and hybrid connectivity](runbooks/networking-hybrid-connectivity.md) | `sgb-dp-platform` | [Platform team](components/platform-team.md) | Isolates fault domains and validates live `europe-west4` SAP Datasphere static egress (`ADR-019`), `europe-west1` Cloud NAT/firewalls/IAP runner access, and target-state hybrid VPN/DNS/VPC connector paths (`AB#56071`). |
| [Configure and triage platform alerts](runbooks/platform-alerts.md) | `sgb-dp-platform` | [Platform team](components/platform-team.md) | Completes one-time Google Workspace Chat Space and EU Secret Manager webhook setup and executes `[DEV]`/`[PROD]` incident triage across SAP ingestion, Dataform assertions, Agents, MCP, and FinOps cost anomalies (`AB#56679`). |
| `Mask or attach policy tags in Dataform` (planned) | `sgb-dp-data-modelling` | [Platform team](components/platform-team.md) | Reviews Google Cloud Sensitive Data Protection (DLP) column recommendations and declaratively enforces `bigqueryPolicyTags`, view column masking, or company row filters in Dataform `.sqlx`. |
| `Grant BigQuery dataset and serving view access` (planned) | `sgb-dp-data-modelling` | [Platform team](components/platform-team.md) | Binds an existing `grp-sgb-*@sgb-smit.group` group to a BigQuery dataset or `serving_*` authorized view in `ssg-prj-data-dev` and `ssg-prj-data-prod`. |

## Standards and regulatory compliance

The SGB-SMIT Governance & Operating Model is aligned with five international and European standards frameworks applicable to an enterprise industrial data and AI platform in the European energy infrastructure sector:

1. **ISO/IEC 27001:2022 & ISO/IEC 27002:2022 (Information Security Management)**: Governs organizational, people, and technological security controls across identity, access rights, data classification, masking, audit logging, and change management.
2. **ISO/IEC 27017 & ISO/IEC 27018 (Cloud Security & Cloud PII Protection)**: Governs shared responsibility between Google Cloud and SGB-SMIT, multi-project workload isolation, and protection of personally identifiable information (PII) in public cloud environments.
3. **ISO/IEC 38505-1 (Governance of Data) & DAMA-DMBOK2**: Governs the *Evaluate – Direct – Monitor* model for enterprise data assets, domain data ownership, metadata cataloging, data quality assertions, and end-to-end lineage.
4. **ISO/IEC 42001:2023 (AI Management System) & EU AI Act (Regulation (EU) 2024/1689)**: Governs AI system lifecycle evaluation, governed data grounding, runtime prompt/response safety, and named human oversight.
5. **EU GDPR (Regulation (EU) 2016/679) & NIS2 Directive (Directive (EU) 2022/2555)**: Governs 100% EU data residency, data minimization, storage limitation, pseudonymization, and supply-chain / network security for critical energy infrastructure manufacturing.

### Coverage matrix across components, checkpoints, playbooks, and runbooks

| Standard & Control Reference | Requirement Summary | How the SGB-SMIT Operating Model Covers It | Enforcing Components, Playbooks & Runbooks |
| :--- | :--- | :--- | :--- |
| **ISO/IEC 27001:2022 `A.5.3`**<br>Segregation of duties | Conflicting duties and areas of responsibility must be segregated to prevent unauthorized or unintentional modification. | • Two-tier IAM split: only `sgb-dp-platform` can provision Cloud Identity groups; workload repositories can only reference existing groups.<br>• Mandatory four-eyes approval (`requesterCannotBeApprover: true`) on all Pull Requests and production releases.<br>• Strict `Zero-Human-Write` on production BigQuery datasets (`mart`, `serving_*`). | • [Standard release route](components/release-route.md)<br>• [Access control checkpoint](components/checkpoint-access-control.md)<br>• [Platform team](components/platform-team.md) |
| **ISO/IEC 27001:2022 `A.5.9`**<br>Inventory of information and other associated assets | Information and associated assets must be inventoried and assigned an accountable owner. | • Every Data Product has a named [Data product owner](components/data-product-owner.md) and is registered in [Google Knowledge Catalog](../01-overview/glossary.md).<br>• Every shared AI agent has a named `solution-owner` in `agent-registry` before users can reach it.<br>• All platform assets are registered in SGB-SMIT's LeanIX enterprise architecture catalog. | • [Data product owner](components/data-product-owner.md)<br>• [Architecture board](components/architecture-board.md)<br>• `checkpoint-registration`<br>• [Govern company data](playbooks/govern-company-data.md) |
| **ISO/IEC 27001:2022 `A.5.12` & `A.5.13`**<br>Classification and labelling of information | Information must be classified according to confidentiality requirements and labelled accordingly. | • Pragmatic 3-tier classification (`Internal` by default, `Confidential`, `Restricted`; `Public` is excluded).<br>• Google Cloud Sensitive Data Protection (Cloud DLP) automatically profiles BigQuery columns to surface candidate PII and financial fields.<br>• Exception columns are labelled via [Dataplex Policy Tags](../01-overview/glossary.md) in the `EU` multi-region. | • [Infosec](components/infosec.md)<br>• [Data products](components/data-products.md)<br>• [Govern company data](playbooks/govern-company-data.md)<br>• `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`) |
| **ISO/IEC 27001:2022 `A.5.15`, `A.5.16` & `A.5.18`**<br>Access control, identity management & access rights | Access must follow business-to-know / least privilege, use uniquely managed corporate identities, and undergo periodic review and timely revocation. | • 100% corporate `@sgb-smit.group` identities synchronized from Entra ID; zero individual `user:` IAM bindings on GCP projects or BigQuery datasets (with per-agent Gemini Enterprise listing visibility scoped to named `@sgb-smit.group` users via `listing_users` per [ADR-014](../03-decisions/ADR-014-named-user-sharing-for-gemini-enterprise-listings.md)) and zero static JSON service account keys (Workload Identity Federation only).<br>• Explicit owner approval before adding users to `grp-sgb-*@sgb-smit.group` groups, agent `listing_users`, or binding datasets.<br>• Operating-company row isolation (e.g., Regensburg vs. Netherlands).<br>• Quarterly access audit by [Infosec](components/infosec.md) and urgent 2-hour offboarding. | • [Workforce identity & SCIM](components/workforce-identity-scim.md)<br>• [Identity checkpoint](components/checkpoint-identity.md)<br>• [Access control checkpoint](components/checkpoint-access-control.md)<br>• [Manage platform and data access](playbooks/manage-platform-and-data-access.md)<br>• [Update Cloud Identity group membership](runbooks/update-cloud-identity-group-membership.md)<br>• `Grant BigQuery dataset and serving view access` (planned in `sgb-dp-data-modelling`) |
| **ISO/IEC 27001:2022 `A.5.24–A.5.28`**<br>Information security incident management | Security incidents and anomalous usage must be contained rapidly with preserved audit evidence. | • Urgent revocation procedure removes compromised or departing identities within 2 hours (`Manage platform and data access` §5).<br>• Token meters and hard caps (`token-meters`, `alerts-hard-caps`) enforce runtime rate and budget circuit-breakers. | • [Infosec](components/infosec.md)<br>• [Manage platform and data access](playbooks/manage-platform-and-data-access.md)<br>• `alerts-hard-caps` |
| **ISO/IEC 27001:2022 `A.8.10` & GDPR `Art. 5(1)(e)`**<br>Information deletion & storage limitation | Data must not be kept in identifiable form longer than necessary for its business or legal purpose. | • Data Products follow SGB-SMIT corporate retention and archival schedules.<br>• `Restricted` personal fields are masked or omitted by default for general readers.<br>• Obsolete `serving_*` views and tables are decommissioned via four-eyes Pull Request. | • [Data products](components/data-products.md)<br>• [Govern company data](playbooks/govern-company-data.md) |
| **ISO/IEC 27001:2022 `A.8.11` & ISO/IEC 27018**<br>Data masking & cloud PII protection | Sensitive and personal data in cloud environments must be masked or pseudonymized in accordance with access control policies. | • Dynamic data masking (`NULL` masking via Dataplex Policy Tags) or column omission in `serving_*` authorized views.<br>• HMAC-SHA256 pseudonymization of user identifiers in agent interaction telemetry ([ADR-011](../03-decisions/ADR-011-standard-agent-feedback-and-telemetry.md)). | • [Data products](components/data-products.md)<br>• [Access control checkpoint](components/checkpoint-access-control.md)<br>• `Mask or attach policy tags in Dataform` (planned in `sgb-dp-data-modelling`) |
| **ISO/IEC 27001:2022 `A.8.15`**<br>Logging | Audit logs recording user activities, exceptions, and security events must be produced, protected, and analyzed. | • Cloud Audit Logs and attributable agent telemetry record every data query, group change, and agent invocation. | • `checkpoint-logging`<br>• `logging-observability`<br>• [Infosec](components/infosec.md) |
| **ISO/IEC 27001:2022 `A.8.32` & ISO/IEC 27017**<br>Change management & cloud isolation | Changes to cloud infrastructure, data pipelines, and production systems must follow controlled change procedures across isolated environments. | • Strict `dev` (`ssg-prj-*-dev`) vs. `prod` (`ssg-prj-*-prod`) GCP project separation.<br>• Automated CI checks (`Stage 0` Checkov, Gitleaks, `tflint`, Dataform assertions), speculative PR plans (`Stage 2`), four-eyes approval, and ServiceNow change control traceability. | • [Governance enforcement](components/governance-enforcement.md)<br>• [Standard release route](components/release-route.md) |
| **ISO/IEC 38505-1 & DAMA-DMBOK2**<br>Governance of data (*Evaluate – Direct – Monitor*) | Governing bodies must evaluate data value/risk, direct policies, and monitor compliance while separating business ownership from technical execution. | • Hub-and-Spoke split: [Platform team](components/platform-team.md) decides *how* (Medallion architecture, Dataform assertions, lineage); [Data product owner](components/data-product-owner.md) decides *what* and *which* (definitions, sensitivity exceptions, company visibility, consumer groups).<br>• Playbooks capture business decisions; Runbooks capture deterministic execution. | • [Governance enforcement](components/governance-enforcement.md)<br>• [Data product owner](components/data-product-owner.md)<br>• [Data products](components/data-products.md)<br>• [Govern company data](playbooks/govern-company-data.md) |
| **ISO/IEC 42001:2023 `B.6`, `B.7`, `B.9` & EU AI Act `Art. 14`**<br>AI lifecycle evaluation, data governance & human oversight | AI systems must be grounded in quality-governed data, evaluated before release, screened at runtime, and overseen by a named human owner. | • **Data for AI (`B.7`)**: Strict `Agent Separation` — agents read only governed `serving_*` views and published Data Products, never raw `landing_<source>` or `staging`.<br>• **Evaluation & Safety (`B.6`)**: Automated pre-deploy `EvalGate` ([ADR-017](../03-decisions/ADR-017-agent-evaluation-standard-full-eval-cases-and-metric-suite.md)) and runtime `model-armor-sdp` screening.<br>• **Human oversight (`B.9` / `Art. 14`)**: Named `solution-owner` per agent in `agent-registry` and interactive OAuth confirmation for external writes ([ADR-016](../03-decisions/ADR-016-gemini-enterprise-user-oauth-delegation-and-dual-path-auth.md)). | • [Data products](components/data-products.md)<br>• `checkpoint-registration`<br>• `checkpoint-evaluation`<br>• `checkpoint-content-controls`<br>• `solution-owner` |
| **EU GDPR (`Art. 5`, `Art. 25`, `Art. 32`) & NIS2 (`Directive (EU) 2022/2555`)**<br>EU data sovereignty, privacy by design & supply-chain security | Personal and critical operational data must remain within the EU, apply privacy by default, and enforce strict network and supply-chain perimeter controls. | • 100% EU data residency (`EU` BigQuery/GCS, `eu` Dataplex/Discovery Engine, `europe-west3` / `europe-west1` Vertex AI) enforced via GCP Organization Policy (`constraints/gcp.resourceLocations`) and Checkov CI gates.<br>• Secure Web Proxy (`ssg-agent-gateway`) domain whitelisting and zero static credentials. | • [Governance enforcement](components/governance-enforcement.md)<br>• [Infosec](components/infosec.md)<br>• [Identity checkpoint](components/checkpoint-identity.md)<br>• [Access control checkpoint](components/checkpoint-access-control.md) |

## Frequently asked questions

- [Frequently asked questions (Governance & Operating Model)](faq.md): Plain-language business answers to common questions on delivery speed, Infosec's role, operating-company isolation (Regensburg vs. Netherlands), data sensitivity (`Internal` by default, `Confidential`, `Restricted`), user access, AI agent boundaries, and regulatory compliance.

## Related concepts

Component cards summarize and link to the detailed concepts in [02-architecture/concepts](../02-architecture/concepts/):

- [Platform Identity, Group Taxonomy, and Access Control](../02-architecture/concepts/access-control.md): two-tier IAM split and group taxonomy (identity and access control checkpoints).
- [User Interaction Tracking and Adoption Metrics](../02-architecture/concepts/user-interaction-tracking.md): pseudonymized agent telemetry (logging checkpoint).
- [Pro-Code and Citizen Collaboration Model](../02-architecture/concepts/pro-code-collaboration.md): who changes prompts and who changes runtimes (agent builders, platform team).
- [Granting User Access to Gemini Enterprise & Agents](../02-architecture/concepts/gemini-enterprise-user-access.md): three-layer access model operationalized by [Update Cloud Identity group membership](runbooks/update-cloud-identity-group-membership.md).

Terms are defined in the [Glossary](../01-overview/glossary.md); authoring rules are in [Open Knowledge Format Standards](../05-standards/open-knowledge-format.md).

## Authoring

Copy a template from [`.agents/templates/governance/`](../../.agents/templates/governance/), keep the section order, and add the new concept to this page.
