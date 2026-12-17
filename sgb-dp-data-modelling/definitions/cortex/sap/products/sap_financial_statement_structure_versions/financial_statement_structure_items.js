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
  "moduleId": "sap_financial_statement_structure_versions"
};
const tableConfig = {
  "tableName": "financial_statement_structure_items",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "financial_statement_structure_versions",
      "namespaced_module_type": "cortex_sap_products_financial_statement_structure_versions",
      "module_id": "sap_financial_statement_structure_versions",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides hierarchical node items and structure layouts for Financial Statement Versions from SAP FAGL_011PC to automate balance sheet and P&L hierarchy generation. The data is captured at the granularity of Client (System), Financial Statement Version, and Node Id, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "financial_statement_version_versn": "Fs Version, PK",
    "node_id_id": "Node Id, PK",
    "node_type_type": "Type",
    "financial_statement_item_ergsl": "Financial Statement Item",
    "parent_node_id_parent": "Parent Node Id",
    "child_node_id_child": "Child Node Id",
    "next_node_id_nextn": "Next Node Id",
    "hierarchy_level_stufe": "Hierarchy Level",
    "totals_indicator_summe": "Indicator: Totals",
    "change_sign_indicator_sign": "Change of Sign (+/-)",
    "changed_on_date_aedat": "Changed on",
    "changed_by_user_usnam": "User Name",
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
    "financial_statement_version_versn",
    "node_id_id"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  fagl_011pc.mandt AS client_mandt,
  fagl_011pc.versn AS financial_statement_version_versn,
  fagl_011pc.id AS node_id_id,
  fagl_011pc.type AS node_type_type,
  fagl_011pc.ergsl AS financial_statement_item_ergsl,
  fagl_011pc.parent AS parent_node_id_parent,
  fagl_011pc.child AS child_node_id_child,
  fagl_011pc.nextn AS next_node_id_nextn,
  fagl_011pc.stufe AS hierarchy_level_stufe,
  fagl_011pc.summe AS totals_indicator_summe,
  fagl_011pc.sign AS change_sign_indicator_sign,
  fagl_011pc.aedat AS changed_on_date_aedat,
  fagl_011pc.usnam AS changed_by_user_usnam,
  IFNULL(fagl_011pc.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "fagl_011pc")} AS fagl_011pc
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["fagl_011pc"])
])}
`
);
