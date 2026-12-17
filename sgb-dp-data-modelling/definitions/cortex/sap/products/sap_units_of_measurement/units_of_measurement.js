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
  "moduleId": "sap_units_of_measurement"
};
const tableConfig = {
  "tableName": "units_of_measurement",
  "tags": [
    "sap",
    "cross_domain",
    "sap_mm",
    "sap_sd",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "units_of_measurement",
      "namespaced_module_type": "cortex_sap_products_units_of_measurement",
      "module_id": "sap_units_of_measurement",
      "line_of_business": "cross_domain",
      "sap_module": "sap_mm",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM), Sales and Distribution (SD) module in the Cross-Functional domain and provides a standardized, globally consistent view of SAP units of measurement (weights, volumes, dimensions, temperatures) from T006, T006A, and T006T, mapped to ISO codes. The data is captured at the granularity of Client (System), Unit Of Measurement, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "unit_of_measurement_msehi": "Internal Unit of Measurement, PK",
    "language_key_spras": "Language Key, PK",
    "three_char_indicator_for_external_unit_of_measurement_kzex3": "3-Character External Unit of Measurement Indicator",
    "six_char_id_for_external_unit_of_measurement_kzex6": "6-Character External Unit of Measurement Id",
    "iso_code_isocode": "Iso Code for Unit of Measurement",
    "primary_code_primary": "Selection Field for Conversion From Iso Code to Internal Code",
    "commercial_measurement_unit_kzkeh": "Commercial Measurement Unit Indicator",
    "decimal_rounding_andec": "Number of Decimal Places for Rounding",
    "decimal_places_decan": "Number of Decimal Places for Number Display",
    "exponent_exp10": "Base Ten Exponent for Conversion to Si Unit",
    "exponent_floating_point_expon": "Base Ten Exponent for Floating Point Display",
    "numerator_zaehl": "Numerator for Conversion to Si Unit",
    "denominator_nennr": "Denominator for Conversion Into Si Unit",
    "additive_constant_addko": "Additive Constant for Conversion to Si Unit",
    "dimension_dimid": "Dimension Key",
    "unit_of_measurement_family_famunit": "Unit of Measurement Family",
    "temperature_temp_value": "Temperature Value",
    "temperature_unit_temp_unit": "Unit of Temperature",
    "pressure_value_press_val": "Pressure Value",
    "unit_of_pressure_press_unit": "Unit of Pressure",
    "measuremt_unit_text_mseht": "Unit of Measurement Text (Maximum 10 Characters)",
    "unit_text_msehl": "Unit of Measurement Text (Maximum 30 Characters)",
    "three_char_commercial_text_mseh3": "Commercial Unit Text (Maximum 3 Characters)",
    "six_char_technical_text_mseh6": "Technical Unit Text (Maximum 6 Characters)",
    "dimension_text_txdim": "Dimension Text",
    "one_unit_kz1eh": "Indicator: 1 Unit (Indicator Not Yet Defined)",
    "two_unit_kz2eh": "Indicator: 2 Unit (Indicator Not Yet Defined)",
    "value_based_commitment_indicator_kzwob": "Value-Based Commitment Indicator",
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
    "unit_of_measurement_msehi",
    "language_key_spras",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t006.mandt AS client_mandt,
  t006.msehi AS unit_of_measurement_msehi,
  t006a.spras AS language_key_spras,
  t006.kzex3 AS three_char_indicator_for_external_unit_of_measurement_kzex3,
  t006.kzex6 AS six_char_id_for_external_unit_of_measurement_kzex6,
  t006.isocode AS iso_code_isocode,
  t006.primary AS primary_code_primary,
  t006.kzkeh AS commercial_measurement_unit_kzkeh,
  t006.andec AS decimal_rounding_andec,
  t006.decan AS decimal_places_decan,
  t006.exp10 AS exponent_exp10,
  t006.expon AS exponent_floating_point_expon,
  t006.zaehl AS numerator_zaehl,
  t006.nennr AS denominator_nennr,
  t006.addko AS additive_constant_addko,
  t006.dimid AS dimension_dimid,
  t006.famunit AS unit_of_measurement_family_famunit,
  t006.temp_value AS temperature_temp_value,
  t006.temp_unit AS temperature_unit_temp_unit,
  t006.press_val AS pressure_value_press_val,
  t006.press_unit AS unit_of_pressure_press_unit,
  t006a.mseht AS measuremt_unit_text_mseht,
  t006a.msehl AS unit_text_msehl,
  t006a.mseh3 AS three_char_commercial_text_mseh3,
  t006a.mseh6 AS six_char_technical_text_mseh6,
  t006t.txdim AS dimension_text_txdim,
  t006.kz1eh AS one_unit_kz1eh,
  t006.kz2eh AS two_unit_kz2eh,
  t006.kzwob AS value_based_commitment_indicator_kzwob,
  GREATEST(
    IFNULL(t006.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t006a.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t006t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t006")} AS t006
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t006t")} AS t006t
  ON
    t006.mandt = t006t.mandt
    AND t006.dimid = t006t.dimid
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t006a")} AS t006a
  ON
    t006.mandt = t006a.mandt
    AND t006.msehi = t006a.msehi
    AND t006a.spras = t006t.spras
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t006", "t006a", "t006t"])
])}
`
);
