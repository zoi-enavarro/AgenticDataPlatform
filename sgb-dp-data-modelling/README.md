# SGB Data Platform - Data Modelling (`sgb-data-model`)

This repository manages Google Cloud Dataform data models and supporting BigQuery infrastructure for the SGB Agentic Data and AI Platform.

---

## 1. Architecture Overview

In accordance with [ADR-001](file:///Users/nithinteekaramanaa/Documents/zoi/projects/sgb/sgb-dp-platform/docs/adrs/ADR-001-google-native-data-platform-stack.md) and [ADR-003](file:///Users/nithinteekaramanaa/Documents/zoi/projects/sgb/sgb-dp-platform/docs/adrs/ADR-003-dataform-medallion-and-multi-project-deployment.md):

- **Data Transformation Engine**: Google Cloud Dataform (SQLX).
- **Target Environments**:
  - Development: `ssg-prj-data-dev` (`europe-west3`)
  - Production: `ssg-prj-data-prod` (`europe-west3`)
- **Dataset Layering**:
  - `landing_sap`: Raw ingestion layer containing SAP CDC tables simulating Google Cloud Cortex Framework v7 (`vbak`, `vbap`, `kna1`, `mara`, `makt`).
  - `staging`: Single, unified staging dataset across all enterprise sources with standardized field names, typed columns, CDC metadata stripped, and quality assertions (`uniqueKey`, `nonNull`).

---

## 2. Repository Structure

```
sgb-dp-data-modelling/
├── azure-pipelines.yml             # ADO CI/CD pipeline extending sgb-dp-pipeline-templates
├── dataform.json                   # Central Dataform project configuration
├── package.json                    # @dataform/core dependencies
├── infra/                          # Infrastructure-as-Code (Terraform)
│   ├── main.tf                     # Dataform repo, BigQuery datasets, IAM, Cortex v7 seed
│   ├── variables.tf                # Project ID, region, environment
│   ├── outputs.tf                  # Repository and dataset outputs
│   ├── environments/
│   │   ├── dev.tfvars              # Dev configuration (ssg-prj-data-dev)
│   │   └── prod.tfvars             # Prod configuration (ssg-prj-data-prod)
│   └── sql/
│       └── seed_cortex_v7_sap.sql  # SGB-SMIT transformer domain mock data for Cortex v7
└── definitions/
    ├── sources/
    │   └── landing_sap.js          # Declarations for Cortex v7 tables in landing_sap
    └── staging/
        ├── stg_sales_orders.sqlx   # Cleansed and typed sales orders at item grain
        ├── stg_customers.sqlx      # Cleansed customer master data
        └── stg_materials.sqlx      # Cleansed material master data with descriptions
```