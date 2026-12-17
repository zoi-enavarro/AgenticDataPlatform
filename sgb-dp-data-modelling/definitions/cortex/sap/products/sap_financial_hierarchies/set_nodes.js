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
  "tableName": "set_nodes",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Controlling (CO) module in the Finance domain and provides Base view of `setnode` containing lower-level sets in sets. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "set_class_setclass": "Set Class, PK",
    "subclass_subclass": "Organizational Unit, PK",
    "set_name_setname": "Set Name, PK",
    "line_id_lineid": "Set Line, PK",
    "subset_class_subsetcls": "Subset Class",
    "subset_subclass_subsetscls": "Subset Subclass",
    "subset_name_subsetname": "Subset Name",
    "sequence_number_seqnr": "Sequence Number",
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
    "set_name_setname",
    "line_id_lineid",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  mandt AS client_mandt,
  setclass AS set_class_setclass,
  subclass AS subclass_subclass,
  setname AS set_name_setname,
  lineid AS line_id_lineid,
  subsetcls AS subset_class_subsetcls,
  subsetscls AS subset_subclass_subsetscls,
  subsetname AS subset_name_subsetname,
  seqnr AS sequence_number_seqnr,
  IFNULL(recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'setnode')} AS setnode
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["setnode"])
])}
`
);
