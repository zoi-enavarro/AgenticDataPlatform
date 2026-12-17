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
  "moduleId": "sap_asset_documents"
};
const tableConfig = {
  "tableName": "asset_accounting_statistical_line_items",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "asset_documents",
      "namespaced_module_type": "cortex_sap_products_asset_documents",
      "module_id": "sap_asset_documents",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA Financial Accounting (FI) module in the Finance domain and provides Asset Accounting Statistical Line Items (S/4HANA) - Captures statistical line items for asset postings from the SAP S/4HANA FAAT_DOC_IT table, including asset number, depreciation area, transaction type, posted amounts in company code and global currencies, and document metadata, enriched with calendar date dimensions. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "company_code_bukrs": "Company Code, PK",
    "asset_number_anln1": "Asset Number, PK",
    "asset_subnumber_anln2": "Asset Subnumber, PK",
    "fiscal_year_gjahr": "Fiscal Year, PK",
    "reference_procedure_awtyp": "Reference Procedure, PK",
    "reference_document_awref": "Reference Document Number, PK",
    "reference_org_unit_aworg": "Reference Organizational Unit, PK",
    "logical_system_source_awsys": "Logical System of Source Document, PK",
    "sub_transaction_subta": "Sub Transaction, PK",
    "depreciation_area_afabe": "Depreciation Area, PK",
    "sla_line_item_type_slalittype": "Subledger Accounting Line Item Type, PK",
    "debit_credit_indicator_drcrk": "Debit/Credit Indicator, PK",
    "reference_document_line_item_awitem": "Reference Document Line Item",
    "ledger_group_ldgrp": "Ledger Group",
    "gl_transaction_type_vorgn": "Transaction Type for Gl",
    "posting_date_budat": "Posting Date in the Document",
    "asset_value_date_bzdat": "Asset Value Date",
    "posting_period_poper": "Posting Period",
    "transaction_type_bwasl": "Asset Transaction Type",
    "transaction_type_category_movcat": "Transaction Type Category",
    "amount_posted_in_company_code_currency_hsl": "Amount Posted in Company Code Currency",
    "amount_posted_in_global_currency_ksl": "Amount Posted in Global Currency",
    "company_code_currency_rhcur": "Company Code Currency Key",
    "global_currency_rkcur": "Global Currency Key",
    "document_date_bldat": "Document Date in Document",
    "entry_date_cpudt": "Day on Which Accounting Document Was Entered",
    "entry_time_cputm": "Time of Entry",
    "user_name_usnam": "User Name",
    "transaction_code_tcode": "Transaction Code",
    "text_sgtxt": "Item Text",
    "reference_document_number_xblnr": "Reference Document Number",
    "assignment_number_zuonr": "Assignment Number",
    "year_of_document_date_bldat": "Calendar Year of Document Date",
    "month_of_document_date_bldat": "Calendar Month of Document Date",
    "quarter_of_document_date_bldat": "Calendar Quarter of Document Date",
    "week_of_document_date_bldat": "Calendar Week of Document Date",
    "year_of_posting_date_budat": "Calendar Year of Posting Date",
    "month_of_posting_date_budat": "Calendar Month of Posting Date",
    "quarter_of_posting_date_budat": "Calendar Quarter of Posting Date",
    "week_of_posting_date_budat": "Calendar Week of Posting Date",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "incremental";
const currency = require("includes/currency.js");
const date = require("includes/date.js");
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "company_code_bukrs",
    "asset_number_anln1",
    "asset_subnumber_anln2",
    "fiscal_year_gjahr",
    "reference_procedure_awtyp",
    "reference_document_awref",
    "reference_org_unit_aworg",
    "logical_system_source_awsys",
    "sub_transaction_subta",
    "depreciation_area_afabe",
    "sla_line_item_type_slalittype",
    "debit_credit_indicator_drcrk"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH 
  date_dimension AS (
    ${date.getDateDimension()}
  ),
  currency_decimal AS (
    ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
  )
SELECT
  faat_doc_it.mandt AS client_mandt,
  faat_doc_it.bukrs AS company_code_bukrs,
  faat_doc_it.anln1 AS asset_number_anln1,
  faat_doc_it.anln2 AS asset_subnumber_anln2,
  faat_doc_it.gjahr AS fiscal_year_gjahr,
  faat_doc_it.awtyp AS reference_procedure_awtyp,
  faat_doc_it.awref AS reference_document_awref,
  faat_doc_it.aworg AS reference_org_unit_aworg,
  faat_doc_it.awsys AS logical_system_source_awsys,
  faat_doc_it.subta AS sub_transaction_subta,
  faat_doc_it.afabe AS depreciation_area_afabe,
  faat_doc_it.slalittype AS sla_line_item_type_slalittype,
  faat_doc_it.drcrk AS debit_credit_indicator_drcrk,
  faat_doc_it.awitem AS reference_document_line_item_awitem,
  faat_doc_it.ldgrp AS ledger_group_ldgrp,
  faat_doc_it.vorgn AS gl_transaction_type_vorgn,
  faat_doc_it.budat AS posting_date_budat,
  faat_doc_it.bzdat AS asset_value_date_bzdat,
  faat_doc_it.poper AS posting_period_poper,
  faat_doc_it.bwasl AS transaction_type_bwasl,
  faat_doc_it.movcat AS transaction_type_category_movcat,
  ${currency.amountWithDecimalShift("faat_doc_it.hsl", "curr_local")} AS amount_posted_in_company_code_currency_hsl,
  ${currency.amountWithDecimalShift("faat_doc_it.ksl", "curr_global")} AS amount_posted_in_global_currency_ksl,
  faat_doc_it.rhcur AS company_code_currency_rhcur,
  faat_doc_it.rkcur AS global_currency_rkcur,
  faat_doc_it.bldat AS document_date_bldat,
  faat_doc_it.cpudt AS entry_date_cpudt,
  faat_doc_it.cputm AS entry_time_cputm,
  faat_doc_it.usnam AS user_name_usnam,
  faat_doc_it.tcode AS transaction_code_tcode,
  faat_doc_it.sgtxt AS text_sgtxt,
  faat_doc_it.xblnr AS reference_document_number_xblnr,
  faat_doc_it.zuonr AS assignment_number_zuonr,
  dimensional_date_bldat.cal_year AS year_of_document_date_bldat,
  dimensional_date_bldat.cal_month AS month_of_document_date_bldat,
  dimensional_date_bldat.cal_quarter AS quarter_of_document_date_bldat,
  dimensional_date_bldat.cal_week AS week_of_document_date_bldat,
  dimensional_date_budat.cal_year AS year_of_posting_date_budat,
  dimensional_date_budat.cal_month AS month_of_posting_date_budat,
  dimensional_date_budat.cal_quarter AS quarter_of_posting_date_budat,
  dimensional_date_budat.cal_week AS week_of_posting_date_budat,
  IFNULL(
    faat_doc_it.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "faat_doc_it")} AS faat_doc_it
LEFT JOIN currency_decimal AS curr_local
  ON faat_doc_it.rhcur = curr_local.currkey
LEFT JOIN currency_decimal AS curr_global
  ON faat_doc_it.rkcur = curr_global.currkey
LEFT JOIN date_dimension AS dimensional_date_bldat
  ON faat_doc_it.bldat = dimensional_date_bldat.date
LEFT JOIN date_dimension AS dimensional_date_budat
  ON faat_doc_it.budat = dimensional_date_budat.date
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["faat_doc_it"])
])}
`,
);
