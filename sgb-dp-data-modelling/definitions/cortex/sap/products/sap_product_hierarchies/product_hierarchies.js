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
  "moduleId": "sap_product_hierarchies"
};
const tableConfig = {
  "tableName": "product_hierarchies",
  "tags": [
    "sap",
    "manufacturing",
    "sales",
    "sap_sd",
    "sap_mm",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "product_hierarchies",
      "namespaced_module_type": "cortex_sap_products_product_hierarchies",
      "module_id": "sap_product_hierarchies",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD), Materials Management (MM) module in the Sales, Supply Chain domain and provides Master data for product hierarchies, including node codes, levels, and descriptions. The data is captured at the granularity of Client (System), Language Key, and Product Hierarchy, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "product_hierarchy_prodh": "Product Hierarchy, PK",
    "language_key_spras": "Language Key, PK",
    "level_number_stufe": "Number of the Level in the Product Hierarchy",
    "description_vtext": "Description",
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
    "product_hierarchy_prodh",
    "language_key_spras",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t179.mandt AS client_mandt,
  t179.prodh AS product_hierarchy_prodh,
  t179t.spras AS language_key_spras,
  t179.stufe AS level_number_stufe,
  t179t.vtext AS description_vtext,
  GREATEST(
    IFNULL(t179.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t179t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 't179')} AS t179
INNER JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 't179t')} AS t179t
  ON t179.mandt = t179t.mandt
  AND t179.prodh = t179t.prodh
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t179", "t179t"])
])}
`
);
