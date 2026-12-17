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
  "moduleId": "sap_object_statuses"
};
const tableConfig = {
  "tableName": "individual_object_statuses",
  "tags": [
    "sap",
    "manufacturing",
    "sap_pp",
    "sap_co",
    "sap_ps",
    "source_aligned_product",
    "transactional",
    "hourly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "object_statuses",
      "namespaced_module_type": "cortex_sap_products_object_statuses",
      "module_id": "sap_object_statuses",
      "line_of_business": "manufacturing",
      "sap_module": "sap_pp",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Production Planning (PP), Controlling (CO), Project System (PS) module in the Manufacturing, Finance, Supply Chain domain and provides Individual status details for SAP objects. The data is captured at the granularity of Client (System), Object Number, and Status, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "object_number_objnr": "Object Number, PK",
    "status_stat": "Status, PK",
    "status_inactive_inact": "Status Inactive Flag",
    "change_number_chgnr": "Change Number",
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
    "object_number_objnr",
    "status_stat",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  jest.mandt AS client_mandt,
  jest.objnr AS object_number_objnr,
  jest.stat AS status_stat,
  jest.inact AS status_inactive_inact,
  jest.chgnr AS change_number_chgnr,
  IFNULL(jest.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "jest")} AS jest
${sql_helper.buildDynamicWhere([incremental.getFilter(ctx, ["jest"])])}
`
);
