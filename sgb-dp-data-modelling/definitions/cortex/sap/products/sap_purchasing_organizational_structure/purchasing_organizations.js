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
  "moduleId": "sap_purchasing_organizational_structure"
};
const tableConfig = {
  "tableName": "purchasing_organizations",
  "tags": [
    "sap",
    "supply_chain",
    "sap_mm",
    "source_aligned_product",
    "masterdata",
    "hourly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "purchasing_organizational_structure",
      "namespaced_module_type": "cortex_sap_products_purchasing_organizational_structure",
      "module_id": "sap_purchasing_organizational_structure",
      "line_of_business": "supply_chain",
      "sap_module": "sap_mm",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides purchasing hierarchy master data from SAP T024E, mapping individual purchasing organization units to descriptions and assigned company codes (BUKRS). The data is captured at the granularity of Client (System) and Purchasing Organization, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "purchasing_organization_ekorg": "Purchasing Organization, PK",
    "purchasing_organization_text_ekotx": "Description of Purchasing Organization",
    "company_code_bukrs": "Company Code",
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
    "purchasing_organization_ekorg"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t024e.mandt as client_mandt,
  t024e.ekorg as purchasing_organization_ekorg,
  t024e.ekotx as purchasing_organization_text_ekotx,
  t024e.bukrs as company_code_bukrs,
  IFNULL(
    t024e.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 't024e')} AS t024e
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t024e"])
])}
`,
);
