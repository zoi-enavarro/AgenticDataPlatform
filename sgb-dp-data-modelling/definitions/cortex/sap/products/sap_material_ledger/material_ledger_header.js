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
  "moduleId": "sap_material_ledger"
};
const tableConfig = {
  "tableName": "material_ledger_header",
  "tags": [
    "sap",
    "supply_chain",
    "sap_mm",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "material_ledger",
      "namespaced_module_type": "cortex_sap_products_material_ledger",
      "module_id": "sap_material_ledger",
      "line_of_business": "supply_chain",
      "sap_module": "sap_mm",
      "data_class": "transactional"
    }
  },
  "description": "Contains master records (from CKMLHD) linking a material, plant, and valuation type to a unique valuation header number (kalnr).",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "valuation_header_kalnr": "Valuation Header Number, PK",
    "material_number_matnr": "Material Number",
    "valuation_area_bwkey": "Valuation Area",
    "valuation_type_bwtar": "Valuation Type",
    "price_determination_control_mlast": "Material Price Determination Control Indicator",
    "movement_data_exists_xabrech": "Indicator: Movements Have Occurred Since the Last Price Determination",
    "last_price_determination_date_abrechdat": "Date of the Last Successful Price Determination",
    "last_price_determination_time_abrechuhr": "Time of the Last Successful Price Determination",
    "special_stock_valuation_kzbws": "Valuation Indicator for Special Stock",
    "vendor_stock_valuation_xobew": "Valuation Indicator for Vendor Stock",
    "special_stock_indicator_sobkz": "Special Stock Indicator",
    "sales_document_vbeln": "Sales Document Number",
    "sales_document_item_posnr": "Sales Document Item Number",
    "wbs_element_pspnr": "WBS Element",
    "vendor_lifnr": "Vendor Account Number",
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
    "valuation_header_kalnr"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  ckmlhd.mandt AS client_mandt,
  ckmlhd.kalnr AS valuation_header_kalnr,
  ckmlhd.matnr AS material_number_matnr,
  ckmlhd.bwkey AS valuation_area_bwkey,
  ckmlhd.bwtar AS valuation_type_bwtar,
  ckmlhd.mlast AS price_determination_control_mlast,
  ckmlhd.xabrech AS movement_data_exists_xabrech,
  ckmlhd.abrechdat AS last_price_determination_date_abrechdat,
  ckmlhd.abrechuhr AS last_price_determination_time_abrechuhr,
  ckmlhd.kzbws AS special_stock_valuation_kzbws,
  ckmlhd.xobew AS vendor_stock_valuation_xobew,
  ckmlhd.sobkz AS special_stock_indicator_sobkz,
  ckmlhd.vbeln AS sales_document_vbeln,
  ckmlhd.posnr AS sales_document_item_posnr,
  ckmlhd.pspnr AS wbs_element_pspnr,
  ckmlhd.lifnr AS vendor_lifnr,
  IFNULL(ckmlhd.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "ckmlhd")} AS ckmlhd
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["ckmlhd"])
])}
`
);
