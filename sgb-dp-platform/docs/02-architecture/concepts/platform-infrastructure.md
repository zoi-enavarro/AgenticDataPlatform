---
type: InfrastructureSpecification
title: Platform Infrastructure Specification
description: Technical baseline for core Google Cloud infrastructure, seven-project hierarchy, VPC networking, Cloud VPN connectivity, and security perimeters.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - networking
  - vpn
  - firewalls
  - gcp-topology
  - terraform
  - infrastructure
timestamp: 2026-09-23T14:05:00Z
---

# Platform Infrastructure Specification

This document details the core cloud infrastructure baseline for the SGB Agentic Data and AI Platform, focusing on project topology, networking, VPN interconnections, and firewall controls.

---

## 1. Seven-Project Google Cloud Topology

To enforce strict security and billing isolation, all platform workloads operate across seven GCP projects in the EU (`europe-west1`, `europe-west3`, `europe-west4`, `EU`):

```text
Google Cloud Organization (SGB-SMIT)
├── Core Shared Services & Networking
│   ├── ssg-prj-shared-services    # WIF pool (ado-pool), runner SAs, self-hosted runner VM
│   └── ssg-prj-networking-hub     # Hub VPC, Cloud VPN to SAP, ew4 PSC Network Attachment
├── Data Platform Projects
│   ├── ssg-prj-data-dev           # Dev Data Platform, Cloud Run extractors, Dataform
│   └── ssg-prj-data-prod          # Prod BigQuery, Dataform pipelines, Knowledge Catalog
├── Agent Platform Projects
│   ├── ssg-prj-agents-dev         # Dev Vertex AI Agent Engine & Cloud Run v2 MCP
│   └── ssg-prj-agents-prod        # Prod Vertex AI Agent Engine & Cloud Run v2 MCP
└── Enterprise Applications Project
    └── ssg-prj-agent-apps-prod    # Gemini Enterprise dev/prod apps, central Agent Gateways
```

---

## 2. Networking Architecture

### A. Virtual Private Cloud (VPC)
- **Primary Region**: `europe-west1` (Belgium, selected for lower GCP regional compute and storage pricing while preserving low network latency and 100% EU data residency).
- **Subnets**: Dedicated subnets for data ingestion runtimes, agent hosting services, and internal endpoints.
- **Private Google Access (PGA)**: Enabled across all platform subnets to ensure Cloud Run Jobs and Dataform communicate with Google APIs (BigQuery, Cloud Storage, Knowledge Catalog) via Google internal backbone routing without traversing the public internet.

### B. Hybrid Connectivity via Cloud VPN
- **On-Premises Interconnect**: High-availability Cloud VPN tunnels (IPsec over BGP) connecting SGB corporate on-premises datacenters (SAP S/4HANA, ECC, file shares) to the data platform VPC.
- **Dynamic Routing**: Managed Cloud Routers exchange routes dynamically, ensuring failover redundancy between dual VPN tunnels.

### C. VPC Firewall Rules & Agent Gateway Egress
- **Ingress Egress Policies**: Default deny-all ingress for unauthenticated external traffic.
- **Ingestion Perimeter**: Cloud Run batch jobs access internal on-premises SAP RFC/REST interfaces exclusively through internal subnet routes.
- **Egress Restrictions**: Agent execution runtimes are constrained to internal VPC egress routes, preventing unauthorized external data exfiltration.
- **Detached Agent Gateway Posture**: Reasoning Engine runtimes in `ssg-prj-agents-dev` and `ssg-prj-agents-prod` run detached (`gateway_attached: false`, [ADR-022](../../03-decisions/ADR-022-agent-gateway-posture.md), superseding [ADR-013](../../03-decisions/ADR-013-detached-agent-gateway-posture.md)) until `AB#54694` closes; only `sgb_contract_agent` retains a protected `dev.canary` attached exception (`AB#53495`).

---

## 3. Infrastructure as Code (Terraform) Standards

- **State Management**: Remote Terraform state files maintained in Cloud Storage buckets with Object Versioning and Customer-Managed Encryption Keys (CMEK).
- **Mandatory FinOps Tagging**: Every provisioned resource must declare four mandatory labels:
  - `environment`: `dev` | `prod`
  - `managed_by`: `terraform`
  - `cost_center`: SGB corporate cost center code
  - `team`: `data-platform` | `agent-engineering`

---

## Related Concepts

- **Repository Layout**: [Decoupled Multi-Repository Architecture](repository-architecture.md)
- **Agent CSV Ingestion**: [Conversational CSV Data Ingestion](agent-csv-ingestion.md)
- **Architecture Dossier**: [Architecture Master Index](../index.md)
