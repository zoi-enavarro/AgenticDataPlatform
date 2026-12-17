# ============================================================================
# Central Network-Hub VPC Baseline & Shared VPC Host Readiness
# Hosted in ssg-prj-networking-hub (#54713)
# ============================================================================

resource "google_compute_network" "network_hub_vpc" {
  project                 = var.network_hub_project_id
  name                    = "vpc-sgb-network-hub"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"
  description             = "Central hub VPC in ssg-prj-networking-hub for Shared VPC / Hub-and-Spoke connectivity and on-premises SAP ECC hybrid routing (#54713)"

  depends_on = [google_project_service.network_hub_apis]
}

resource "google_compute_subnetwork" "hub_transit_ew1" {
  project                  = var.network_hub_project_id
  name                     = "snet-hub-transit-ew1"
  ip_cidr_range            = "10.200.0.0/24"
  region                   = var.region
  network                  = google_compute_network.network_hub_vpc.id
  private_ip_google_access = true
  description              = "Central transit subnet in europe-west1 (10.200.0.0/24 from 10.200.0.0/20 hub block) for hybrid VPN/Interconnect and core routing (#54713)"

  log_config {
    aggregation_interval = "INTERVAL_5_SEC"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_router" "network_hub_router" {
  project = var.network_hub_project_id
  name    = "cr-network-hub-ew1"
  region  = var.region
  network = google_compute_network.network_hub_vpc.id

  bgp {
    asn = 64514
  }
}

resource "google_compute_router_nat" "network_hub_nat" {
  project                            = var.network_hub_project_id
  name                               = "nat-network-hub-ew1"
  router                             = google_compute_router.network_hub_router.name
  region                             = google_compute_router.network_hub_router.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

resource "google_compute_firewall" "network_hub_deny_all_ingress" {
  project     = var.network_hub_project_id
  name        = "fw-network-hub-deny-all-ingress"
  network     = google_compute_network.network_hub_vpc.name
  description = "Explicit default-deny ingress baseline firewall rule on vpc-sgb-network-hub (#54713)"
  direction   = "INGRESS"
  priority    = 65534

  source_ranges = ["0.0.0.0/0"]

  deny {
    protocol = "all"
  }
}

# Enabling Shared VPC host project status requires organization-level
# roles/compute.xpnAdmin. Controlled by var.enable_shared_vpc_host so
# project-scoped CI runs succeed even prior to org-level XPN delegation.
resource "google_compute_shared_vpc_host_project" "network_hub" {
  count   = var.enable_shared_vpc_host ? 1 : 0
  project = var.network_hub_project_id

  depends_on = [google_compute_network.network_hub_vpc]
}

# ============================================================================
# SAP Datasphere Federated BigQuery Egress Topology (europe-west4 — ADR-019)
# Dedicated PSC Network Attachment + MANUAL_ONLY Cloud NAT Static IP
# ============================================================================

resource "google_compute_subnetwork" "hub_sap_ew4" {
  project                  = var.network_hub_project_id
  name                     = "snet-hub-sap-ew4"
  ip_cidr_range            = var.sap_datasphere_subnet_cidr
  region                   = var.sap_datasphere_region
  network                  = google_compute_network.network_hub_vpc.id
  private_ip_google_access = true
  description              = "Dedicated PSC Network Attachment subnet in europe-west4 (10.200.96.0/24 from 10.200.96.0/19 hub expansion block) for BigQuery EU federated SAP Datasphere egress (ADR-019)"

  log_config {
    aggregation_interval = "INTERVAL_5_SEC"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_address" "hub_sap_nat_ip_ew4" {
  project      = var.network_hub_project_id
  name         = "ip-hub-sap-nat-ew4"
  region       = var.sap_datasphere_region
  address_type = "EXTERNAL"
  network_tier = "PREMIUM"
  description  = "Static external IPv4 address (/32) for deterministic Cloud NAT egress to SAP Datasphere (ADR-019)"

  labels = {
    environment = "prod"
    managed_by  = "terraform"
    team        = "data-platform"
    service     = "network-hub"
    workstream  = "ws3"
    cost_center = "sgb-dp"
  }

  depends_on = [google_project_service.network_hub_apis]
}

resource "google_compute_router" "hub_sap_router_ew4" {
  project     = var.network_hub_project_id
  name        = "cr-network-hub-ew4"
  region      = var.sap_datasphere_region
  network     = google_compute_network.network_hub_vpc.id
  description = "Regional Cloud Router in europe-west4 for SAP Datasphere deterministic NAT egress (ADR-019)"

  bgp {
    asn = 64514
  }
}

resource "google_compute_router_nat" "hub_sap_nat_ew4" {
  project                            = var.network_hub_project_id
  name                               = "nat-network-hub-sap-ew4"
  router                             = google_compute_router.hub_sap_router_ew4.name
  region                             = google_compute_router.hub_sap_router_ew4.region
  nat_ip_allocate_option             = "MANUAL_ONLY"
  nat_ips                            = [google_compute_address.hub_sap_nat_ip_ew4.self_link]
  source_subnetwork_ip_ranges_to_nat = "LIST_OF_SUBNETWORKS"

  subnetwork {
    name                    = google_compute_subnetwork.hub_sap_ew4.id
    source_ip_ranges_to_nat = ["ALL_IP_RANGES"]
  }

  log_config {
    enable = true
    filter = "ALL"
  }
}

resource "google_compute_network_attachment" "hub_sap_ew4" {
  project               = var.network_hub_project_id
  name                  = "na-hub-sap-ew4"
  region                = var.sap_datasphere_region
  description           = "PSC Network Attachment in europe-west4 bridging EU multi-region BigQuery saphana connections into snet-hub-sap-ew4 (ADR-019)"
  connection_preference = "ACCEPT_MANUAL"
  subnetworks           = [google_compute_subnetwork.hub_sap_ew4.self_link]

  producer_accept_lists = [
    var.data_dev_project_id,
    var.data_prod_project_id,
  ]

  # BigQuery Connector Infrastructure (com.google.cloud.hosted.integrationservice) dynamically
  # patches producerAcceptLists on na-hub-sap-ew4 to register its Google-managed connector
  # tenant project (e.g. 527806871913) when creating/updating the saphana connection.
  lifecycle {
    ignore_changes = [
      producer_accept_lists,
    ]
  }
}
