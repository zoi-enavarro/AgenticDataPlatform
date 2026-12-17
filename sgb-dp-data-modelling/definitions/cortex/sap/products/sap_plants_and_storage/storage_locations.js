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
  "moduleId": "sap_plants_and_storage"
};
const tableConfig = {
  "tableName": "storage_locations",
  "tags": [
    "sap",
    "supply_chain",
    "sap_mm",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "plants_and_storage",
      "namespaced_module_type": "cortex_sap_products_plants_and_storage",
      "module_id": "sap_plants_and_storage",
      "line_of_business": "supply_chain",
      "sap_module": "sap_mm",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides warehouse/storage location master data from SAP T001L, mapping locations to their corresponding plants and divisions. The data is captured at the granularity of Client (System), Plant, and Storage Location, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "plant_werks": "Plant, PK",
    "storage_location_lgort": "Storage Location, PK",
    "storage_location_text_lgobe": "Description of Storage Location",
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
    "plant_werks",
    "storage_location_lgort"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t001l.mandt AS client_mandt,
  t001l.werks AS plant_werks,
  t001l.lgort AS storage_location_lgort,
  t001l.lgobe AS storage_location_text_lgobe,
  IFNULL(t001l.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t001l")} AS t001l
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t001l"])
])}
  `
);
