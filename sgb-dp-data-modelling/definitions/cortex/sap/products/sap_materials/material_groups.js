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
  "moduleId": "sap_materials"
};
const tableConfig = {
  "tableName": "material_groups",
  "tags": [
    "sap",
    "supply_chain",
    "source_aligned_product",
    "sap_mm",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "materials",
      "namespaced_module_type": "cortex_sap_products_materials",
      "module_id": "sap_materials",
      "line_of_business": "supply_chain",
      "sap_module": "sap_mm",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides a catalog of material group classifications from SAP T023 and T023T, grouping materials for inventory valuation, purchasing controls, and structured sales analysis. The data is captured at the granularity of Client (System), Material Group, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "material_group_matkl": "Material Group, PK",
    "language_key_spras": "Language Key, PK",
    "material_group_name_wgbez": "Material Group Description",
    "material_group_name_long_wgbez60": "Material Group Description (Long)",
    "division_spart": "Division",
    "department_abtnr": "Department Number",
    "asset_class_anlkl": "Asset Class",
    "authorization_group_begru": "Authorization Group",
    "valuation_class_bklas": "Valuation Class",
    "purchasing_value_key_ekwsl": "Purchasing Value Key",
    "default_unit_of_weight_gewei": "Default Unit of Weight",
    "price_level_group_price_group": "Price Level Group",
    "scenario_def_schdsc": "Scenario",
    "ncm_code_j_1bnbm": "Ncm Code",
    "logist_reference_lref3": "Logistic Reference",
    "reference_group_ref_material_wwgda": "Reference Material Group",
    "group_material_wwgpa": "Material Group Material",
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
    "language_key_spras",
    "material_group_matkl",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t023.mandt AS client_mandt,
  t023.matkl AS material_group_matkl,
  t023t.spras AS language_key_spras,
  t023t.wgbez AS material_group_name_wgbez,
  t023t.wgbez60 AS material_group_name_long_wgbez60,
  t023.spart AS division_spart,
  t023.abtnr AS department_abtnr,
  t023.anlkl AS asset_class_anlkl,
  t023.begru AS authorization_group_begru,
  t023.bklas AS valuation_class_bklas,
  t023.ekwsl AS purchasing_value_key_ekwsl,
  t023.gewei AS default_unit_of_weight_gewei,
  t023.price_group AS price_level_group_price_group,
  t023.def_schdsc AS scenario_def_schdsc,
  t023.j_1bnbm AS ncm_code_j_1bnbm,
  t023.lref3 AS logist_reference_lref3,
  t023.wwgda AS reference_group_ref_material_wwgda,
  t023.wwgpa AS group_material_wwgpa,
  -- SAFE GREATEST: Protects against NULLs if Text is missing
  GREATEST(
    IFNULL(t023.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t023t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 't023')} AS t023
INNER JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 't023t')} AS t023t
  ON t023.mandt = t023t.mandt
  AND t023.matkl = t023t.matkl
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t023", "t023t"])
])}
`
);
