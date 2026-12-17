mock_provider "google" {}
mock_provider "google-beta" {}

variables {
  ado_org_name = "4417fe58-9297-445d-83ef-26415d89a263"
}

run "sap_datasphere_ew4_network_hub_topology" {
  command = plan

  assert {
    condition     = google_compute_subnetwork.hub_sap_ew4.name == "snet-hub-sap-ew4" && google_compute_subnetwork.hub_sap_ew4.project == "ssg-prj-networking-hub"
    error_message = "Expected snet-hub-sap-ew4 subnet to be provisioned in ssg-prj-networking-hub."
  }

  assert {
    condition     = google_compute_subnetwork.hub_sap_ew4.region == "europe-west4" && google_compute_subnetwork.hub_sap_ew4.ip_cidr_range == "10.200.96.0/24" && google_compute_subnetwork.hub_sap_ew4.private_ip_google_access == true
    error_message = "Expected snet-hub-sap-ew4 to reside in europe-west4 with CIDR 10.200.96.0/24 and Private Google Access enabled."
  }

  assert {
    condition     = google_compute_subnetwork.hub_sap_ew4.log_config[0].aggregation_interval == "INTERVAL_5_SEC" && google_compute_subnetwork.hub_sap_ew4.log_config[0].flow_sampling == 0.5 && google_compute_subnetwork.hub_sap_ew4.log_config[0].metadata == "INCLUDE_ALL_METADATA"
    error_message = "Expected snet-hub-sap-ew4 to enable VPC Flow Logs (INTERVAL_5_SEC, 0.5 sampling, INCLUDE_ALL_METADATA)."
  }

  assert {
    condition     = google_compute_address.hub_sap_nat_ip_ew4.name == "ip-hub-sap-nat-ew4" && google_compute_address.hub_sap_nat_ip_ew4.region == "europe-west4" && google_compute_address.hub_sap_nat_ip_ew4.address_type == "EXTERNAL" && google_compute_address.hub_sap_nat_ip_ew4.network_tier == "PREMIUM"
    error_message = "Expected ip-hub-sap-nat-ew4 to be a PREMIUM EXTERNAL static IPv4 address in europe-west4."
  }

  assert {
    condition     = google_compute_address.hub_sap_nat_ip_ew4.labels["environment"] == "prod" && google_compute_address.hub_sap_nat_ip_ew4.labels["managed_by"] == "terraform" && google_compute_address.hub_sap_nat_ip_ew4.labels["team"] == "data-platform" && google_compute_address.hub_sap_nat_ip_ew4.labels["service"] == "network-hub" && google_compute_address.hub_sap_nat_ip_ew4.labels["workstream"] == "ws3" && google_compute_address.hub_sap_nat_ip_ew4.labels["cost_center"] == "sgb-dp"
    error_message = "Expected ip-hub-sap-nat-ew4 to carry mandatory FinOps governance labels (ADR-005)."
  }

  assert {
    condition     = google_compute_router.hub_sap_router_ew4.name == "cr-network-hub-ew4" && google_compute_router.hub_sap_router_ew4.region == "europe-west4" && google_compute_router.hub_sap_router_ew4.bgp[0].asn == 64514
    error_message = "Expected cr-network-hub-ew4 Cloud Router in europe-west4 with BGP ASN 64514."
  }

  assert {
    condition     = google_compute_router_nat.hub_sap_nat_ew4.name == "nat-network-hub-sap-ew4" && google_compute_router_nat.hub_sap_nat_ew4.region == "europe-west4" && google_compute_router_nat.hub_sap_nat_ew4.nat_ip_allocate_option == "MANUAL_ONLY" && google_compute_router_nat.hub_sap_nat_ew4.source_subnetwork_ip_ranges_to_nat == "LIST_OF_SUBNETWORKS"
    error_message = "Expected nat-network-hub-sap-ew4 to enforce MANUAL_ONLY IP allocation and LIST_OF_SUBNETWORKS."
  }

  assert {
    condition     = google_compute_router_nat.hub_sap_nat_ew4.log_config[0].enable == true && google_compute_router_nat.hub_sap_nat_ew4.log_config[0].filter == "ALL"
    error_message = "Expected nat-network-hub-sap-ew4 to enable Cloud NAT logging with filter ALL."
  }

  assert {
    condition     = google_compute_network_attachment.hub_sap_ew4.name == "na-hub-sap-ew4" && google_compute_network_attachment.hub_sap_ew4.region == "europe-west4" && google_compute_network_attachment.hub_sap_ew4.connection_preference == "ACCEPT_MANUAL"
    error_message = "Expected na-hub-sap-ew4 Network Attachment in europe-west4 with ACCEPT_MANUAL connection preference."
  }

  assert {
    condition     = contains(google_compute_network_attachment.hub_sap_ew4.producer_accept_lists, "ssg-prj-data-dev") && contains(google_compute_network_attachment.hub_sap_ew4.producer_accept_lists, "ssg-prj-data-prod") && length(google_compute_network_attachment.hub_sap_ew4.producer_accept_lists) == 2
    error_message = "Expected na-hub-sap-ew4 producer_accept_lists to authorize strictly ssg-prj-data-dev and ssg-prj-data-prod."
  }

  assert {
    condition     = output.sap_datasphere_network_attachment_id == "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"
    error_message = "Expected sap_datasphere_network_attachment_id output to match the canonical Network Attachment URI."
  }

  assert {
    condition     = module.shared_services_service_accounts["data_dev"].external_role_bindings["ssg-prj-networking-hub:roles/compute.networkAdmin"].role == "roles/compute.networkAdmin" && module.shared_services_service_accounts["data_prod"].external_role_bindings["ssg-prj-networking-hub:roles/compute.networkAdmin"].role == "roles/compute.networkAdmin"
    error_message = "Expected sa-ado-data-dev and sa-ado-data-prod to hold roles/compute.networkAdmin on ssg-prj-networking-hub so BigQuery Connection API can inspect and attach to na-hub-sap-ew4 (ADR-019)."
  }
}

run "sap_datasphere_rejects_non_ew4_region" {
  command = plan

  variables {
    sap_datasphere_region = "europe-west3"
  }

  expect_failures = [
    var.sap_datasphere_region,
  ]
}

run "sap_datasphere_rejects_overlapping_transit_cidr" {
  command = plan

  variables {
    sap_datasphere_subnet_cidr = "10.200.0.0/24"
  }

  expect_failures = [
    var.sap_datasphere_subnet_cidr,
  ]
}
