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
  "moduleId": "sap_general_ledger_accounts"
};
const tableConfig = {
  "tableName": "general_ledger_accounts",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "general_ledger_accounts",
      "namespaced_module_type": "cortex_sap_products_general_ledger_accounts",
      "module_id": "sap_general_ledger_accounts",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides a comprehensive and unified view of General Ledger (G/L) accounts at the Chart of Accounts level. By joining general account details (such as account category, group, deletion/block indicators) with their corresponding multi-language descriptions, it supports financial reporting, GL reconciliation, compliance auditing, and general ledger consolidation. The data is captured at the granularity of Client (System), Chart Of Accounts, G L Account Number, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "chart_of_accounts_ktopl": "Chart of Accounts, PK",
    "gl_account_number_saknr": "G/L Account Number, PK",
    "language_key_spras": "Language Key, PK",
    "balance_sheet_account_xbilk": "Indicator: Account Is a Balance Sheet Account?",
    "gl_account_sakan": "G/L Account Number",
    "group_account_number_bilkt": "Group Account Number",
    "created_on_erdat": "Date on Which the Record Was Created",
    "created_by_ernam": "Name of Person Who Created the Object",
    "pl_statement_account_type_gvtyp": "P&L Statement Account Type",
    "account_group_ktoks": "G/L Account Group",
    "sample_account_mustr": "Number of the Sample Account",
    "trading_partner_vbund": "Company Id of Trading Partner",
    "marked_for_deletion_xloev": "Indicator: Account Marked for Deletion?",
    "blocked_for_creation_xspea": "Indicator: Account Is Blocked for Creation?",
    "blocked_for_posting_xspeb": "Indicator: Account Is Blocked for Posting?",
    "blocked_for_planning_xspep": "Indicator: Account Is Blocked for Planning?",
    "search_term_mcod1": "Search Term for Using Matchcode",
    "functional_area_func_area": "Functional Area",
    "short_text_txt20": "G/L Account Short Text",
    "gl_account_long_text_txt50": "G/L Account Long Text",
    "gl_long_text_mcod1": "Search Term for Matchcode Search",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "incremental";
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "chart_of_accounts_ktopl",
    "gl_account_number_saknr",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  ska1.mandt AS client_mandt,
  ska1.ktopl AS chart_of_accounts_ktopl,
  ska1.saknr AS gl_account_number_saknr,
  skat.spras AS language_key_spras,
  ska1.xbilk AS balance_sheet_account_xbilk,
  ska1.sakan AS gl_account_sakan,
  ska1.bilkt AS group_account_number_bilkt,
  ska1.erdat AS created_on_erdat,
  ska1.ernam AS created_by_ernam,
  ska1.gvtyp AS pl_statement_account_type_gvtyp,
  ska1.ktoks AS account_group_ktoks,
  ska1.mustr AS sample_account_mustr,
  ska1.vbund AS trading_partner_vbund,
  ska1.xloev AS marked_for_deletion_xloev,
  ska1.xspea AS blocked_for_creation_xspea,
  ska1.xspeb AS blocked_for_posting_xspeb,
  ska1.xspep AS blocked_for_planning_xspep,
  ska1.mcod1 AS search_term_mcod1,
  ska1.func_area AS functional_area_func_area,
  skat.txt20 AS short_text_txt20,
  skat.txt50 AS gl_account_long_text_txt50,
  skat.mcod1 AS gl_long_text_mcod1,
  GREATEST(
    IFNULL(ska1.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(skat.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "ska1")} AS ska1
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "skat")} AS skat
  ON ska1.mandt = skat.mandt
  AND ska1.ktopl = skat.ktopl
  AND ska1.saknr = skat.saknr
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["ska1", "skat"])
])}
`
);
