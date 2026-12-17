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
  "tableName": "material_plants",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides plant-specific material data from SAP MARC, tracking deletion flags, batch management indicators, plant-specific statuses, and safety stock levels. The data is captured at the granularity of Client (System), Material Number, and Plant, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "material_number_matnr": "Material Number, PK",
    "language_key_spras": "Language Key, PK",
    "material_text_maktx": "Material Description",
    "plant_werks": "Plant, PK",
    "plant_name_name1": "Plant Name",
    "maintenance_status_pstat": "Maintenance Status",
    "flag_material_for_deletion_at_plant_level_lvorm": "Flag Material for Deletion At Plant Level",
    "valuation_category_bwtty": "Valuation Category",
    "batch_management_indicator_xchar": "Batch Management Indicator",
    "plant_specific_material_status_mmsta": "Plant-Specific Material Status",
    "date_from_which_the_plant_specific_material_status_is_valid_mmstd": "Date From Which the Plant-Specific Material Status Is Valid",
    "safety_stock_eisbe": "Safety Stock",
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
    "material_number_matnr",
    "plant_werks",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
    (ctx) => `
SELECT
  marc.mandt as client_mandt,
  marc.matnr as material_number_matnr,
  makt.spras AS language_key_spras,
  makt.maktx AS material_text_maktx,
  marc.werks as plant_werks,
  t001w.name1 AS plant_name_name1,
  marc.pstat as maintenance_status_pstat,
  marc.lvorm as flag_material_for_deletion_at_plant_level_lvorm,
  marc.bwtty as valuation_category_bwtty,
  marc.xchar as batch_management_indicator_xchar,
  marc.mmsta as plant_specific_material_status_mmsta,
  marc.mmstd as date_from_which_the_plant_specific_material_status_is_valid_mmstd,
  marc.eisbe as safety_stock_eisbe,
  GREATEST(
    IFNULL(marc.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(makt.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t001w.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "marc")} AS marc
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "makt")} AS makt
  ON marc.mandt = makt.mandt AND marc.matnr = makt.matnr
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t001w")} AS t001w
  ON marc.mandt = t001w.mandt AND marc.werks = t001w.werks
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["marc", "makt", "t001w"])
])}
`
);
