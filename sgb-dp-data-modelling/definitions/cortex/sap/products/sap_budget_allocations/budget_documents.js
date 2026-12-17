/**
 * Copyright 2026 Google LLC
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

const moduleContext = {
  "moduleId": "sap_budget_allocations"
};
const tableConfig = {
  "tableName": "budget_documents",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "sap_ps",
    "sap_co",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "budget_allocations",
      "namespaced_module_type": "cortex_sap_products_budget_allocations",
      "module_id": "sap_budget_allocations",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Project System (PS), Controlling (CO) module in the Finance domain and provides Budget allocation document line items representing budget postings. The data is captured at the granularity of Client, Document Number, and Posting, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "document_number_belnr": "Document Number, PK",
    "posting_row_buzei": "Posting Row, PK",
    "total_value_transaction_currency_wtges": "Total Value in Transaction Currency",
    "total_value_local_currency_wlges": "Total Value in Local Currency",
    "cost_estimate_number_kalnr": "Cost Estimate Number",
    "costing_variant_klvar": "Costing Variant",
    "ledger_lednr": "Ledger",
    "object_number_objnr": "Object Number",
    "commitment_item_posit": "Internal Commitment Item (8)",
    "object_indicator_trgkz": "Object Indicator",
    "value_type_wrttp": "Value Type",
    "fund_geber": "Fund",
    "version_versn": "Version",
    "budget_type_vorga": "Budget Type",
    "transaction_currency_twaer": "Transaction Currency",
    "value_date_pldat": "Value Date",
    "exchange_rate_type_kurst": "Exchange Rate Type",
    "fiscal_year_gjahr": "Fiscal Year",
    "created_on_cpudt": "Created on",
    "created_by_usnam": "Created by",
    "line_item_total_sumbz": "Line Item Total",
    "document_date_bldat": "Document Date",
    "text_sgtext": "Text",
    "text_name_namtext": "Text Name",
    "deleted_line_items_delbz": "Deleted Line Items",
    "line_item_total_bpja_sum_bpja": "Line Item Total Bpja",
    "deleted_line_items_bpja_del_bpja": "Deleted Line Items Bpja",
    "line_item_total_bpge_sum_bpge": "Line Item Total Bpge",
    "deleted_line_items_bpge_del_bpge": "Deleted Line Items Bpge",
    "line_item_total_bppe_sum_bppe": "Line Item Total Bppe",
    "deleted_line_items_bppe_del_bppe": "Deleted Line Items Bppe",
    "referenced_document_number_fobel": "Referenced Document Number",
    "person_responsible_verant": "Person Responsible",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "incremental";
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");
const currency = require("includes/currency.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "document_number_belnr",
    "posting_row_buzei"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH currency_decimal AS (
  ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
)
SELECT
  bpvg.mandt AS client_mandt,
  bpvg.belnr AS document_number_belnr,
  bpvg.buzei AS posting_row_buzei,
  ${currency.amountWithDecimalShift("bpvg.wtges", "currency_decimal_twaer")} AS total_value_transaction_currency_wtges,
  bpvg.wlges AS total_value_local_currency_wlges,
  bpvg.kalnr AS cost_estimate_number_kalnr,
  bpvg.klvar AS costing_variant_klvar,
  bpvg.lednr AS ledger_lednr,
  bpvg.objnr AS object_number_objnr,
  bpvg.posit AS commitment_item_posit,
  bpvg.trgkz AS object_indicator_trgkz,
  bpvg.wrttp AS value_type_wrttp,
  bpvg.geber AS fund_geber,
  bpvg.versn AS version_versn,
  bpvg.vorga AS budget_type_vorga,
  bpvg.twaer AS transaction_currency_twaer,
  bpvg.pldat AS value_date_pldat,
  bpvg.kurst AS exchange_rate_type_kurst,
  bpvg.gjahr AS fiscal_year_gjahr,
  bpvg.cpudt AS created_on_cpudt,
  bpvg.usnam AS created_by_usnam,
  bpvg.sumbz AS line_item_total_sumbz,
  bpvg.bldat AS document_date_bldat,
  bpvg.sgtext AS text_sgtext,
  bpvg.namtext AS text_name_namtext,
  bpvg.delbz AS deleted_line_items_delbz,
  bpvg.sum_bpja AS line_item_total_bpja_sum_bpja,
  bpvg.del_bpja AS deleted_line_items_bpja_del_bpja,
  bpvg.sum_bpge AS line_item_total_bpge_sum_bpge,
  bpvg.del_bpge AS deleted_line_items_bpge_del_bpge,
  bpvg.sum_bppe AS line_item_total_bppe_sum_bppe,
  bpvg.del_bppe AS deleted_line_items_bppe_del_bppe,
  bpvg.fobel AS referenced_document_number_fobel,
  bpvg.verant AS person_responsible_verant,
  IFNULL(bpvg.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "bpvg")} AS bpvg
LEFT JOIN currency_decimal AS currency_decimal_twaer
  ON bpvg.twaer = currency_decimal_twaer.currkey
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["bpvg"])
])}
`
);
