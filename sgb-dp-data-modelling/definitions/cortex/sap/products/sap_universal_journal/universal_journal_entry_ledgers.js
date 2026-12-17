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
  "moduleId": "sap_universal_journal"
};
const tableConfig = {
  "tableName": "universal_journal_entry_ledgers",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "sap_co",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "table",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "universal_journal",
      "namespaced_module_type": "cortex_sap_products_universal_journal",
      "module_id": "sap_universal_journal",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA Financial Accounting (FI), Controlling (CO) module in the Finance domain and provides a master list of ledgers defined in S/4HANA from FINSC_LEDGER, enriched with multi-lingual text descriptions from FINSC_LEDGER_T. The data is captured at the granularity of Client (System), Ledger, and Language, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "ledger_rldnr": "Ledger, PK",
    "language_langu": "Language, PK",
    "ledger_name_name": "Ledger Name",
    "ledger_type_ledger_type": "Ledger Type",
    "extension_ledger_type_ext_ledger_type": "Extension Ledger Type",
    "owner_application_appl": "Owner Application",
    "sub_application_subappl": "Sub Application",
    "leading_ledger_indicator_xleading": "Leading Ledger Indicator",
    "underlying_ledger_core": "Underlying Ledger",
    "valuation_type_valutyp": "Valuation Type",
    "valuation_subtype_valusubtyp": "Valuation Subtype",
    "manual_postings_not_allowed_man_post_not_allwd": "Manual Postings Not Allowed",
    "accounting_principle_acc_principle": "Corporate Accounting Principle",
    "fallback_ledger_fallback_ledger": "Fallback Ledger",
    "technical_ledger_tech_ledger": "Technical Ledger",
    "cash_ledger_indicator_xcash_ledger": "Cash Ledger Indicator",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "table";
const publish_config = require("includes/publish_config.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "ledger_rldnr",
    "language_langu"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  finsc_ledger.mandt AS client_mandt,
  finsc_ledger.rldnr AS ledger_rldnr,
  finsc_ledger_t.langu AS language_langu,
  finsc_ledger_t.name AS ledger_name_name,
  finsc_ledger.ledger_type AS ledger_type_ledger_type,
  finsc_ledger.ext_ledger_type AS extension_ledger_type_ext_ledger_type,
  finsc_ledger.appl AS owner_application_appl,
  finsc_ledger.subappl AS sub_application_subappl,
  finsc_ledger.xleading AS leading_ledger_indicator_xleading,
  finsc_ledger.core AS underlying_ledger_core,
  finsc_ledger.valutyp AS valuation_type_valutyp,
  finsc_ledger.valusubtyp AS valuation_subtype_valusubtyp,
  finsc_ledger.man_post_not_allwd AS manual_postings_not_allowed_man_post_not_allwd,
  finsc_ledger.acc_principle AS accounting_principle_acc_principle,
  finsc_ledger.fallback_ledger AS fallback_ledger_fallback_ledger,
  finsc_ledger.tech_ledger AS technical_ledger_tech_ledger,
  finsc_ledger.xcash_ledger AS cash_ledger_indicator_xcash_ledger,
  GREATEST(
    IFNULL(finsc_ledger.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(finsc_ledger_t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "finsc_ledger")} AS finsc_ledger
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "finsc_ledger_t")} AS finsc_ledger_t
  ON finsc_ledger.mandt = finsc_ledger_t.mandt
  AND finsc_ledger.rldnr = finsc_ledger_t.rldnr
`
);
