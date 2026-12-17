---
type: ArchitectureDecision
title: "ADR-019: SAP Datasphere Federated BigQuery Connectivity via europe-west4 PSC Network Attachment and Static Cloud NAT"
status: stable
---

# ADR-019: SAP Datasphere Federated BigQuery Connectivity via `europe-west4` PSC Network Attachment and Static Cloud NAT

## Status
Accepted - 2026-11

## Category
Architecture & Networking / Data Architecture & Security

## Context

The SGB-SMIT Data Platform (`ssg-prj-data-dev` and `ssg-prj-data-prod`) requires federated SQL connectivity (`EXTERNAL_QUERY`) from BigQuery (`EU` multi-region) to the corporate SAP Datasphere (`saphana`) instance hosted on SAP HANA Cloud (`<instance>.hana.prod-eu10.hanacloud.ondemand.com:443`).

Two strict security and platform constraints govern this integration:
1. **Zero Broad Google IP Allowlisting in SAP Datasphere**: SGB corporate security prohibits allowlisting broad Google Cloud public IP CIDR ranges (`_cloud-netblocks.googleusercontent.com`) on the SAP Datasphere IP allowlist. SAP Datasphere must only allowlist a deterministic, SGB-owned `/32` static external IP address.
2. **Google Cloud `EU` Multi-Region BigQuery Network Attachment Constraint**: Per [Google Cloud BigQuery SAP Datasphere connectivity documentation](https://docs.cloud.google.com/bigquery/docs/connect-to-sap-datasphere), when a BigQuery connection is created in the `EU` multi-region and configured to egress through a Private Service Connect (PSC) Compute Engine Network Attachment (`networkAttachment`), the underlying VPC subnetwork, Cloud Router, Cloud NAT, and Network Attachment **must** reside in **`europe-west4` (Netherlands)** — the designated Google Cloud anchor region for `EU` multi-region BigQuery federated network attachments.
3. **Constitutional EU Residency Exception (`I. EU Data Residency & FinOps Governance`)**: While the platform's default regional compute and storage anchor is `europe-west1` (Belgium), `europe-west4` (Netherlands) is 100% within the European Union and is mandated by Google Cloud for `EU` multi-region BigQuery PSC Network Attachments.

---

## Decision

We adopt a **Shared `europe-west4` Network Hub Egress Topology** in `ssg-prj-networking-hub` (`sgb-dp-platform`) paired with an **Environment-Gated BigQuery `saphana` Connection** in `sgb-dp-data-integrations`:

1. **Formal `europe-west4` Regional Exception for BigQuery `EU` Network Attachments**:
   We ratify a targeted regional exception allowing network egress primitives for `EU` multi-region BigQuery federated connections to be provisioned in **`europe-west4` (Netherlands)** inside `ssg-prj-networking-hub`, preserving 100% EU data residency while satisfying Google Cloud's `EU` multi-region PSC Network Attachment requirement.

2. **Dedicated `europe-west4` Subnet, Static External IP, and `MANUAL_ONLY` Cloud NAT (`sgb-dp-platform/infra/network_hub.tf`)**:
   In `vpc-sgb-network-hub` (`ssg-prj-networking-hub`), we provision:
   - **Subnetwork (`snet-hub-sap-ew4`)**: CIDR `10.200.96.0/24` in `europe-west4` (non-overlapping with `snet-hub-transit-ew1` `10.200.0.0/24`), with `private_ip_google_access = true` and VPC Flow Logs enabled (`INTERVAL_5_SEC`, `0.5` sampling, `INCLUDE_ALL_METADATA`).
   - **Static External IP (`ip-hub-sap-nat-ew4`)**: Reserved `EXTERNAL` (`PREMIUM` tier) regional IPv4 address in `europe-west4` carrying mandatory FinOps labels (`environment = "prod"`, `team = "data-platform"`, `service = "network-hub"`, `workstream = "ws3"`, `cost_center = "sgb-dp"`). Its `/32` address is exported as `sap_datasphere_nat_static_ip` for allowlisting in SAP Datasphere.
   - **Cloud Router (`cr-network-hub-ew4`) & Cloud NAT (`nat-network-hub-sap-ew4`)**: Configured in `europe-west4` with `nat_ip_allocate_option = "MANUAL_ONLY"`, `nat_ips = [ip-hub-sap-nat-ew4]`, `source_subnetwork_ip_ranges_to_nat = "LIST_OF_SUBNETWORKS"` scoped strictly to `snet-hub-sap-ew4` (`ALL_IP_RANGES`), and NAT logging enabled (`filter = "ALL"`).

3. **Explicitly Authorized PSC Network Attachment (`na-hub-sap-ew4`) & Cross-Project Runner Network Admin IAM**:
   We provision `google_compute_network_attachment.hub_sap_ew4` (`na-hub-sap-ew4`) in `europe-west4` attached to `snet-hub-sap-ew4` with `connection_preference = "ACCEPT_MANUAL"`, initial `producer_accept_lists = ["ssg-prj-data-dev", "ssg-prj-data-prod"]`, and `lifecycle.ignore_changes = [producer_accept_lists]` so that Google Cloud's Hosted Integration Service (`com.google.cloud.hosted.integrationservice`) can dynamically append its managed connector tenant project (e.g., `527806871913`) without Terraform drift. Both data projects share the single allowlisted `/32` static NAT IP, avoiding duplicate SAP Datasphere firewall rules across environments. Furthermore, `sa-ado-data-dev` and `sa-ado-data-prod` are granted `roles/compute.networkAdmin` on `ssg-prj-networking-hub` (`infra/locals.tf`) to satisfy the `compute.networkAttachments.get`, `compute.networkAttachments.update`, and `compute.subnetworks.use` permissions required by BigQuery Connection API when binding `na-hub-sap-ew4`.

4. **`.tfvars`-Gated BigQuery `saphana` Connection & Secret Manager Credential Lifecycle (`sgb-dp-data-integrations/infra`)**:
   - **Secret Manager (`sap-datasphere-password`)**: Provisioned in `ssg-prj-data-dev` and `ssg-prj-data-prod` via `sgb-dp-data-integrations/infra/main.tf` with `user_managed` replication pinned to `europe-west1`, mandatory FinOps labels, and a bootstrap placeholder version (`ignore_changes = [secret_data]`). The real SAP Datasphere space user password is set out-of-band in Secret Manager and read at Terraform apply time via `data.google_secret_manager_secret_version.sap_datasphere_password`.
   - **BigQuery `saphana` Connection (`sap-datasphere` in location `EU`)**: Managed in `sgb-dp-data-integrations/infra/main.tf` and controlled by `var.enable_sap_datasphere_connection` (`true` in `dev.tfvars`, `false` in `prod.tfvars` until production cutover). Because `hashicorp/google` `~> 5.0` (`5.45.2`) does not expose a native `connector_configuration` block on `google_bigquery_connection`, `terraform_data.sap_datasphere_connection` idempotently provisions and updates the connection via the BigQuery Connection v1 REST API (`connectorId: "saphana"`) with `triggers_replace` tracking the Secret Manager version ID and endpoint parameters.
   - **Least-Privilege Connection IAM (`roles/bigquery.connectionUser`)**: Bound via `google_bigquery_connection_iam_member` in `EU` strictly to `sa-dataform-runner`, the Google-managed Dataform service agent, and `group:grp-sgb-data-engineers@sgb-smit.group`.

---

## Alternatives Considered

1. **Allowlisting All Google Cloud Public IP Blocks in SAP Datasphere**:
   - *Rejected*: Violates SGB corporate network security policy by opening the SAP Datasphere SQL endpoint to all tenants on Google Cloud's shared egress infrastructure.
2. **Provisioning the Network Attachment in `europe-west1` (Belgium)**:
   - *Rejected*: Incompatible with BigQuery `EU` multi-region federated connections, which require the PSC Network Attachment to reside in `europe-west4`.
3. **Separate Per-Environment Subnets and Static NAT IPs for Dev and Prod**:
   - *Rejected*: Requires maintaining and coordinating multiple `/32` firewall entries with SAP Datasphere administrators without adding meaningful isolation, since `ACCEPT_MANUAL` `producer_accept_lists` already restricts attachment consumers to `ssg-prj-data-dev` and `ssg-prj-data-prod`.
4. **Passing the SAP Datasphere Password via `.tfvars` or Pipeline Variables**:
   - *Rejected*: Violates `IV. Security, IAM & Compliance` and `8.6.4 Secret Injection & Configuration Boundary` by exposing database credentials outside GCP Secret Manager.

---

## Consequences

### Positive
- **Single Deterministic `/32` Allowlist Entry**: SAP Datasphere administrators only need to allowlist `<sap_datasphere_nat_static_ip>/32` once for both `dev` and `prod`.
- **100% EU Data Residency & FinOps Compliance**: All network, secret, and BigQuery connection resources remain strictly inside the EU (`europe-west4`, `europe-west1`, and `EU` multi-region) with full FinOps label coverage.
- **Automated Secret Rotation Propagation**: Adding a new version to `sap-datasphere-password` in Secret Manager increments `data.google_secret_manager_secret_version.sap_datasphere_password[0].version`, automatically triggering an idempotent `PATCH` of the BigQuery connection on the next Terraform run.

### Negative
- **REST API Provisioner Until Provider Upgrade**: Until the workspace upgrades to a future `hashicorp/google` provider release with native `connector_configuration` schema support, `terraform_data.sap_datasphere_connection` relies on `curl` + `jq` + `gcloud auth print-access-token` in `local-exec`.

### Neutral
- Complements [ADR-001](ADR-001-google-native-data-platform-stack.md), [ADR-003](ADR-003-dataform-medallion-and-multi-project-deployment.md), and [ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md).
