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
  "moduleId": "sap_controlling_areas_and_cost_elements"
};
const tableConfig = {
  "tableName": "controlling_area_assignment",
  "tags": [
    "sap",
    "finance",
    "sap_co",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "controlling_areas_and_cost_elements",
      "namespaced_module_type": "cortex_sap_products_controlling_areas_and_cost_elements",
      "module_id": "sap_controlling_areas_and_cost_elements",
      "line_of_business": "finance",
      "sap_module": "sap_co",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Controlling (CO) module in the Finance domain and provides Maps company codes and business areas to their designated controlling areas from TKA02, facilitating cross-company controlling relationships and fiscal consolidation routing. The data is captured at the granularity of Client (System), Company Code, and Business Area, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "company_code_bukrs": "Company Code, PK",
    "business_area_gsber": "Business Area, PK",
    "controlling_area_kokrs": "Controlling Area",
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
    "company_code_bukrs",
    "business_area_gsber"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tka02.mandt AS client_mandt,
  tka02.bukrs AS company_code_bukrs,
  tka02.gsber AS business_area_gsber,
  tka02.kokrs AS controlling_area_kokrs,
  IFNULL(tka02.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM 
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "tka02")} AS tka02
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tka02"])
])}
`
);
