host_project_id                  = "ssg-prj-agent-apps-prod"
agents_dev_project_id            = "ssg-prj-agents-dev"
agents_prod_project_id           = "ssg-prj-agents-prod"
data_dev_project_id              = "ssg-prj-data-dev"
data_prod_project_id             = "ssg-prj-data-prod"
network_hub_project_id           = "ssg-prj-networking-hub"
shared_services_project_id       = "ssg-prj-shared-services"
enable_legacy_host_wif_and_sas   = false
enable_shared_vpc_host           = false
enable_shared_services_runner_vm = true
gcp_organization_id              = "800773337081"
cloud_identity_customer_id       = "C01hjkk6r"
ado_org_name                     = "4417fe58-9297-445d-83ef-26415d89a263" # <--- Replace with your Azure DevOps Organization Id

gemini_enterprise_user_group_email = "grp-sgb-gemini-enterprise-users@sgb-smit.group"
gemini_enterprise_user_owners = [
  "extern.emerson.navarro@sgb-smit.group",
]
gemini_enterprise_user_members = [
  "ajmal@sgb-smit.group", # documented naming exception: verified primary licensed account (AB#56368)
  "ana.rojas@sgb-smit.group",
  "ananya.devanirarichtmann@sgb-smit.group",
  "andreas.gross@sgb-smit.group",
  "andreas.hoerig@sgb-smit.group",
  "andreas.nausch@sgb-smit.group",
  "angela.lozneanu@sgb-smit.group",
  "annelies.van.rookhuijzen@sgb-smit.group",
  "christian.achhammer@sgb-smit.group",
  "claudiustefan.neghina@sgb-smit.group",
  "daniel.meyer@sgb-smit.group",
  "daniel.polasek@sgb-smit.group",
  "david.bouchal@sgb-smit.group",
  "elham.ghafariosmavandani@sgb-smit.group",
  "eliska.porizkova@sgb-smit.group",
  "extern.cedric.scheumann@sgb-smit.group",
  "extern.daniel.rauser@sgb-smit.group",
  "extern.emerson.navarro@sgb-smit.group",
  "extern.ivana.alen@sgb-smit.group",
  "extern.marina.surendra@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
  "extern.oliver.annau@sgb-smit.group",
  "extern.omar.safi@sgb-smit.group",
  "extern.philip.beyer@sgb-smit.group",
  "extern.simon.kretschmaier@sgb-smit.group",
  "fatemeh.naseri@sgb-smit.group",
  "ferdinand.legat@sgb-smit.group",
  "flaviangabriel.trana@sgb-smit.group",
  "gabriele.eckmann@sgb-smit.group",
  "gaspard.vinet@sgb-smit.group",
  "giuliano.barone@sgb-smit.group",
  "gunnar.tessarczyk@sgb-smit.group",
  "irem.engin@sgb-smit.group",
  "isabela.boldor@sgb-smit.group",
  "joerg.hartwig@sgb-smit.group",
  "johann.meier@sgb-smit.group",
  "josemiguel.herrera@sgb-smit.group",
  "kevin.gichimu@sgb-smit.group",
  "laura.schweiger@sgb-smit.group",
  "linus.jockel@sgb-smit.group",
  "luca.bertolini@sgb-smit.group",
  "mahdi.soheilipour@sgb-smit.group",
  "marcellino.kummeling@sgb-smit.group",
  "marlen.freier@sgb-smit.group",
  "max.hertel@sgb-smit.group",
  "max.weiderer@sgb-smit.group",
  "mehdi.gol@sgb-smit.group",
  "mert.eroglu@sgb-smit.group",
  "michael.baum@sgb-smit.group",
  "mihaela.strainelu@sgb-smit.group",
  "moritz.lugbauer@sgb-smit.group",
  "peter.kaempfer@sgb-smit.group",
  "petr.hladil@sgb-smit.group",
  "rene.kuelheim@sgb-smit.group",
  "richard.rosin@sgb-smit.group",
  "rory.doerffel@sgb-smit.group",
  "sascha.singer@sgb-smit.group",
  "sebastiaan.kewal@sgb-smit.group",
  "simon.janker@sgb-smit.group",
  "teresa.pollinger@sgb-smit.group",
  "thomas.schloegel@sgb-smit.group",
  "tobias.diem@sgb-smit.group",
  "tobias.knipfer@sgb-smit.group",
  "tomas.hrbek@sgb-smit.group",
  "walter.ciobanu@sgb-smit.group",
]

