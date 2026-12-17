---
type: Runbook
title: Diagnose and recover cloud networking and hybrid connectivity
description: Step-by-step operational procedures and Cloud Monitoring triage filters for GCP hub networking, SAP Datasphere static egress, VPC firewalls, and target-state hybrid VPN/DNS connectivity.
owner_role: Platform team
skill: sgb-dp-agents/.agents/skills/networking-hybrid-connectivity/SKILL.md (planned)
status: draft
generated:
  by: emerson.navarro
  at: 2026-12-10T11:25:00Z
stale_after: 2027-06-10T00:00:00Z
tags:
  - networking
  - hybrid-connectivity
  - runbook
  - sap-datasphere
  - cloud-nat
  - vpc
  - terraform
---

# Diagnose and recover cloud networking and hybrid connectivity

> **Path Note (AB#56071)**: Under [ADR-025](../../03-decisions/ADR-025-unified-docs-directory-as-single-okf-bundle.md), this runbook resides in `docs/04-governance-operating-model/runbooks/networking-hybrid-connectivity.md` (preserving the `networking-hybrid-connectivity.md` filename from `AB#56071` while matching the `docs/04-governance-operating-model/index.md` title 1-to-1).

## 1. Outcome

Platform engineers (`grp-sgb-platform-engineers@sgb-smit.group`) and SGB-SMIT IT network administrators deterministically isolate the fault domain of a cloud or hybrid connectivity disruption—across `europe-west4` SAP Datasphere static egress (`ADR-019`), `europe-west1` Cloud NAT and VPC firewall baselines, private CI/CD runner access, or target-state hybrid VPN/Interconnect, Serverless VPC Access, and Cloud DNS paths—and either remediate via version-controlled Pull Request in `sgb-dp-platform` or hand off a complete diagnostic evidence bundle to SGB-SMIT IT / SAP Basis.

```mermaid
flowchart TB
    classDef darkBlue fill:#00316C,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef primaryBlue fill:#004899,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef darkTeal fill:#004558,stroke:#00316C,color:#FFFFFF,stroke-width:1.5px;
    classDef teal fill:#007695,stroke:#004558,color:#FFFFFF,stroke-width:1.5px;
    classDef accent fill:#FFFFFF,stroke:#EB6209,stroke-width:1.5px,color:#00316C;
    classDef neutral fill:#F6F6F6,stroke:#555555,stroke-width:1.5px,color:#00316C;

    START["Connectivity Incident or Health Audit"]:::darkBlue
    PATH_Q{"Which path is impacted?"}:::primaryBlue

    DS["3.1 [LIVE] SAP Datasphere<br>europe-west4 PSC + Static NAT"]:::teal
    NAT["3.3 [LIVE] Cloud NAT Egress<br>europe-west1 & europe-west4"]:::teal
    FW["3.5-3.6 [LIVE] VPC Firewalls,<br>PGA & IAP Runner Access"]:::teal
    HYB["3.2 / 3.4 / 3.7 / 3.8 [TARGET-STATE]<br>VPN/BGP, ERP, VPC Conn, DNS"]:::neutral

    GCP_OK{"Fault inside GCP<br>config or quota?"}:::darkTeal
    PR["Remediate via PR in<br>sgb-dp-platform (4-Eyes + Apply_Prod)"]:::primaryBlue
    HANDOFF["Package 6-Field Evidence Bundle<br>Escalate to SGB-SMIT IT / SAP Basis"]:::accent

    START --> PATH_Q
    PATH_Q --> DS
    PATH_Q --> NAT
    PATH_Q --> FW
    PATH_Q --> HYB
    DS --> GCP_OK
    NAT --> GCP_OK
    FW --> GCP_OK
    HYB --> GCP_OK
    GCP_OK -->|"Yes"| PR
    GCP_OK -->|"No (Peer / Allowlist / Corp DNS)"| HANDOFF
```

## 2. Inputs and prerequisites

### 2.1 Operational Parameters

| Input | Live Platform Value | Reference |
| --- | --- | --- |
| `hub_project_id` | `ssg-prj-networking-hub` (`391212045651`) | [`infra/network_hub.tf`](../../../infra/network_hub.tf) |
| `shared_services_project_id` | `ssg-prj-shared-services` (`243605214768`) | [`infra/runner_vm.tf`](../../../infra/runner_vm.tf) |
| `data_dev_project_id` / `data_prod_project_id` | `ssg-prj-data-dev` (`397546924729`) / `ssg-prj-data-prod` (`695863413203`) | [Network Hub Topology](../../02-architecture/concepts/network-hub-topology.md) |
| `agents_dev_project_id` / `agents_prod_project_id` | `ssg-prj-agents-dev` (`203848094741`) / `ssg-prj-agents-prod` (`630363036273`) | [Network Hub Topology](../../02-architecture/concepts/network-hub-topology.md) |
| `primary_region` | `europe-west1` (Belgium) | Constitution Principle II |
| `sap_egress_region` | `europe-west4` (Netherlands — scoped `EU` BigQuery `saphana` PSC exception) | [ADR-019](../../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md) |
| `bq_location` | `EU` (multi-region) | `sgb-dp-data-integrations/infra/main.tf` |

### 2.2 Live vs. Target-State Scope Matrix

Do not mistake architecturally planned components that are not yet provisioned in Terraform for production outages. Verify each path's provisioning status before triaging:

| Path ID | Connectivity Path | Region(s) | Status | Authoritative Source |
| --- | --- | --- | --- | --- |
| `PATH-01` | BigQuery `EU` (`ssg-prj-data-dev` active; `prod` `.tfvars`-gated) -> PSC `na-hub-sap-ew4` -> `nat-network-hub-sap-ew4` (`ip-hub-sap-nat-ew4`) -> SAP Datasphere | `EU`, `europe-west4` | **LIVE** | [`infra/network_hub.tf`](../../../infra/network_hub.tf), `sgb-dp-data-integrations/infra/main.tf` |
| `PATH-02` | `snet-hub-transit-ew1` (`10.200.0.0/24`) / `snet-shared-runners-ew1` (`10.200.16.0/24`) -> `nat-network-hub-ew1` / `nat-shared-services-ew1` & Private Google Access | `europe-west1` | **LIVE** | [`infra/network_hub.tf`](../../../infra/network_hub.tf), [`infra/runner_vm.tf`](../../../infra/runner_vm.tf) |
| `PATH-03` | Operator -> Identity-Aware Proxy (`35.235.240.0/20`) -> `vm-ado-runner-shared-01` (OS Login, zero external IP) | `europe-west1` | **LIVE** (IAP TCP-22 rule verified per check) | [`infra/runner_vm.tf`](../../../infra/runner_vm.tf) |
| `PATH-04` | `vpc-sgb-network-hub` (`cr-network-hub-ew1`, `ASN 64514`) <-> HA Cloud VPN / Interconnect <-> On-Premises SAP ECC / S/4HANA | `europe-west1` | **TARGET-STATE / READINESS TEMPLATE** | Planned on `snet-hub-transit-ew1`; `enable_shared_vpc_host = false` in [`infra/environments/prod.tfvars`](../../../infra/environments/prod.tfvars) |
| `PATH-05` | Cloud Run / MCP services -> Serverless VPC Access Connector -> VPC | `europe-west1` | **TARGET-STATE / READINESS TEMPLATE** | `sgb-dp-mcp/infra/modules/mcp-runtime/main.tf` (`create_vpc_connector = false`) |
| `PATH-06` | `vpc-sgb-network-hub` <-> Cloud DNS Forwarding / Peering <-> SGB Corporate Active Directory DNS | `europe-west1` / Global | **TARGET-STATE / READINESS TEMPLATE** | Planned in [Network Hub Topology](../../02-architecture/concepts/network-hub-topology.md) |

### 2.3 Required Access & Guardrails

- **Identity**: Authenticate exclusively with an official SGB corporate account (`@sgb-smit.group` or `@sgb-trafo.de`); external vendor domain accounts are strictly prohibited.
- **Read-only diagnostic IAM**:
  - Cloud Logging & Monitoring queries: Membership in `grp-sgb-platform-engineers@sgb-smit.group` (`roles/logging.viewer`, `roles/monitoring.viewer`).
  - Compute VPC, NAT, Router, PSC, and VM inspection (`gcloud compute ...`): Requires `roles/compute.networkViewer` (or `roles/compute.viewer`) on `ssg-prj-networking-hub` and `ssg-prj-shared-services` (not currently included in baseline `platform_engineers_roles`).
  - BigQuery `saphana` connection inspection (`bq show`): Requires `roles/bigquery.connectionViewer` (or `roles/bigquery.admin` / data-engineer access) on `ssg-prj-data-dev` / `ssg-prj-data-prod`.
  - `PATH-03` IAP SSH: Requires `roles/iap.tunnelResourceAccessor` and `roles/compute.osLogin` / `roles/compute.osAdminLogin`.
- **Zero-trust / EU residency guardrails**: Never attach public IPv4 addresses to VMs, never recommend `0.0.0.0/0` ingress allow rules on TCP `22`/`3389`, never create non-EU fallback routing, and never perform unrecorded console mutations—all persistent changes must flow through `sgb-dp-platform` Pull Requests and Azure Pipelines `Apply_Prod`.
- **Authoritative references**:
  - [Network-Hub & Shared VPC Hub-and-Spoke Topology](../../02-architecture/concepts/network-hub-topology.md) (`10.200.0.0/16` CIDR plan)
  - [ADR-019: SAP Datasphere `europe-west4` Network Attachment](../../03-decisions/ADR-019-sap-datasphere-ew4-network-attachment.md)
  - [ADR-021: Operational Runbooks and Incident Playbook Framework](../../03-decisions/ADR-021-sow-documentation-handover-and-operational-playbook-framework.md)

## 3. Steps

### 3.1 `[LIVE]` SAP Datasphere Federated Connectivity & `europe-west4` Static NAT / PSC Egress (`PATH-01`)

Use this sequence when `EU` multi-region BigQuery federated queries (`EXTERNAL_QUERY`) or `dlt` ingestion jobs targeting SAP Datasphere fail with connection timeouts, TLS/TCP `443` rejections, or PSC attachment errors.

1. **Resolve the live static external egress IP (`ip-hub-sap-nat-ew4`) dynamically** (current baseline: `34.34.91.81`):

   ```bash
   gcloud compute addresses describe ip-hub-sap-nat-ew4 \
     --project=ssg-prj-networking-hub \
     --region=europe-west4 \
     --format="table(name,address,status,addressType,networkTier)"
   ```

   - **Healthy output**: `status = IN_USE`, `addressType = EXTERNAL`, `networkTier = PREMIUM`, and `address` matches the IP allowlisted in SAP Datasphere Trusted IPs (baseline `34.34.91.81`).
   - **Fault indicator**: `status != IN_USE` or an unallocated/changed address means `nat-network-hub-sap-ew4` is not bound to the expected static IP.

2. **Verify the `europe-west4` `MANUAL_ONLY` Cloud NAT mapping on `cr-network-hub-ew4`**:

   ```bash
   gcloud compute routers nats describe nat-network-hub-sap-ew4 \
     --router=cr-network-hub-ew4 \
     --region=europe-west4 \
     --project=ssg-prj-networking-hub \
     --format="yaml(name,natIpAllocateOption,natIps,sourceSubnetworkIpRangesToNat,subnetworks,logConfig)"

   gcloud compute routers get-nat-mapping-info cr-network-hub-ew4 \
     --region=europe-west4 \
     --project=ssg-prj-networking-hub \
     --nat-name=nat-network-hub-sap-ew4
   ```

   - **Healthy output**: `natIpAllocateOption: MANUAL_ONLY`, `natIps` points to `ip-hub-sap-nat-ew4`, `subnetworks` covers `snet-hub-sap-ew4` (`10.200.96.0/24`), and `logConfig.filter = ALL`.
   - **Fault indicator**: `AUTO_ONLY` allocation, missing `natIps`, or exhausted NAT port mappings.

3. **Verify the `ACCEPT_MANUAL` Private Service Connect Network Attachment (`na-hub-sap-ew4`)**:

   ```bash
   gcloud compute network-attachments describe na-hub-sap-ew4 \
     --region=europe-west4 \
     --project=ssg-prj-networking-hub \
     --format="yaml(name,connectionPreference,subnetworks,producerAcceptLists,connectionEndpoints)"
   ```

   - **Healthy output**: `connectionPreference: ACCEPT_MANUAL`, `subnetworks` references `snet-hub-sap-ew4`, `producerAcceptLists` includes `ssg-prj-data-dev`, `ssg-prj-data-prod`, and the BigQuery Connection service tenant project, and `connectionEndpoints` shows `status: ACCEPTED`.
   - **Fault indicator**: Missing consumer project in `producerAcceptLists` or `connectionEndpoints[].status` showing `PENDING` or `REJECTED`.

4. **Verify the `EU` BigQuery `saphana` external connection configuration**:

   ```bash
   bq show --format=prettyjson --connection --project_id=ssg-prj-data-dev --location=EU sap-datasphere
   ```

   *(For `ssg-prj-data-prod`, check `enable_sap_datasphere_connection` in `sgb-dp-data-integrations/infra/environments/prod.tfvars` before diagnosing a missing connection as an outage.)*

   - **Healthy output**: `connectorId: saphana`, `hostPort` set to `843e8c3d-a5a8-4981-b640-243592a33536.hna2.prod-eu10.hanacloud.ondemand.com:443`, and `privateServiceConnect.networkAttachment` equals `projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4`.
   - **Fault indicator**: Empty `networkAttachment` or wrong region/URI. Note: BigQuery `EXTERNAL_QUERY` failures when steps 1–4 are healthy typically indicate an IP allowlist mismatch on the SAP Datasphere tenant or expired credentials in Secret Manager (`sap-datasphere-password`)—package the Section 3.9 Escalation Evidence Checklist and coordinate with SAP Datasphere / SAP Basis administrators.

---

### 3.2 `[TARGET-STATE / READINESS TEMPLATE]` On-Premises SAP ERP Hybrid Reachability (`PATH-04`)

> **Provisioning Notice**: `vpc-sgb-network-hub`, `snet-hub-transit-ew1` (`10.200.0.0/24`), and `cr-network-hub-ew1` (`ASN 64514`) are **LIVE**, whereas Shared VPC host attachment (`enable_shared_vpc_host = false` in `infra/environments/prod.tfvars`) and on-premises Cloud VPN / Interconnect tunnels to SGB corporate data centers are **TARGET-STATE** awaiting organization-level `roles/compute.xpnAdmin` delegation and SGB-SMIT IT link provisioning.

1. **Inspect `vpc-sgb-network-hub` routing mode and transit subnet (`[LIVE]` baseline)**:

   ```bash
   gcloud compute networks describe vpc-sgb-network-hub \
     --project=ssg-prj-networking-hub \
     --format="yaml(name,routingConfig.routingMode,subnetworks)"

   gcloud compute routes list \
     --project=ssg-prj-networking-hub \
     --filter="network~vpc-sgb-network-hub" \
     --format="table(name,destRange,nextHopGateway,nextHopVpnTunnel,nextHopIp,priority)"
   ```

   - **Healthy output**: `routingMode: GLOBAL` (required so dynamic routes learned in `europe-west1` propagate across regions) and `snet-hub-transit-ew1` (`10.200.0.0/24`) present.

2. **Inspect Shared VPC host and spoke attachment readiness (`[TARGET-STATE]`)**:

   ```bash
   gcloud compute shared-vpc get-host-project ssg-prj-networking-hub \
     --format="yaml(name,xpnProjectStatus)"
   ```

   - **Current state (`enable_shared_vpc_host = false`)**: Returns `{}` (not yet enabled as a Shared VPC host) until org-level `roles/compute.xpnAdmin` is granted and enabled via PR.
   - **Target-state healthy output**: `xpnProjectStatus: HOST`, and `gcloud compute shared-vpc list-associated-resources ssg-prj-networking-hub` lists authorized service projects (`ssg-prj-data-dev`, `ssg-prj-data-prod`, `ssg-prj-agents-dev`, `ssg-prj-agents-prod`, `ssg-prj-shared-services`).

3. **Verify dynamic routes to on-premises SAP ECC / S/4HANA CIDR prefixes (`[TARGET-STATE]`)**:

   ```bash
   gcloud compute routers get-status cr-network-hub-ew1 \
     --region=europe-west1 \
     --project=ssg-prj-networking-hub \
     --format="yaml(result.bestRoutes,result.bestRoutesForRouter)"
   ```

   - **Target-state healthy output**: `bestRoutes` contains the expected on-premises SAP ERP destination CIDR prefixes via the active VPN/Interconnect next hops with no asymmetric or conflicting RFC 1918 overlaps against `10.200.0.0/16`.
   - **Escalation boundary**: If GCP advertises `10.200.0.0/16` (or active spoke `/20` blocks) and receives no on-premises SAP prefixes—or traffic leaves GCP cleanly without return packets—compile the Section 3.9 Escalation Evidence Checklist and escalate to SGB-SMIT IT Network Administration.

---

### 3.3 `[LIVE]` Cloud NAT Egress Monitoring & Port/Drop Triage (`PATH-02`, `SIG-01`, `SIG-03`)

Use this procedure when outbound connections from `vm-ado-runner-shared-01` (e.g., to `dev.azure.com`), hub workloads, or SAP Datasphere BigQuery connections fail intermittently or drop packets.

1. **Inspect Cloud NAT runtime status across `europe-west1` and `europe-west4`**:

   ```bash
   # Network Hub (europe-west1 general transit)
   gcloud compute routers get-status cr-network-hub-ew1 \
     --region=europe-west1 \
     --project=ssg-prj-networking-hub \
     --format="yaml(result.natStatus)"

   # Network Hub (europe-west4 SAP Datasphere deterministic NAT)
   gcloud compute routers get-status cr-network-hub-ew4 \
     --region=europe-west4 \
     --project=ssg-prj-networking-hub \
     --format="yaml(result.natStatus)"

   # Shared Services (europe-west1 ADO Runner NAT)
   gcloud compute routers get-status cr-shared-services-ew1 \
     --region=europe-west1 \
     --project=ssg-prj-shared-services \
     --format="yaml(result.natStatus)"
   ```

   - **Healthy output**: Each `natStatus` entry lists active `autoAllocatedNatIps` (`AUTO_ONLY` in `ew1`) or `userAllocatedNatIps` (`ip-hub-sap-nat-ew4` in `ew4`) and `minExtraNatIpsNeeded: 0`.
   - **Fault indicator**: `minExtraNatIpsNeeded > 0` or `numVmEndpointsWithNatMappings` exceeding port capacity indicates SNAT port exhaustion.

2. **Query Cloud NAT logs for dropped packets or allocation failures (`SIG-01`)**:

   ```bash
   # Hub NAT logs (europe-west4 filter=ALL; europe-west1 filter=ERRORS_ONLY)
   gcloud logging read \
     'resource.type="nat_gateway" AND (jsonPayload.allocation_status!="OK" OR jsonPayload.gateway_name="nat-network-hub-sap-ew4")' \
     --project=ssg-prj-networking-hub \
     --freshness=2h \
     --limit=50 \
     --format="table(timestamp,resource.labels.gateway_name,jsonPayload.allocation_status,jsonPayload.connection.dest_ip,jsonPayload.connection.dest_port)"

   # Shared Services Runner NAT errors
   gcloud logging read \
     'resource.type="nat_gateway" AND resource.labels.gateway_name="nat-shared-services-ew1" AND jsonPayload.allocation_status!="OK"' \
     --project=ssg-prj-shared-services \
     --freshness=2h \
     --limit=50 \
     --format="table(timestamp,jsonPayload.allocation_status,jsonPayload.connection.dest_ip,jsonPayload.connection.dest_port)"
   ```

   - **Healthy output**: Zero rows with `allocation_status != "OK"`.

3. **Cloud Monitoring metric filters (Documentation-Only Reference — `FR-004`)**:

   Use these Cloud Monitoring metric types in Metrics Explorer on `ssg-prj-networking-hub` and `ssg-prj-shared-services` (platform-wide alerting channels are managed separately under `010-platform-alerts` / `infra/monitoring.tf`):

   | Metric Type (`router.googleapis.com`) | Resource Filter | Healthy Baseline | Fault Threshold |
   | --- | --- | --- | --- |
   | `router.googleapis.com/nat/nat_allocation_failed` | `gateway_name` in (`nat-network-hub-ew1`, `nat-network-hub-sap-ew4`, `nat-shared-services-ew1`) | `0` (`false`) | `> 0` (`true`) for >= 1 min |
   | `router.googleapis.com/nat/dropped_sent_packets_count` | Same gateways above | `0` packets/s | Any sustained `> 0` packets/s |
   | `router.googleapis.com/nat/port_usage` vs. `allocated_ports` | Same gateways above | `< 75%` of `allocated_ports` | `>= 80%` utilization |

---

### 3.4 `[TARGET-STATE / READINESS TEMPLATE]` Hybrid Cloud VPN / Interconnect Tunnel Health, BGP Peering & Alert Filters (`SIG-04`)

> **Provisioning Notice**: No Cloud VPN gateways/tunnels or Cloud Interconnect attachments exist in live Terraform yet; execute these steps once SGB-SMIT IT provisions the hybrid links terminating on `cr-network-hub-ew1` (`ASN 64514`).

1. **Inspect Cloud VPN tunnels and HA peer status (`[TARGET-STATE]`)**:

   ```bash
   gcloud compute vpn-tunnels list \
     --project=ssg-prj-networking-hub \
     --regions=europe-west1 \
     --format="table(name,status,detailedStatus,peerIp,router)"

   gcloud compute vpn-tunnels describe <tunnel-name> \
     --region=europe-west1 \
     --project=ssg-prj-networking-hub \
     --format="yaml(name,status,detailedStatus,ikeVersion,localTrafficSelector,remoteTrafficSelector)"
   ```

   - **Target-state healthy output**: Both redundant HA tunnels report `status: ESTABLISHED` and `detailedStatus: Tunnel is up and running.`
   - **Fault indicator**: `NO_INCOMING_PKTS`, `NEGOTIATION_FAILURE`, or `WAITING_FOR_FULL_CONFIG` (check IKEv2 PSK, peer public IP, and on-premises UDP `500`/`4500` & ESP firewall permits with SGB-SMIT IT).

2. **Inspect Cloud Interconnect VLAN attachments (if Interconnect is used alongside or instead of HA VPN, `[TARGET-STATE]`)**:

   ```bash
   gcloud compute interconnects attachments list \
     --project=ssg-prj-networking-hub \
     --regions=europe-west1 \
     --format="table(name,state,operationalStatus,bandwidth,vlanTag8021q,router)"
   ```

   - **Target-state healthy output**: `state: ACTIVE` and `operationalStatus: OS_UP`.

3. **Inspect BGP peering session state on `cr-network-hub-ew1` (`[TARGET-STATE]`)**:

   ```bash
   gcloud compute routers get-status cr-network-hub-ew1 \
     --region=europe-west1 \
     --project=ssg-prj-networking-hub \
     --format="yaml(result.bgpPeerStatus)"
   ```

   - **Target-state healthy output**: Every configured BGP peer reports `status: UP`, `state: Established`, `numLearnedRoutes > 0`, and expected `advertisedRoutes` matching `10.200.0.0/16` (or authorized spoke prefixes).

4. **Cloud Monitoring metric filters for hybrid link & BGP alerting (`FR-004` Reference Only, `[TARGET-STATE]`)**:

   | Signal | Metric Type | Healthy Baseline | Recommended Alert Condition |
   | --- | --- | --- | --- |
   | VPN Tunnel Status | `vpn.googleapis.com/network/tunnel_established` | `1` (`true`) on all HA tunnels | `== 0` for `2 minutes` |
   | VPN Packet Drops | `vpn.googleapis.com/network/dropped_received_packets_count` / `dropped_sent_packets_count` | `0` | Sustained `> 0` with IKE/MTU errors |
   | Interconnect Link | `interconnect.googleapis.com/network/attachment/operational_status` | `1` (`OS_UP`) | `== 0` for `1 minute` |
   | BGP Session Up | `router.googleapis.com/bgp/session_up` | `1` (`true`) on all peers | `== 0` for `2 minutes` |
   | Learned Prefix Count | `router.googleapis.com/bgp/received_routes_count` | Matches expected SAP ERP prefix count | Drops to `0` or unexpected delta |

   When live alerting is enabled in `infra/monitoring.tf` (tracked separately under `010-platform-alerts`), route notifications to the shared EU Platform Alerts channel (`google-chat-platform-alerts-webhook-url` in `ssg-prj-shared-services`) and link alerts directly back to this section.

---

### 3.5 `[LIVE]` VPC Firewall Precedence, Flow/Firewall Logs & Private Google Access Triage (`SIG-02`)

Use this procedure when workloads or runners experience unexpected connection drops, blocked internal traffic, or failed calls to Google APIs (`*.googleapis.com`).

1. **Audit firewall rule precedence on `vpc-sgb-network-hub` and `vpc-sgb-shared-services`**:

   ```bash
   gcloud compute firewall-rules list \
     --project=ssg-prj-networking-hub \
     --sort-by=priority \
     --format="table(name,network,direction,priority,sourceRanges.list(),destinationRanges.list(),denied[].map().firewall_rule().list(),allowed[].map().firewall_rule().list())"

   gcloud compute firewall-rules list \
     --project=ssg-prj-shared-services \
     --sort-by=priority \
     --format="table(name,network,direction,priority,sourceRanges.list(),destinationRanges.list(),denied[].map().firewall_rule().list(),allowed[].map().firewall_rule().list())"
   ```

   - **Healthy output**: `fw-network-hub-deny-all-ingress` and `fw-shared-services-deny-all-ingress` exist at `priority: 65534` (`INGRESS`, `0.0.0.0/0`, `deny: all`), and **zero** rules permit `0.0.0.0/0` on TCP `22` or `3389`.
   - **Fault indicator**: Traffic matching `priority = 65534` without a higher-priority scoped allow rule (lower priority integer) will be dropped.

2. **Verify Private Google Access (PGA) and VPC Flow Logs across all provisioned subnets**:

   ```bash
   gcloud compute networks subnets list \
     --project=ssg-prj-networking-hub \
     --format="table(name,region,ipCidrRange,privateIpGoogleAccess,enableFlowLogs)"

   gcloud compute networks subnets list \
     --project=ssg-prj-shared-services \
     --format="table(name,region,ipCidrRange,privateIpGoogleAccess,enableFlowLogs)"
   ```

   - **Healthy output**: `snet-hub-transit-ew1` (`10.200.0.0/24`), `snet-hub-sap-ew4` (`10.200.96.0/24`), and `snet-shared-runners-ew1` (`10.200.16.0/24`) all show `privateIpGoogleAccess: True` and `enableFlowLogs: True`.

3. **Query VPC Flow Logs and Firewall Logs for dropped traffic (`SIG-02`)**:

   ```bash
   # Firewall deny hits (only populated for rules with logging enabled)
   gcloud logging read \
     'resource.type="gce_subnetwork" AND logName:"compute.googleapis.com%2Ffirewall" AND jsonPayload.disposition="DENIED"' \
     --project=ssg-prj-networking-hub \
     --freshness=1h \
     --limit=50 \
     --format="table(timestamp,jsonPayload.rule_details.reference,jsonPayload.connection.src_ip,jsonPayload.connection.dest_ip,jsonPayload.connection.dest_port)"

   # VPC Flow Logs for a specific source/destination IP
   gcloud logging read \
     'resource.type="gce_subnetwork" AND logName:"compute.googleapis.com%2Fvpc_flows" AND (jsonPayload.connection.src_ip="<SRC_IP>" OR jsonPayload.connection.dest_ip="<DEST_IP>")' \
     --project=ssg-prj-networking-hub \
     --freshness=1h \
     --limit=50 \
     --format="table(timestamp,jsonPayload.connection.src_ip,jsonPayload.connection.dest_ip,jsonPayload.connection.dest_port,jsonPayload.bytes_sent)"
   ```

   *(Substitute `--project=ssg-prj-shared-services` when triaging `vm-ado-runner-shared-01` subnet `10.200.16.0/24`.)*

---

### 3.6 `[LIVE]` Identity-Aware Private Access to Shared CI/CD Runner (`PATH-03`)

Use this procedure when an engineer must inspect the self-hosted Azure DevOps runner (`vm-ado-runner-shared-01`) without exposing a public IPv4 address.

1. **Confirm zero external IP posture and OS Login enforcement on `vm-ado-runner-shared-01`**:

   ```bash
   gcloud compute instances describe vm-ado-runner-shared-01 \
     --zone=europe-west1-b \
     --project=ssg-prj-shared-services \
     --format="yaml(name,status,networkInterfaces[0].networkIP,networkInterfaces[0].accessConfigs,metadata.items)"
   ```

   - **Healthy output**: `status: RUNNING`, `networkIP` inside `10.200.16.0/24`, `accessConfigs` omitted/empty (zero public IP), `enable-oslogin = "TRUE"`, `block-project-ssh-keys = "TRUE"`, and `serial-port-enable = "FALSE"`.

2. **Check whether an IAP TCP-22 allow rule (`35.235.240.0/20`) exists above `priority = 65534`**:

   ```bash
   gcloud compute firewall-rules list \
     --project=ssg-prj-shared-services \
     --filter="direction=INGRESS" \
     --sort-by=priority \
     --format="table(name,network,priority,sourceRanges.list(),allowed[].map().firewall_rule().list(),denied[].map().firewall_rule().list(),targetTags.list())"
   ```

   - **Important baseline note**: `infra/runner_vm.tf` intentionally defines `fw-shared-services-deny-all-ingress` (`priority = 65534`, `0.0.0.0/0`) with no persistent SSH allow rule. If no higher-priority allow rule (`priority < 65534`, `sourceRanges` containing `35.235.240.0/20`, `tcp:22`) appears above `fw-shared-services-deny-all-ingress`, IAP SSH will time out until a scoped IAP allow rule (`source_ranges = ["35.235.240.0/20"]`, `tcp:22`, priority `< 65534`, scoped to `vm-ado-runner-shared-01`) is approved and applied via a Pull Request in `sgb-dp-platform`. **Never** open `0.0.0.0/0` TCP `22`.

3. **Connect exclusively via Identity-Aware Proxy (IAP) tunnel**:

   ```bash
   gcloud compute ssh vm-ado-runner-shared-01 \
     --zone=europe-west1-b \
     --project=ssg-prj-shared-services \
     --tunnel-through-iap
   ```

---

### 3.7 `[TARGET-STATE / READINESS TEMPLATE]` Serverless VPC Access Connectors (`PATH-05`, `SIG-05`)

> **Provisioning Notice**: `sgb-dp-mcp/infra/modules/mcp-runtime/main.tf` supports optional `google_vpc_access_connector.connector` attachment, but `create_vpc_connector` is currently `false` in both `dev.tfvars` and `prod.tfvars`. Execute these checks for any service where a connector is enabled.

1. **Verify connector activation in workload `.tfvars` and inspect connector state (`[TARGET-STATE]`)**:

   ```bash
   gcloud compute networks vpc-access connectors list \
     --region=europe-west1 \
     --project=<agents-or-data-project-id> \
     --format="table(name,network,ipCidrRange,state,minInstances,maxInstances,machineType)"

   gcloud compute networks vpc-access connectors describe <connector-name> \
     --region=europe-west1 \
     --project=<agents-or-data-project-id>
   ```

   - **Target-state healthy output**: `state: READY`, `ipCidrRange` matches the dedicated `/28` connector subnet in `10.200.0.0/16` (e.g., `10.200.33.0/28`, `10.200.49.0/28`, `10.200.65.0/28`, `10.200.81.0/28`), and `minInstances` / `maxInstances` stay within capacity bounds.

2. **Check Cloud Run service VPC egress attachment and Cloud Monitoring metrics (`[TARGET-STATE]`)**:

   ```bash
   gcloud run services describe <service-name> \
     --region=europe-west1 \
     --project=<agents-or-data-project-id> \
     --format="yaml(spec.template.metadata.annotations)"
   ```

   Monitor `vpcaccess.googleapis.com/connector/sent_packets_count`, `vpcaccess.googleapis.com/connector/dropped_packets_count` (fault if `> 0`), and `vpcaccess.googleapis.com/connector/active_instances` (fault if pinned at `maxInstances`).

---

### 3.8 `[TARGET-STATE / READINESS TEMPLATE]` Hybrid Cloud DNS Peering, Forwarding Zones & Inbound/Outbound Resolution (`PATH-06`, `SIG-06`)

> **Provisioning Notice**: Corporate DNS forwarding zones and inbound Cloud DNS server policies are architecturally defined on `vpc-sgb-network-hub` (`snet-hub-transit-ew1`) and awaiting SGB-SMIT IT corporate DNS peer configuration.

1. **Inspect private, forwarding, and peering Cloud DNS zones (`[TARGET-STATE]`)**:

   ```bash
   gcloud dns managed-zones list \
     --project=ssg-prj-networking-hub \
     --format="table(name,dnsName,visibility,forwardingConfig.targetNameServers.ipv4Address.list(),peeringConfig.targetNetwork.networkUrl)"

   gcloud dns policies list \
     --project=ssg-prj-networking-hub \
     --format="table(name,enableInboundForwarding,enableLogging,networks.networkUrl.list())"
   ```

   - **Target-state healthy output**:
     - *Outbound corporate resolution*: Private forwarding zone for internal corporate domains (e.g., SGB AD/SAP hostnames) is bound to `vpc-sgb-network-hub` (and attached spokes) and targets SGB corporate DNS server IPs via private routing (`PRIVATE` forwarding path).
     - *Inbound corporate-to-GCP resolution*: A DNS server policy on `vpc-sgb-network-hub` has `enableInboundForwarding: True` and `enableLogging: True`, exposing the `35.199.192.0/19` inbound forwarder range across the hybrid link.

2. **Test resolution and query Cloud DNS logs for `SERVFAIL` / `REFUSED` (`SIG-06`, `[TARGET-STATE]`)**:

   ```bash
   # From vm-ado-runner-shared-01 (via IAP) or a hub-attached diagnostic host
   dig +time=3 +tries=1 <internal-sap-hostname>

   # Cloud DNS query failure logs
   gcloud logging read \
     'resource.type="dns_query" AND jsonPayload.responseCode!="NOERROR"' \
     --project=ssg-prj-networking-hub \
     --freshness=1h \
     --limit=50 \
     --format="table(timestamp,jsonPayload.queryName,jsonPayload.queryType,jsonPayload.responseCode,jsonPayload.sourceIP)"
   ```

   - **Fault indicator**: `SERVFAIL` or timeouts on outbound forwarding indicate unreachable corporate DNS servers over the hybrid link or missing corporate firewall permits on UDP/TCP `53`; `REFUSED` indicates DNS server ACL rejection on the corporate resolver. Monitor `dns.googleapis.com/query/response_count` grouped by `response_code` (`SERVFAIL`/`REFUSED > 0`).

---

### 3.9 Cross-Team Escalation Evidence Checklist (`SGB-SMIT IT` / `SAP Basis`)

Before escalating a hybrid connectivity incident to SGB-SMIT IT Network Administration or SAP Basis, capture and attach all six required evidence fields to the incident ticket:

| Required Field | What to Include | Command / Source |
| --- | --- | --- |
| **1. Incident Timestamp (UTC & CET/CEST)** | Exact start time and duration of failures | Failing BigQuery / Cloud Run / pipeline job log |
| **2. Source & Destination** | Source GCP project, subnet CIDR (`10.200.x.x`), destination hostname/IP, and TCP/UDP port | [Network Hub Topology](../../02-architecture/concepts/network-hub-topology.md) |
| **3. Cloud Egress / PSC Verdict** | `na-hub-sap-ew4` state, `nat-network-hub-sap-ew4` mapping status, and live `ip-hub-sap-nat-ew4` IP | Section 3.1 steps 1–3 (`gcloud compute ...`) |
| **4. Hybrid Tunnel / BGP Verdict** | Tunnel `ESTABLISHED` state, BGP peer state, and advertised/learned prefixes *(when live)* | Section 3.4 steps 1–3 (`cr-network-hub-ew1`) |
| **5. DNS Resolution Verdict** | `dig` output and Cloud DNS `responseCode` (`NOERROR` / `SERVFAIL` / `REFUSED`) *(when applicable)* | Section 3.8 step 2 |
| **6. Firewall & Flow Log Verdict** | Confirmation that no GCP `DENIED` firewall/NAT drop occurred on the flow | Section 3.3 step 2 & Section 3.5 step 3 |

## 4. Verification

Execute the following consolidated read-only checks to confirm live hub/shared-services health (`[LIVE]` baseline) or target-state readiness after a change or incident recovery:

1. **Verify `[LIVE]` `europe-west4` SAP Datasphere static egress (`PATH-01`)**:

   ```bash
   gcloud compute addresses describe ip-hub-sap-nat-ew4 --region=europe-west4 --project=ssg-prj-networking-hub --format="value(address,status)"
   gcloud compute network-attachments describe na-hub-sap-ew4 --region=europe-west4 --project=ssg-prj-networking-hub --format="value(connectionPreference,connectionEndpoints[].status)"
   bq show --format=prettyjson --connection --project_id=ssg-prj-data-dev --location=EU sap-datasphere
   ```

   Expected: `ip-hub-sap-nat-ew4` reports `IN_USE`, `na-hub-sap-ew4` reports `ACCEPT_MANUAL` with `ACCEPTED` endpoints, and `sap-datasphere` references `na-hub-sap-ew4`.

2. **Verify `[LIVE]` `europe-west1` NAT, firewall baseline, and private runner posture (`PATH-02`, `PATH-03`)**:

   ```bash
   gcloud compute routers get-status cr-network-hub-ew1 --region=europe-west1 --project=ssg-prj-networking-hub --format="yaml(result.natStatus)"
   gcloud compute routers get-status cr-shared-services-ew1 --region=europe-west1 --project=ssg-prj-shared-services --format="yaml(result.natStatus)"
   gcloud compute firewall-rules list --project=ssg-prj-networking-hub --filter="priority=65534" --format="table(name,direction,priority)"
   gcloud compute instances describe vm-ado-runner-shared-01 --zone=europe-west1-b --project=ssg-prj-shared-services --format="value(status,networkInterfaces[0].accessConfigs)"
   ```

   Expected: NAT gateways report `minExtraNatIpsNeeded: 0`, `fw-network-hub-deny-all-ingress` sits at `priority: 65534`, and `vm-ado-runner-shared-01` reports `RUNNING` with empty `accessConfigs`.

3. **Target-State Activation Gate (`[TARGET-STATE]` paths `PATH-04`–`PATH-06`)**:
   Whenever Cloud VPN/Interconnect tunnels, Shared VPC host activation (`enable_shared_vpc_host = true`), MCP VPC connectors (`create_vpc_connector = true`), or Cloud DNS forwarding zones are deployed via Terraform PR, run the corresponding Section `3.2`, `3.4`, `3.7`, or `3.8` checks and update that subsection's badge in this runbook from `[TARGET-STATE / READINESS TEMPLATE]` to `[LIVE]` in a follow-up PR.

## 5. Rollback

1. **Revert configuration changes strictly via Pull Request in `sgb-dp-platform`**:
   If a troubleshooting or remediation PR (such as adding a scoped firewall rule, toggling `enable_shared_vpc_host`, or modifying NAT/PSC configuration) causes regressions:

   ```bash
   git checkout main && git pull origin main
   git checkout -b revert/networking-AB-<work_item_id>
   git revert <commit_sha>
   git push -u origin revert/networking-AB-<work_item_id>
   ```

   Open a Pull Request targeting `main` in `sgb-dp-platform`, obtain four-eyes peer review approval (`requesterCannotBeApprover: true`), and approve `Apply_Prod` in Azure Pipelines.

2. **Zero-Trust Emergency Guardrails**:
   - **Never** leave temporary IAP SSH allow rules, public IPv4 `access_config` blocks, or `0.0.0.0/0` ingress rules open after triage—revert any diagnostic rule immediately via PR once evidence is captured.
   - **Never** route traffic outside `EU` / `europe-west1` / `europe-west4` (`ADR-019`) as a workaround.
   - Record transient incident findings and SGB-SMIT IT handoff notes in Azure DevOps (`SGBSMIT`), keeping this OKF runbook strictly for permanent operational procedures.

