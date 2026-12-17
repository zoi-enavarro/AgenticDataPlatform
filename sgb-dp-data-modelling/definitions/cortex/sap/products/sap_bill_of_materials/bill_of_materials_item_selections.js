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
  "moduleId": "sap_bill_of_materials"
};
const tableConfig = {
  "tableName": "bill_of_materials_item_selections",
  "tags": [
    "sap",
    "manufacturing",
    "sap_pp",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "bill_of_materials",
      "namespaced_module_type": "cortex_sap_products_bill_of_materials",
      "module_id": "sap_bill_of_materials",
      "line_of_business": "manufacturing",
      "sap_module": "sap_pp",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Production Planning (PP) module in the Manufacturing domain and provides BOM item selection details mapping item nodes to alternative BOMs. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "bill_of_material_category_stlty": "Bill of Material Category, PK",
    "bill_of_material_stlnr": "Bill of Material, PK",
    "alternative_bill_of_material_stlal": "Alternative Bill of Material, PK",
    "item_node_stlkn": "Item Node, PK",
    "counter_stasz": "Counter, PK",
    "valid_from_datuv": "Valid From",
    "technical_status_from_techv": "Technical Status From",
    "change_number_aennr": "Change Number",
    "deletion_indicator_lkenz": "Deletion Indicator",
    "created_on_andat": "Created on",
    "created_by_annam": "Created by",
    "changed_on_aedat": "Changed on",
    "changed_by_aenam": "Changed by",
    "scheduled_on_dvdat": "Scheduled on",
    "date_shifted_by_dvnam": "Date Shifted by",
    "work_field_aehlp": "Work Field",
    "item_node_stvkn": "Item Node",
    "item_group_idpos": "Item Group",
    "component_variant_idvar": "Component Variant",
    "sort_key_logical_item_lpsrt": "Sort Key Within a Logical Item",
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
    "bill_of_material_category_stlty",
    "bill_of_material_stlnr",
    "alternative_bill_of_material_stlal",
    "item_node_stlkn",
    "counter_stasz"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  stas.mandt AS client_mandt,
  stas.stlty AS bill_of_material_category_stlty,
  stas.stlnr AS bill_of_material_stlnr,
  stas.stlal AS alternative_bill_of_material_stlal,
  stas.stlkn AS item_node_stlkn,
  stas.stasz AS counter_stasz,
  stas.datuv AS valid_from_datuv,
  stas.techv AS technical_status_from_techv,
  stas.aennr AS change_number_aennr,
  stas.lkenz AS deletion_indicator_lkenz,
  stas.andat AS created_on_andat,
  stas.annam AS created_by_annam,
  stas.aedat AS changed_on_aedat,
  stas.aenam AS changed_by_aenam,
  stas.dvdat AS scheduled_on_dvdat,
  stas.dvnam AS date_shifted_by_dvnam,
  stas.aehlp AS work_field_aehlp,
  stas.stvkn AS item_node_stvkn,
  stas.idpos AS item_group_idpos,
  stas.idvar AS component_variant_idvar,
  stas.lpsrt AS sort_key_logical_item_lpsrt,
  IFNULL(stas.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "stas")} AS stas
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["stas"])
])}
`
);
