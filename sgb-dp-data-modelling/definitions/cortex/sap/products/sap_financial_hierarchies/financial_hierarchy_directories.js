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
  "moduleId": "sap_financial_hierarchies"
};
const tableConfig = {
  "tableName": "financial_hierarchy_directories",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "sap_co",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "financial_hierarchies",
      "namespaced_module_type": "cortex_sap_products_financial_hierarchies",
      "module_id": "sap_financial_hierarchies",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA Financial Accounting (FI), Controlling (CO) module in the Finance domain and provides Directory of financial hierarchies. Base view of `hrrp_directory`. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "hierarchy_id_hryid": "Hierarchy Id, PK",
    "hierarchy_version_hryver": "Hierarchy Version, PK",
    "valid_to_hryvalto": "Valid to, PK",
    "valid_from_hryvalfrom": "Valid From",
    "hierarchy_type_hrytyp": "Hierarchy Type",
    "last_updated_at_updtime": "Last Updated At",
    "last_changed_by_upduser": "Last Changed by",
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
    "hierarchy_id_hryid",
    "hierarchy_version_hryver",
    "valid_to_hryvalto",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  mandt AS client_mandt,
  hryid AS hierarchy_id_hryid,
  hryver AS hierarchy_version_hryver,
  hryvalto AS valid_to_hryvalto,
  hryvalfrom AS valid_from_hryvalfrom,
  hrytyp AS hierarchy_type_hrytyp,
  updtime AS last_updated_at_updtime,
  upduser AS last_changed_by_upduser,
  IFNULL(recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'hrrp_directory')} AS hrrp_directory
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["hrrp_directory"])
])}
`
);
