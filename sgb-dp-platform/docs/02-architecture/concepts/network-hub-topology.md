---
type: ArchitectureConcept
title: Network-Hub & Shared VPC Hub-and-Spoke Topology
description: Canonical specification for the centralized GCP network hub (ssg-prj-networking-hub), Shared VPC / Hub-and-Spoke connectivity, on-premises SAP ECC hybrid routing, and the non-overlapping 10.200.0.0/16 CIDR allocation table across the SGB platform estate.
resource: https://dev.azure.com/SGBSMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_workitems/edit/54713
tags:
  - networking
  - shared-vpc
  - hub-and-spoke
  - cidr-allocation
  - sap-connectivity
  - psc-network-attachment
  - europe-west1
  - europe-west4
timestamp: 2026-11-04T10:55:00Z
---

# Network-Hub & Shared VPC Hub-and-Spoke Topology

This document defines the canonical network architecture for the **SGB Agentic Data and AI Platform** (AB#54709 / AB#54713 / ADR-019). It establishes the centralized hub VPC in `ssg-prj-networking-hub` (`391212045651`), the Shared VPC / Hub-and-Spoke connectivity model, hybrid Cloud VPN / Interconnect routing to on-premises SGB-SMIT SAP ECC / S/4HANA systems, deterministic Private Service Connect (PSC) Network Attachment egress in `europe-west4` for `EU` multi-region BigQuery `saphana` federated connections to SAP Datasphere (`ADR-019`), and the non-overlapping RFC 1918 CIDR allocation plan (`10.200.0.0/16`) across all 7 platform GCP projects.

---

## 1. Hub-and-Spoke / Shared VPC Topology

To isolate network perimeter governance and hybrid connectivity from workload lifecycles, all central transit routing, Cloud VPN / Interconnect attachments, and core firewall baselines are anchored in the dedicated **`ssg-prj-networking-hub`** project (`391212045651`), while shared CI/CD runners and central identity federation reside in **`ssg-prj-shared-services`** (`243605214768`).

```mermaid
flowchart TB
    subgraph ON_PREM["SGB-SMIT Corporate & Cloud SAP Estate"]
        SAP["SAP ECC / S/4HANA Systems<br>Corporate Data Centers"]
        SAP_DSP["SAP Datasphere Tenant<br>IP Allowlist: ip-hub-sap-nat-ew4 (/32)"]
        CORP_DNS["Corporate Active Directory & DNS"]
    end

    subgraph NET_HUB["Network Hub Project: ssg-prj-networking-hub (391212045651)"]
        VPC_HUB["Central Hub VPC: vpc-sgb-network-hub<br>Global Routing Mode | Shared VPC Host Ready"]
        CR_HUB["Cloud Router: cr-network-hub-ew1<br>BGP ASN 64514 (europe-west1)"]
        NAT_HUB["Cloud NAT: nat-network-hub-ew1<br>(europe-west1)"]
        SNET_HUB["Transit Subnet: snet-hub-transit-ew1<br>10.200.0.0/24 (europe-west1)"]
        NA_SAP_EW4["PSC Network Attachment: na-hub-sap-ew4<br>ACCEPT_MANUAL (europe-west4)"]
        SNET_SAP_EW4["SAP Datasphere Egress Subnet: snet-hub-sap-ew4<br>10.200.96.0/24 (europe-west4)"]
        CR_SAP_EW4["Cloud Router: cr-network-hub-ew4<br>BGP ASN 64514 (europe-west4)"]
        NAT_SAP_EW4["Cloud NAT: nat-network-hub-sap-ew4<br>MANUAL_ONLY -> ip-hub-sap-nat-ew4 (europe-west4)"]
    end

    subgraph SHARED_SVC["Shared Services Project: ssg-prj-shared-services (243605214768)"]
        SNET_RUNNERS["Runner Subnet: snet-shared-runners-ew1<br>10.200.16.0/24 (europe-west1)"]
        RUNNER_VM["Self-Hosted ADO Runner VM<br>vm-ado-runner-shared-01 (e2-standard-4)<br>SA: sa-ado-runner-host"]
        WIF["Central WIF Pool: ado-pool<br>Platform SA: sa-ado-platform-prod<br>Workload SAs: sa-ado-{agents,mcp,data}-{dev,prod}"]
    end

    subgraph SPOKE_DATA["Data Lakehouse Tier (europe-west1 / EU)"]
        DATA_DEV["ssg-prj-data-dev<br>10.200.32.0/20 Block"]
        DATA_PROD["ssg-prj-data-prod<br>10.200.48.0/20 Block"]
    end

    subgraph SPOKE_AGENTS["Agent & AI Tier (europe-west1)"]
        AGENTS_DEV["ssg-prj-agents-dev<br>10.200.64.0/20 Block"]
        AGENTS_PROD["ssg-prj-agents-prod<br>10.200.80.0/20 Block"]
        APPS_PROD["ssg-prj-agent-apps-prod<br>Gemini Enterprise Workplace AI<br>SA: sa-ado-agent-apps-prod"]
    end

    SAP <-->|"HA Cloud VPN / IPsec Interconnect<br>BGP Dynamic Routing"| CR_HUB
    CORP_DNS <-->|"Cloud DNS Inbound/Outbound Forwarding"| SNET_HUB
    CR_HUB --- VPC_HUB
    SNET_HUB --- VPC_HUB
    NAT_HUB --- CR_HUB

    VPC_HUB <-->|"Shared VPC / VPC Peering"| SNET_RUNNERS
    SNET_RUNNERS --- RUNNER_VM
    VPC_HUB <-->|"Shared VPC Service Attachment / Peering"| DATA_DEV
    VPC_HUB <-->|"Shared VPC Service Attachment / Peering"| DATA_PROD
    DATA_DEV -->|"BQ saphana Federated Connection (EU)"| NA_SAP_EW4
    DATA_PROD -.->|"Pre-Authorized in producer_accept_lists"| NA_SAP_EW4
    NA_SAP_EW4 --- SNET_SAP_EW4
    SNET_SAP_EW4 --- VPC_HUB
    CR_SAP_EW4 --- VPC_HUB
    NAT_SAP_EW4 --- CR_SAP_EW4
    NAT_SAP_EW4 -->|"Deterministic /32 Static NAT Egress"| SAP_DSP
    VPC_HUB <-->|"Shared VPC Service Attachment / Peering"| AGENTS_DEV
    VPC_HUB <-->|"Shared VPC Service Attachment / Peering"| AGENTS_PROD
```

### Key Architectural Principles
1. **100% EU Regional Pinning (`europe-west1` Primary + Scoped `europe-west4` PSC Exception per `ADR-019`)**: Every workload VPC subnet, Cloud Run service/job, Serverless VPC Access connector, Vertex AI endpoint, and Compute Engine runner VM is strictly provisioned in `europe-west1` (Belgium) to comply with Constitution Principle II (Non-Negotiable EU Data Residency). As a strictly scoped technical exception ratified in [ADR-019](../../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md), `snet-hub-sap-ew4`, `na-hub-sap-ew4`, `cr-network-hub-ew4`, `nat-network-hub-sap-ew4`, and `ip-hub-sap-nat-ew4` are provisioned in `europe-west4` (Netherlands) because Google Cloud requires PSC Network Attachments consumed by `EU` multi-region BigQuery `saphana` federated connections to reside in `europe-west4`.
2. **Private Google Access & VPC Flow Logs**: Every subnet enforces `private_ip_google_access = true` (so private workloads and runner VMs reach `*.googleapis.com` over Google's backbone without public IPs) and enables VPC Flow Logs (`INTERVAL_5_SEC`, `0.5` sampling, `INCLUDE_ALL_METADATA`) for security auditing (Checkov `CKV_GCP_26`, `CKV_GCP_74`).
3. **Zero Public IP Posture**: Neither the self-hosted Azure DevOps runner VM (`vm-ado-runner-shared-01`) nor any Serverless VPC workload exposes a public IPv4 address. All outbound internet traffic (e.g., to `dev.azure.com` for pipeline polling) traverses Cloud NAT (`nat-shared-services-ew1` / `nat-network-hub-ew1`).
4. **Shared VPC Host Readiness (`enable_shared_vpc_host`)**: `ssg-prj-networking-hub` provisions `google_compute_shared_vpc_host_project.network_hub` gated by `var.enable_shared_vpc_host` so project-scoped CI runs succeed prior to organization-level `roles/compute.xpnAdmin` delegation and can flip to full Shared VPC host mode with a single variable toggle.

---

## 2. Non-Overlapping Subnet CIDR Allocation Table (`10.200.0.0/16`)

The platform reserves the **`10.200.0.0/16`** address space across the GCP estate, partitioned into deterministic **`/20`** (`4,096` IPs) tier blocks so that no two environments or tiers ever overlap when attached via Shared VPC or VPC Network Peering:

| Tier / GCP Project | Project Number | Reserved `/20` Supernet | Subnet Name | Allocated CIDR | Region | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`ssg-prj-networking-hub`** | `391212045651` | `10.200.0.0/20` | `snet-hub-transit-ew1` | `10.200.0.0/24` | `europe-west1` | Central transit subnet, Cloud VPN / Interconnect BGP termination to on-premises SAP ECC, Cloud DNS forwarding. |
| **`ssg-prj-shared-services`** | `243605214768` | `10.200.16.0/20` | `snet-shared-runners-ew1` | `10.200.16.0/24` | `europe-west1` | Self-hosted Azure DevOps runner VM (`vm-ado-runner-shared-01`) and shared operational tooling. |
| **`ssg-prj-data-dev`** | — | `10.200.32.0/20` | `snet-data-dev-ew1`<br>`snet-data-dev-vpc-conn` | `10.200.32.0/24`<br>`10.200.33.0/28` | `europe-west1` | Dev SAP extraction Cloud Run Jobs and Serverless VPC Access connector. |
| **`ssg-prj-data-prod`** | — | `10.200.48.0/20` | `snet-data-prod-ew1`<br>`snet-data-prod-vpc-conn` | `10.200.48.0/24`<br>`10.200.49.0/28` | `europe-west1` | Prod SAP extraction Cloud Run Jobs and Serverless VPC Access connector. |
| **`ssg-prj-agents-dev`** | — | `10.200.64.0/20` | `snet-agents-dev-ew1`<br>`snet-agents-dev-vpc-conn` | `10.200.64.0/24`<br>`10.200.65.0/28` | `europe-west1` | Dev Vertex AI Reasoning Engines and FastMCP Cloud Run v2 services. |
| **`ssg-prj-agents-prod`** | — | `10.200.80.0/20` | `snet-agents-prod-ew1`<br>`snet-agents-prod-vpc-conn`<br>`snet-agents-prod-swg` | `10.200.80.0/24`<br>`10.200.81.0/28`<br>`10.200.82.0/23` | `europe-west1` | Prod Vertex AI Reasoning Engines, FastMCP Cloud Run v2 services, and Secure Web Gateway (`ssg-agent-gateway`) proxy subnet. |
| **`ssg-prj-networking-hub`** *(SAP Datasphere PSC Egress)* | `391212045651` | `10.200.96.0/20` | `snet-hub-sap-ew4` | `10.200.96.0/24` | `europe-west4` | Dedicated PSC Network Attachment (`na-hub-sap-ew4`) and deterministic `MANUAL_ONLY` Cloud NAT (`nat-network-hub-sap-ew4` -> `ip-hub-sap-nat-ew4`) egress subnet for `EU` multi-region BigQuery `saphana` federated connections to SAP Datasphere (`ADR-019`). |
| *Unallocated Expansion* | — | `10.200.112.0/20` – `10.200.224.0/19` | *Reserved* | `10.200.112.0/20+` | `europe-west1` | Reserved for future Private Service Connect (PSC) endpoints, AlloyDB/Cloud SQL instances, or additional domain spokes. |

---

## 3. Baseline Firewall & Security Controls

1. **Explicit Default-Deny Ingress (`priority = 65534`)**:
   - Both `vpc-sgb-network-hub` (`fw-network-hub-deny-all-ingress`) and `vpc-sgb-shared-services` (`fw-shared-services-deny-all-ingress`) codify an explicit `INGRESS` deny-all rule for `0.0.0.0/0` in Terraform (`network_hub.tf`, `runner_vm.tf`).
2. **Zero Open SSH/RDP from Internet**:
   - No `0.0.0.0/0` ingress rules on TCP ports `22` or `3389` are permitted. Administrative troubleshooting on `vm-ado-runner-shared-01` uses OS Login (`enable-oslogin = "TRUE"`) over Identity-Aware Proxy (IAP) TCP forwarding (`35.235.240.0/20`) when explicitly required.
3. **Hybrid SAP ECC Connectivity**:
   - On-premises SAP ECC / S/4HANA routes are exchanged dynamically over Cloud Router `cr-network-hub-ew1` (`BGP ASN 64514`) in `ssg-prj-networking-hub` and propagated selectively to authorized extraction and runner subnets.

---

## Related Concepts

- **Deployment View**: [arc42 §07 Deployment View](../07_deployment_view.md)
- **SAP Datasphere `europe-west4` PSC Network Attachment Decision**: [ADR-019](../../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md) (companion BigQuery `sap-datasphere` connection and `sap-datasphere-password` Secret Manager secret managed in `sgb-dp-data-integrations/infra/main.tf`)
- **Access Control & Identity Segregation**: [Platform Identity, Group Taxonomy, and Access Control Architecture](access-control.md)
- **Terraform Implementation**: [`sgb-dp-platform/infra/network_hub.tf`](../../../infra/network_hub.tf) and [`sgb-dp-platform/infra/runner_vm.tf`](../../../infra/runner_vm.tf)
