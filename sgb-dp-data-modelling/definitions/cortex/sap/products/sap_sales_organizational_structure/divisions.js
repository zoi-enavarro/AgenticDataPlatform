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
  "moduleId": "sap_sales_organizational_structure"
};
const tableConfig = {
  "tableName": "divisions",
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
      "module_type": "sales_organizational_structure",
      "namespaced_module_type": "cortex_sap_products_sales_organizational_structure",
      "module_id": "sap_sales_organizational_structure",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides division master data from SAP TSPA, enriched with localized multi-lingual text descriptions from TSPAT. The data is captured at the granularity of Client (System), Division, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "division_spart": "Division, PK",
    "language_key_spras": "Language Key, PK",
    "name_vtext": "Name",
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
    "division_spart",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tspa.mandt as client_mandt,
  tspa.spart as division_spart,
  tspat.spras as language_key_spras,
  tspat.vtext as name_vtext,
  GREATEST(
    IFNULL(tspa.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(tspat.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tspa')} AS tspa
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tspat')} AS tspat
  ON tspa.mandt = tspat.mandt
  AND tspa.spart = tspat.spart
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tspa", "tspat"])
])}
`,
);