# Gemini Enterprise DEV app access (AB#54784): engineers only
gemini_enterprise_dev_user_group_email = "grp-sgb-gemini-enterprise-dev-users@sgb-smit.group"
gemini_enterprise_dev_user_owners = [
  "extern.emerson.navarro@sgb-smit.group",
]
gemini_enterprise_dev_user_members = [
  "ana.rojas@sgb-smit.group",
  "cosminalexandru.stanciu@sgb-smit.group",
  "extern.daniel.rauser@sgb-smit.group",
  "extern.emerson.navarro@sgb-smit.group",
  "extern.marina.surendra@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
  "extern.oliver.annau@sgb-smit.group",
  "extern.omar.safi@sgb-smit.group",
  "extern.philip.beyer@sgb-smit.group",
  "extern.simon.kretschmaier@sgb-smit.group",
  "moritz.lugbauer@sgb-smit.group",
  "rene.kuelheim@sgb-smit.group",
]

# =============================================================================
# Platform Engineers Group (Org-Level Cloud Identity Group)
# =============================================================================
platform_engineers_group_email = "grp-sgb-platform-engineers@sgb-smit.group"
platform_engineers_owners = [
  "extern.emerson.navarro@sgb-smit.group",
  "extern.oliver.annau@sgb-smit.group",
]
platform_engineers_members = [
  "extern.emerson.navarro@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
  "extern.oliver.annau@sgb-smit.group",
  "extern.simon.kretschmaier@sgb-smit.group",
]

# =============================================================================
# Data Engineers Group (Org-Level Cloud Identity Group)
# Project/dataset/SA IAM bindings for ssg-prj-data-{dev,prod} are managed in:
# sgb-dp-data-modelling/infra/environments/{dev,prod}.tfvars
# =============================================================================
data_engineers_group_email = "grp-sgb-data-engineers@sgb-smit.group"
data_engineers_owners = [
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
]
data_engineers_members = [
  "cosminalexandru.stanciu@sgb-smit.group",
  "extern.daniel.rauser@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
  "extern.oliver.annau@sgb-smit.group",
  "extern.omar.safi@sgb-smit.group",
  "extern.philip.beyer@sgb-smit.group",
  "extern.simon.kretschmaier@sgb-smit.group",
  "rene.kuelheim@sgb-smit.group",
]

# =============================================================================
# Data Internal Readers Group (Org-Level Cloud Identity Security Group)
# Baseline Knowledge Catalog discovery and Internal Data Product access in
# ssg-prj-data-prod only (ssg-prj-data-dev stays strictly engineer-only).
# Keep members empty in Terraform so Knowledge Catalog Governance Workflows
# manages approved consumer memberships dynamically without Terraform drift.
# Owners listed below can approve requests in Console to auto-add requesters.
# =============================================================================
data_internal_readers_group_email = "grp-sgb-data-internal-readers@sgb-smit.group"
data_internal_readers_owners = [
  "extern.emerson.navarro@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
]
data_internal_readers_members = []

# =============================================================================
# Data Confidential Controlling Group (Org-Level Cloud Identity Security Group)
# Keep members empty in Terraform so Knowledge Catalog Governance Workflows
# manages approved consumer memberships dynamically without Terraform drift.
# Owners listed below can approve requests in Console to auto-add requesters.
# =============================================================================
data_conf_controlling_group_email = "grp-sgb-data-conf-controlling@sgb-smit.group"
data_conf_controlling_owners = [
  "extern.emerson.navarro@sgb-smit.group",
  "extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group",
]
data_conf_controlling_members = []
