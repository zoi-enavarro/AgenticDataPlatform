# SGB-DP Data Lakehouse Relational Architecture (ERD)

This document visualizes the entity relationships and key constraints across analytical data products in BigQuery dataset `mart` (`ssg-prj-data-dev` / `ssg-prj-data-prod`).

## 1. Relational Schema & Constraints

```mermaid
erDiagram
    CUSTOMERS ||--o{ SALES_PERFORMANCE : "sold_to_party_kunnr"
    MATERIALS ||--o{ SALES_PERFORMANCE : "material_number_matnr"
    PLANTS ||--o{ SUPPLIER_SPEND_ANALYSIS : "plant_werks"
    ACCOUNTING_DOCUMENTS_HEADER ||--|{ ACCOUNTING_DOCUMENTS_ITEM : "document_number_belnr"
    COMPANY_CODES ||--o{ ACCOUNTING_DOCUMENTS_HEADER : "company_code_bukrs"
    COMPANY_CODES ||--o{ UNIVERSAL_JOURNAL_ENTRY_LINE_ITEMS : "company_code_rbukrs"

    CUSTOMERS {
        string client_mandt PK
        string customer_number_kunnr PK
        string name1_name1
        string country_key_land1
        string city_ort01
        string postal_code_pstlz
    }

    MATERIALS {
        string client_mandt PK
        string material_number_matnr PK
        string material_text_maktx
        string material_type_mtart
        string base_unit_of_measure_meins
        string language_key_spras
    }

    PLANTS {
        string client_mandt PK
        string plant_werks PK
        string name_name1
        string valuation_area_bwkey
        string factory_calendar_key_fabkl
    }

    SALES_PERFORMANCE {
        string client_mandt PK
        string sales_document_number_vbeln PK
        string sales_document_item_number_posnr PK
        string sold_to_party_kunnr FK
        string material_number_matnr FK
        string sales_organization_vkorg
        numeric net_value_netwr
        string document_currency_waerk
    }

    ACCOUNTING_DOCUMENTS_HEADER {
        string client_mandt PK
        string company_code_bukrs PK
        string document_number_belnr PK
        int64 fiscal_year_gjahr PK
        string document_type_blart
        date posting_date_budat
    }

    ACCOUNTING_DOCUMENTS_ITEM {
        string client_mandt PK
        string company_code_bukrs PK
        string document_number_belnr PK
        int64 fiscal_year_gjahr PK
        string line_item_buzei PK
        string gl_account_hkont
        numeric amount_in_local_currency_dmbtr
        string debit_credit_indicator_shkzg
    }

    UNIVERSAL_JOURNAL_ENTRY_LINE_ITEMS {
        string client_rclnt PK
        string ledger_in_general_ledger_accounting_rldnr PK
        string company_code_rbukrs PK
        int64 fiscal_year_gjahr PK
        string accounting_document_number_belnr PK
        string line_item_docln PK
        string general_ledger_account_racct
        string cost_center_rcntr
        string profit_center_prctr
        numeric amount_in_company_code_currency_hsl
        string debitcredit_indicator_drcrk
    }

    SUPPLIER_SPEND_ANALYSIS {
        string client_mandt PK
        string purchasing_document_number_ebeln PK
        string item_number_of_purchasing_document_ebelp PK
        string vendor_account_number_lifnr
        string plant_werks FK
        numeric spend_in_document_currency
    }
```

## 2. BigQuery Native Constraints (NOT ENFORCED)

The relational integrity of the lakehouse is enforced declaratively through BigQuery native constraints:

| Table | Constraint Name | Type | Key Columns | Referenced Table / Target |
|:---|:---|:---|:---|:---|
| `mart.customers` | `pk_customers` | `PRIMARY KEY` | `client_mandt`, `customer_number_kunnr` | - |
| `mart.materials` | `pk_materials` | `PRIMARY KEY` | `client_mandt`, `material_number_matnr` | - |
| `mart.plants` | `pk_plants` | `PRIMARY KEY` | `client_mandt`, `plant_werks` | - |
| `mart.sales_performance` | `pk_sales_performance` | `PRIMARY KEY` | `client_mandt`, `sales_document_number_vbeln`, `sales_document_item_number_posnr` | - |
| `mart.accounting_documents_header` | `pk_accounting_documents_header` | `PRIMARY KEY` | `client_mandt`, `company_code_bukrs`, `document_number_belnr`, `fiscal_year_gjahr` | - |
| `mart.accounting_documents_item` | `pk_accounting_documents_item` | `PRIMARY KEY` | `client_mandt`, `company_code_bukrs`, `document_number_belnr`, `fiscal_year_gjahr`, `line_item_buzei` | - |
| `mart.universal_journal_entry_line_items` | `pk_universal_journal_entry_line_items` | `PRIMARY KEY` | `client_rclnt`, `ledger_in_general_ledger_accounting_rldnr`, `company_code_rbukrs`, `fiscal_year_gjahr`, `accounting_document_number_belnr`, `line_item_docln` | - |
| `mart.sales_performance` | `fk_sales_performance_customers` | `FOREIGN KEY` | `client_mandt`, `sold_to_party_kunnr` | `mart.customers(client_mandt, customer_number_kunnr)` |
| `mart.sales_performance` | `fk_sales_performance_materials` | `FOREIGN KEY` | `client_mandt`, `material_number_matnr` | `mart.materials(client_mandt, material_number_matnr)` |
| `mart.accounting_documents_item` | `fk_accounting_item_to_header` | `FOREIGN KEY` | `client_mandt`, `company_code_bukrs`, `document_number_belnr`, `fiscal_year_gjahr` | `mart.accounting_documents_header(...)` |

## 3. Knowledge Catalog & AI Agent Grounding
These constraints are automatically harvested by **Google Knowledge Catalog** and queried by **Gemini Enterprise AI Agents** to dynamically construct SQL queries with joins without hallucinating foreign key paths.
