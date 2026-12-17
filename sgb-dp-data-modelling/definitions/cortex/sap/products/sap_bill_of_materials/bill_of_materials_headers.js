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
  "tableName": "bill_of_materials_headers",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Production Planning (PP) module in the Manufacturing domain and provides BOM header details including validity dates, base quantities, and BOM status. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "bill_of_material_category_stlty": "Bill of Material Category, PK",
    "bill_of_material_stlnr": "Bill of Material, PK",
    "alternative_bill_of_material_stlal": "Alternative Bill of Material, PK",
    "counter_stkoz": "Counter, PK",
    "valid_from_datuv": "Valid From",
    "technical_status_from_techv": "Technical Status From",
    "change_number_aennr": "Change Number",
    "deletion_indicator_lkenz": "Deletion Indicator",
    "deletion_flag_loekz": "Deletion Flag",
    "previous_header_counter_vgkzl": "Previous Header Counter",
    "created_on_andat": "Created on",
    "created_by_annam": "Created by",
    "changed_on_aedat": "Changed on",
    "changed_by_aenam": "Changed by",
    "base_unit_of_measure_bmein": "Base Unit of Measure",
    "base_quantity_bmeng": "Base Quantity",
    "cad_indicator_cadkz": "Cad Indicator",
    "laboratory_office_labor": "Laboratory Or Office",
    "long_text_language_ltxsp": "Long Text Language",
    "alternative_text_stktx": "Alternative Text",
    "bill_of_material_status_stlst": "Bill of Material Status",
    "created_in_plant_wrkan": "Created in Plant",
    "scheduled_on_dvdat": "Scheduled on",
    "date_shifted_by_dvnam": "Date Shifted by",
    "work_field_aehlp": "Work Field",
    "ale_indicator_alekz": "ALE Indicator",
    "id_item_change_status_guidx": "Id Item Change Status",
    "valid_to_valid_to": "Valid to",
    "change_number_to_ecn_to": "Change Number to",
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
    "counter_stkoz"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  stko.mandt AS client_mandt,
  stko.stlty AS bill_of_material_category_stlty,
  stko.stlnr AS bill_of_material_stlnr,
  stko.stlal AS alternative_bill_of_material_stlal,
  stko.stkoz AS counter_stkoz,
  stko.datuv AS valid_from_datuv,
  stko.techv AS technical_status_from_techv,
  stko.aennr AS change_number_aennr,
  stko.lkenz AS deletion_indicator_lkenz,
  stko.loekz AS deletion_flag_loekz,
  stko.vgkzl AS previous_header_counter_vgkzl,
  stko.andat AS created_on_andat,
  stko.annam AS created_by_annam,
  stko.aedat AS changed_on_aedat,
  stko.aenam AS changed_by_aenam,
  stko.bmein AS base_unit_of_measure_bmein,
  stko.bmeng AS base_quantity_bmeng,
  stko.cadkz AS cad_indicator_cadkz,
  stko.labor AS laboratory_office_labor,
  stko.ltxsp AS long_text_language_ltxsp,
  stko.stktx AS alternative_text_stktx,
  stko.stlst AS bill_of_material_status_stlst,
  stko.wrkan AS created_in_plant_wrkan,
  stko.dvdat AS scheduled_on_dvdat,
  stko.dvnam AS date_shifted_by_dvnam,
  stko.aehlp AS work_field_aehlp,
  stko.alekz AS ale_indicator_alekz,
  stko.guidx AS id_item_change_status_guidx,
  stko.valid_to AS valid_to_valid_to,
  stko.ecn_to AS change_number_to_ecn_to,
  IFNULL(stko.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "stko")} AS stko
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["stko"])
])}
`
);
