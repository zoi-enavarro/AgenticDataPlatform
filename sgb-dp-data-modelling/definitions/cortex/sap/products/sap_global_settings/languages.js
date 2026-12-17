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
  "moduleId": "sap_global_settings"
};
const tableConfig = {
  "tableName": "languages",
  "tags": [
    "sap",
    "cross_domain",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "consumption_product",
      "module_type": "global_settings",
      "namespaced_module_type": "cortex_sap_products_global_settings",
      "module_id": "sap_global_settings",
      "line_of_business": "cross_domain",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM), Controlling (CO), Production Planning (PP), Project System (PS) module in the Cross-Functional domain and provides a system-wide language dictionary from SAP T002 and T002T mapping language keys to standardized names to support multilingual localized reporting settings. The data is captured at the granularity of Language Key and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "language_key_spras": "Language Key, PK",
    "iso_code_laiso": "Language Iso Code",
    "description_language_sprsl": "Description Language, PK",
    "language_name_sptxt": "Name of the Language",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "view";
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "language_key_spras",
    "description_language_sprsl"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t002.spras AS language_key_spras,
  t002.laiso AS iso_code_laiso,
  t002t.sprsl AS description_language_sprsl,
  t002t.sptxt AS language_name_sptxt,
  GREATEST(
    IFNULL(t002.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t002t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM 
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t002")} AS t002
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t002t")} AS t002t
  ON t002.spras = t002t.spras
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t002", "t002t"])
])}
`
);
