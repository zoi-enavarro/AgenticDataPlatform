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
  "moduleId": "sap_financial_statement_structure_versions"
};
const tableConfig = {
  "tableName": "financial_statement_structure_texts",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "financial_statement_structure_versions",
      "namespaced_module_type": "cortex_sap_products_financial_statement_structure_versions",
      "module_id": "sap_financial_statement_structure_versions",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides language-dependent text descriptions for Financial Statement Items from SAP FAGL_011QT to support financial reporting hierarchies. The data is captured at the granularity of Client (System), Financial Statement Version, Language Key, Financial Statement Item, Text Type, and Line Number, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "financial_statement_version_versn": "Fs Version, PK",
    "language_key_spras": "Language Key, PK",
    "financial_statement_item_ergsl": "Financial Statement Item, PK",
    "text_type_txtyp": "Text Type, PK",
    "line_number_zeile": "Line, PK",
    "financial_statement_item_text_txt45": "Text",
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
    "financial_statement_version_versn",
    "language_key_spras",
    "financial_statement_item_ergsl",
    "text_type_txtyp",
    "line_number_zeile"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  fagl_011qt.mandt AS client_mandt,
  fagl_011qt.versn AS financial_statement_version_versn,
  fagl_011qt.spras AS language_key_spras,
  fagl_011qt.ergsl AS financial_statement_item_ergsl,
  fagl_011qt.txtyp AS text_type_txtyp,
  fagl_011qt.zeile AS line_number_zeile,
  fagl_011qt.txt45 AS financial_statement_item_text_txt45,
  IFNULL(fagl_011qt.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "fagl_011qt")} AS fagl_011qt
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["fagl_011qt"])
])}
`
);
