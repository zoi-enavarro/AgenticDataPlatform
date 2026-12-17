# ============================================================================
# Relocated Azure DevOps Self-Hosted Runner VM & Least-Privilege Host Identity
# Hosted in ssg-prj-shared-services (#54712)
# ============================================================================

resource "google_service_account" "ado_runner_host" {
  project      = var.shared_services_project_id
  account_id   = "sa-ado-runner-host"
  display_name = "ADO Self-Hosted Runner Host VM Identity"
  description  = "Least-privilege Compute Engine host identity for the self-hosted Azure DevOps runner VM in ssg-prj-shared-services (#54712)"

  depends_on = [google_project_service.shared_services_apis]
}

locals {
  ado_runner_host_roles = toset([
    "roles/artifactregistry.reader",
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
  ])
}

resource "google_project_iam_member" "ado_runner_host_roles" {
  for_each = local.ado_runner_host_roles

  project = var.shared_services_project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.ado_runner_host.email}"
}

resource "google_compute_network" "shared_services_vpc" {
  project                 = var.shared_services_project_id
  name                    = "vpc-sgb-shared-services"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"
  description             = "Dedicated VPC in ssg-prj-shared-services for self-hosted CI/CD runners and shared operational services (#54712)"

  depends_on = [google_project_service.shared_services_apis]
}

resource "google_compute_subnetwork" "shared_runners_ew1" {
  project                  = var.shared_services_project_id
  name                     = "snet-shared-runners-ew1"
  ip_cidr_range            = "10.200.16.0/24"
  region                   = var.region
  network                  = google_compute_network.shared_services_vpc.id
  private_ip_google_access = true
  description              = "Private subnet in europe-west1 for self-hosted Azure DevOps runner VMs (#54712)"

  log_config {
    aggregation_interval = "INTERVAL_5_SEC"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_router" "shared_services_router" {
  project = var.shared_services_project_id
  name    = "cr-shared-services-ew1"
  region  = var.region
  network = google_compute_network.shared_services_vpc.id
}

resource "google_compute_router_nat" "shared_services_nat" {
  project                            = var.shared_services_project_id
  name                               = "nat-shared-services-ew1"
  router                             = google_compute_router.shared_services_router.name
  region                             = google_compute_router.shared_services_router.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

resource "google_compute_firewall" "shared_services_deny_all_ingress" {
  project     = var.shared_services_project_id
  name        = "fw-shared-services-deny-all-ingress"
  network     = google_compute_network.shared_services_vpc.name
  description = "Explicit default-deny ingress rule for the shared-services runner VPC"
  direction   = "INGRESS"
  priority    = 65534

  source_ranges = ["0.0.0.0/0"]

  deny {
    protocol = "all"
  }
}

resource "google_compute_instance" "ado_runner_shared" {
  # checkov:skip=CKV_GCP_38:Platform self-hosted runner VM uses Google-managed encryption keys (GMEK) on stateless boot disks per platform baseline.
  count = var.enable_shared_services_runner_vm ? 1 : 0

  project      = var.shared_services_project_id
  name         = "vm-ado-runner-shared-01"
  machine_type = var.runner_machine_type
  zone         = var.runner_zone
  description  = "Relocated Azure DevOps self-hosted Linux runner VM in ssg-prj-shared-services (#54712)"

  boot_disk {
    auto_delete = true
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2204-lts"
      size  = 50
      type  = "pd-balanced"
    }
  }

  # Private IP only (no public access_config); outbound HTTPS to dev.azure.com
  # and *.googleapis.com flows through Cloud NAT and Private Google Access.
  network_interface {
    subnetwork         = google_compute_subnetwork.shared_runners_ew1.id
    subnetwork_project = var.shared_services_project_id
  }

  metadata = {
    enable-oslogin         = "TRUE"
    block-project-ssh-keys = "TRUE"
    serial-port-enable     = "FALSE"
  }

  metadata_startup_script = templatefile("${path.module}/scripts/runner_startup.sh.tftpl", {
    azp_url           = "https://dev.azure.com/${var.ado_org_short_name}"
    azp_pool          = var.runner_pool_name
    azp_agent_name    = var.runner_agent_name
    azp_agent_version = "latest"
    secret_project_id = var.shared_services_project_id
    secret_id         = google_secret_manager_secret.ado_runner_pat.secret_id
  })

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  service_account {
    email  = google_service_account.ado_runner_host.email
    scopes = ["cloud-platform"]
  }

  labels = {
    environment = "prod"
    team        = "data-platform"
    service     = "ado-self-hosted-runner"
    workstream  = "ws3"
    managed_by  = "terraform"
    cost_center = "sgb-dp"
  }

  depends_on = [
    google_compute_router_nat.shared_services_nat,
    google_project_iam_member.ado_runner_host_roles,
    google_secret_manager_secret_iam_member.ado_runner_host_secret_accessor,
    google_service_account_iam_member.ado_platform_runner_sa_user,
  ]
}

resource "google_service_account_iam_member" "ado_platform_runner_sa_user" {
  service_account_id = google_service_account.ado_runner_host.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${module.shared_services_service_accounts["platform_prod"].email}"
}

# ============================================================================
# Secret Manager Secret for ADO Runner VM Registration PAT (#54712)
# The actual PAT value is injected out-of-band to prevent plain-text leaks.
# ============================================================================

resource "google_secret_manager_secret" "ado_runner_pat" {
  project   = var.shared_services_project_id
  secret_id = "ado-agent-pat"

  replication {
    user_managed {
      replicas {
        location = var.region
      }
    }
  }

  labels = {
    environment = "prod"
    team        = "data-platform"
    service     = "ado-self-hosted-runner"
    workstream  = "ws3"
    managed_by  = "terraform"
    cost_center = "sgb-dp"
  }

  depends_on = [google_project_service.shared_services_apis]
}

resource "google_secret_manager_secret_iam_member" "ado_runner_host_secret_accessor" {
  project   = var.shared_services_project_id
  secret_id = google_secret_manager_secret.ado_runner_pat.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.ado_runner_host.email}"
}
