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
  "tableName": "distribution_channels",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides a master dictionary of distribution channels from SAP TVTW, enriched with multi-lingual names from TVTWT. The data is captured at the granularity of Client (System), Distribution Channel, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "distribution_channel_vtweg": "Distribution Channel, PK",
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
    "distribution_channel_vtweg",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tvtw.mandt as client_mandt,
  tvtw.vtweg as distribution_channel_vtweg,
  tvtwt.spras as language_key_spras,
  tvtwt.vtext as name_vtext,
  GREATEST(
    IFNULL(tvtw.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(tvtwt.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tvtw')} AS tvtw
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tvtwt')} AS tvtwt
  ON tvtw.mandt = tvtwt.mandt
  AND tvtw.vtweg = tvtwt.vtweg
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tvtw", "tvtwt"])
])}
`,
);
