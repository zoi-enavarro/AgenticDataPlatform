project_id                 = "ssg-prj-data-dev"
region                     = "europe-west3"
environment                = "dev"
cost_center                = "sgb-dp"
team                       = "data-platform"
data_engineers_group_email = "grp-sgb-data-engineers@sgb-smit.group"

# =============================================================================
# SAP Datasphere Federated BigQuery Connection (ADR-019)
# =============================================================================
enable_sap_datasphere_connection    = true
sap_datasphere_connection_id        = "sap-datasphere"
sap_datasphere_direct_connection_id = "sgb-datasphere-bq-conn"
sap_datasphere_host_port            = "843e8c3d-a5a8-4981-b640-243592a33536.hna2.prod-eu10.hanacloud.ondemand.com:443"
sap_datasphere_username             = "LPT_DM#GCP_AI_READ"
sap_datasphere_network_attachment   = "projects/ssg-prj-networking-hub/regions/europe-west4/networkAttachments/na-hub-sap-ew4"

# =============================================================================
# SAP Datasphere dlt Incremental Ingestion Job (AB#55755)
# =============================================================================
sap_landing_dataset_id    = "landing_sap"
sap_prelanding_dataset_id = "prelanding_sap"
sap_datasphere_dlt_image  = "europe-west3-docker.pkg.dev/ssg-prj-data-dev/data-integrations/sap-datasphere:latest"
