---
type: ArchitectureDecision
title: "ADR-026: Dataform Governance, Application Layers, and Cortex V7 Model"
status: stable
---

# ADR-026: Dataform Governance, Application Layers, and Cortex V7 Model

## Status
Accepted - 2026-12 (`AB#57242`)
Amends [ADR-003](ADR-003-dataform-medallion-and-multi-project-deployment.md)

## Deciders
- Daniel Rauser (`extern.daniel.rauser@sgb-smit.group`)
- Emerson Navarro (`extern.emerson.navarro@sgb-smit.group`)
- Nithin Kumara Narayanaswamy Teekaramanaa (`extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`)
- Omar Safi (`extern.omar.safi@sgb-smit.group`)

## Category
Data Architecture

## 1. Context

`sgb-dp-data-modelling` evolved beyond [ADR-003](ADR-003-dataform-medallion-and-multi-project-deployment.md)'s 4-tier layout to support SAP organizational row-level security (`BUKRS`, `WERKS`, `VKORG`, `KOKRS`), Cortex V7 SAP ERP modules (`config/cortex/`, `definitions/cortex/`, `src/data_modules/cortex/`), unified core datasets (`staging`, `staging_assertions`, `mart`, `serving`), and site-isolated controlling projections for Regensburg (DE) and Nijmegen (NL).

## 2. Decision

1. **`00_governance`**: Centralizes `SESSION_USER()` RLS governance views (`effective_org_access`, `effective_finops_access`, `sap_org_country_map`, `user_country_entitlements`) keyed by SAP org units (`BUKRS`, `WERKS`, `VKORG`, `KOKRS`). `00_governance` RLS (`SESSION_USER()`) is enforced exclusively in `04_serving` Authorized Views (never in `01_landing`, `02_staging`, or physical `03_mart` tables).
2. **`05_application`**: Thin site-scoped Authorized Views `app_regensburg_controlling` & `app_nijmegen_controlling` downstream of `serving` enforced by `tests/test_medallion_architecture.py` with legacy `app_*_sales_controlling` retired.
3. **Cortex V7**: Raw SAP column preservation in `definitions/02_staging/sap_erp/` vs English+SAP suffixes in `definitions/cortex/` and `03_mart/` with assertions in `staging_assertions`.
4. **Knowledge Catalog**: Group bindings in `config/governance/data_products.yaml` for `grp-sgb-data-internal-readers@sgb-smit.group` and `grp-sgb-data-conf-controlling@sgb-smit.group`.

## 3. Alternatives Considered

### Alternative 1: Retain Four-Tier ADR-003 Layout Without Dedicated 00_governance and 05_application Layers
- **Advantages**: Fewer Dataform namespaces and Terraform IAM bindings to manage.
- **Disadvantages**: Mixing RLS logic inside staging or serving views complicates auditing and risks leaking row-level rules across domains. Site-specific filtering pollutes the central enterprise serving layer.
- **Rejection Rationale**: Centralizing RLS in `00_governance` and scoping consumption to `05_application` provides necessary strict isolation and clearer audit boundaries.

### Alternative 2: Embed Row-Level Security Joins Directly Inside Site Application Views
- **Advantages**: Avoids creating a dedicated governance layer; keeps site logic in one place.
- **Disadvantages**: Redundant implementation of RLS logic per site view, increasing risk of security drift and performance penalties from repeated joins.
- **Rejection Rationale**: `SESSION_USER()` RLS is an enterprise-wide capability. Embedding it per application violates DRY and complicates central security testing.

## 4. Consequences

### Positive
- Centralized RLS governance in `00_governance`.
- Deterministic boundary checks via `tests/test_medallion_architecture.py`.
- Cortex V7 CDC compatibility alongside business-readable `mart`/`serving` models.

### Negative
- Authorized View chains across `governance`, `serving`, and `app_*_controlling` require coordinated Terraform IAM bindings when onboarding new site datasets.

### Neutral
- ADR registry table synchronization in `docs/03-decisions/README.md`, `docs/02-architecture/09_architecture_decisions.md`, and `docs/index.md` is tracked in `AB#57255` after parallel documentation PRs merge.

## Related Decisions
- [ADR-003](ADR-003-dataform-medallion-and-multi-project-deployment.md)
- [ADR-005](ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)
- [ADR-006](ADR-006-pragmatic-greenfield-governance-and-access-control.md)
- [ADR-019](ADR-019-sap-datasphere-ew4-network-attachment.md)
