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
  "tableName": "cost_center_group_hierarchy",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Controlling (CO) module in the Finance domain and provides Master data / hierarchy for Cost Center Groups. In S/4HANA, this is the HANA-optimized hierarchy. In ECC, it is the master data (texts) for cost center sets. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "set_class_setclass": "Set Class, PK",
    "subclass_subclass": "Organizational Unit, PK",
    "hierarchy_base_hierbase": "Set Name, PK",
    "successor_node_succ": "Node, PK",
    "predecessor_node_pred": "Node",
    "hierarchy_level_hlevel": "Level",
    "set_id_setid": "Set Id",
    "set_name_setname": "Set Name",
    "value_count_vcount": "Counter Values",
    "search_field_searchfld": "Search Field",
    "old_line_number_old_line": "Set Line",
    "value_from_value_from": "From Value",
    "value_to_value_to": "To Value",
    "object_number_objnr": "Object Number",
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
    "set_class_setclass",
    "subclass_subclass",
    "hierarchy_base_hierbase",
    "successor_node_succ",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  mandt AS client_mandt,
  setclass AS set_class_setclass,
  subclass AS subclass_subclass,
  hierbase AS hierarchy_base_hierbase,
  CAST(succ AS STRING) AS successor_node_succ,
  CAST(pred AS STRING) AS predecessor_node_pred,
  hlevel AS hierarchy_level_hlevel,
  setid AS set_id_setid,
  setname AS set_name_setname,
  vcount AS value_count_vcount,
  searchfld AS search_field_searchfld,
  old_line AS old_line_number_old_line,
  value_from AS value_from_value_from,
  value_to AS value_to_value_to,
  objnr AS object_number_objnr,
  IFNULL(recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'sethanahier0101')} AS sethanahier0101
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["sethanahier0101"])
])}
`
);
