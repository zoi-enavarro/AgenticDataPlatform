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
  "moduleId": "sap_billing_documents"
};
const tableConfig = {
  "tableName": "billing_blocking_reasons",
  "tags": [
    "sap",
    "sales",
    "sap_sd",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "billing_documents",
      "namespaced_module_type": "cortex_sap_products_billing_documents",
      "module_id": "sap_billing_documents",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides language-specific descriptions and codes of reasons for blocking billing documents from SAP TVFST to support order-to-cash process flow auditing. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "language_key_spras": "Language Key, PK",
    "block_faksp": "Block, PK",
    "billing_blocking_reason_vtext": "Billing Block Description",
    "recordstamp": "Recordstamp",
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
    "language_key_spras",
    "block_faksp"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tvfst.mandt AS client_mandt,
  tvfst.spras AS language_key_spras,
  tvfst.faksp AS block_faksp,
  tvfst.vtext AS billing_blocking_reason_vtext,
  tvfst.recordstamp as recordstamp,
  IFNULL(tvfst.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tvfst')} AS tvfst
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tvfst"])
])}
`
);
