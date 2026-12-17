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
  "moduleId": "sap_condition_contracts"
};
const tableConfig = {
  "tableName": "rebates_settlement_calendar",
  "tags": [
    "sap",
    "sales",
    "sap_sd",
    "sap_mm",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "condition_contracts",
      "namespaced_module_type": "cortex_sap_products_condition_contracts",
      "module_id": "sap_condition_contracts",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD), Materials Management (MM) module in the Sales, Supply Chain domain and provides scheduled settlement calendar dates and settlement document references from WB2_D_SETTL_CAL to monitor payout status and evaluation frequencies. The data is captured at the granularity of Client (System), Condition Contract, Settlement Date Settl, and Settlement Date Sequential Id Settl Date Seq, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "condition_contract_num": "Condition Contract, PK",
    "settlement_date_settl_date": "Settlement Date, PK",
    "settlement_date_sequential_id_settl_date_seq_id": "Settlement Date - Sequential Id, PK",
    "settlement_date_type_settl_date_type": "Settlement Date Type",
    "settlement_calendar_guid": "Settlement Calendar Guid",
    "reference_settlement_date_ref_settl_date": "Reference Settlement Date",
    "ref_settlement_date_sequential_id_ref_settl_date_seq_id": "Reference Settlement Date - Sequential Id",
    "settlement_execution_date_settl_exec_date": "Settlement Execution Date",
    "business_volume_date_from_busvol_date_from": "Business Volume Date From",
    "business_volume_date_to_busvol_date_to": "Business Volume Date to",
    "settlement_date_usage_settl_date_usage": "Settlement Date Usage",
    "fixed_value_date_valdt": "Fixed Value Date",
    "external_calendar_guid_ext_guid": "External Calendar Guid",
    "year_of_settlement_date_settl_date": "Year of Settlement Date",
    "quarter_of_settlement_date_settl_date": "Quarter of Settlement Date",
    "month_of_settlement_date_settl_date": "Month of Settlement Date",
    "week_of_settlement_date_settl_date": "Week of Settlement Date",
    "year_of_reference_settlement_date_ref_settl_date": "Year of Reference Settlement Date",
    "quarter_of_reference_settlement_date_ref_settl_date": "Quarter of Reference Settlement Date",
    "month_of_reference_settlement_date_ref_settl_date": "Month of Reference Settlement Date",
    "week_of_reference_settlement_date_ref_settl_date": "Week of Reference Settlement Date",
    "year_of_settlement_execution_date_settl_exec_date": "Year of Settlement Execution Date",
    "quarter_of_settlement_execution_date_settl_exec_date": "Quarter of Settlement Execution Date",
    "month_of_settlement_execution_date_settl_exec_date": "Month of Settlement Execution Date",
    "week_of_settlement_execution_date_settl_exec_date": "Week of Settlement Execution Date",
    "year_of_business_volume_date_from_busvol_date_from": "Year of Business Volume Date From",
    "quarter_of_business_volume_date_from_busvol_date_from": "Quarter of Business Volume Date From",
    "month_of_business_volume_date_from_busvol_date_from": "Month of Business Volume Date From",
    "week_of_business_volume_date_from_busvol_date_from": "Week of Business Volume Date From",
    "year_of_business_volume_date_to_busvol_date_to": "Year of Business Volume Date to",
    "quarter_of_business_volume_date_to_busvol_date_to": "Quarter of Business Volume Date to",
    "month_of_business_volume_date_to_busvol_date_to": "Month of Business Volume Date to",
    "week_of_business_volume_date_to_busvol_date_to": "Week of Business Volume Date to",
    "year_of_fixed_value_date_valdt": "Year of Fixed Value Date",
    "quarter_of_fixed_value_date_valdt": "Quarter of Fixed Value Date",
    "month_of_fixed_value_date_valdt": "Month of Fixed Value Date",
    "week_of_fixed_value_date_valdt": "Week of Fixed Value Date",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "incremental";
const currency = require("includes/currency.js");
const date = require("includes/date.js");
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
   
    "client_mandt",
    "condition_contract_num",
    "settlement_date_settl_date",
    "settlement_date_sequential_id_settl_date_seq_id"

  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH
  date_dimension AS (
    ${date.getDateDimension()}
  )
SELECT
  wb2_d_settl_cal.mandt AS client_mandt,
  wb2_d_settl_cal.num AS condition_contract_num,
  wb2_d_settl_cal.settl_date AS settlement_date_settl_date,
  wb2_d_settl_cal.settl_date_seq_id AS settlement_date_sequential_id_settl_date_seq_id,
  wb2_d_settl_cal.settl_date_type AS settlement_date_type_settl_date_type,
  wb2_d_settl_cal.guid AS settlement_calendar_guid,
  wb2_d_settl_cal.ref_settl_date AS reference_settlement_date_ref_settl_date,
  wb2_d_settl_cal.ref_settl_date_seq_id AS ref_settlement_date_sequential_id_ref_settl_date_seq_id,
  wb2_d_settl_cal.settl_exec_date AS settlement_execution_date_settl_exec_date,
  wb2_d_settl_cal.busvol_date_from AS business_volume_date_from_busvol_date_from,
  wb2_d_settl_cal.busvol_date_to AS business_volume_date_to_busvol_date_to,
  wb2_d_settl_cal.settl_date_usage AS settlement_date_usage_settl_date_usage,
  wb2_d_settl_cal.valdt AS fixed_value_date_valdt,
  wb2_d_settl_cal.ext_guid AS external_calendar_guid_ext_guid,
  dimensional_date_settl_date.cal_year AS year_of_settlement_date_settl_date,
  dimensional_date_settl_date.cal_quarter AS quarter_of_settlement_date_settl_date,
  dimensional_date_settl_date.cal_month AS month_of_settlement_date_settl_date,
  dimensional_date_settl_date.cal_week AS week_of_settlement_date_settl_date,
  dimensional_date_ref_settl_date.cal_year AS year_of_reference_settlement_date_ref_settl_date,
  dimensional_date_ref_settl_date.cal_quarter AS quarter_of_reference_settlement_date_ref_settl_date,
  dimensional_date_ref_settl_date.cal_month AS month_of_reference_settlement_date_ref_settl_date,
  dimensional_date_ref_settl_date.cal_week AS week_of_reference_settlement_date_ref_settl_date,
  dimensional_date_settl_exec_date.cal_year AS year_of_settlement_execution_date_settl_exec_date,
  dimensional_date_settl_exec_date.cal_quarter AS quarter_of_settlement_execution_date_settl_exec_date,
  dimensional_date_settl_exec_date.cal_month AS month_of_settlement_execution_date_settl_exec_date,
  dimensional_date_settl_exec_date.cal_week AS week_of_settlement_execution_date_settl_exec_date,
  dimensional_date_busvol_date_from.cal_year AS year_of_business_volume_date_from_busvol_date_from,
  dimensional_date_busvol_date_from.cal_quarter AS quarter_of_business_volume_date_from_busvol_date_from,
  dimensional_date_busvol_date_from.cal_month AS month_of_business_volume_date_from_busvol_date_from,
  dimensional_date_busvol_date_from.cal_week AS week_of_business_volume_date_from_busvol_date_from,
  dimensional_date_busvol_date_to.cal_year AS year_of_business_volume_date_to_busvol_date_to,
  dimensional_date_busvol_date_to.cal_quarter AS quarter_of_business_volume_date_to_busvol_date_to,
  dimensional_date_busvol_date_to.cal_month AS month_of_business_volume_date_to_busvol_date_to,
  dimensional_date_busvol_date_to.cal_week AS week_of_business_volume_date_to_busvol_date_to,
  dimensional_date_valdt.cal_year AS year_of_fixed_value_date_valdt,
  dimensional_date_valdt.cal_quarter AS quarter_of_fixed_value_date_valdt,
  dimensional_date_valdt.cal_month AS month_of_fixed_value_date_valdt,
  dimensional_date_valdt.cal_week AS week_of_fixed_value_date_valdt,
  IFNULL(
    wb2_d_settl_cal.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "wb2_d_settl_cal")} AS wb2_d_settl_cal
LEFT JOIN date_dimension AS dimensional_date_settl_date
  ON wb2_d_settl_cal.settl_date = dimensional_date_settl_date.date
LEFT JOIN date_dimension AS dimensional_date_ref_settl_date
  ON wb2_d_settl_cal.ref_settl_date = dimensional_date_ref_settl_date.date
LEFT JOIN date_dimension AS dimensional_date_settl_exec_date
  ON wb2_d_settl_cal.settl_exec_date = dimensional_date_settl_exec_date.date
LEFT JOIN date_dimension AS dimensional_date_busvol_date_from
  ON wb2_d_settl_cal.busvol_date_from = dimensional_date_busvol_date_from.date
LEFT JOIN date_dimension AS dimensional_date_busvol_date_to
  ON wb2_d_settl_cal.busvol_date_to = dimensional_date_busvol_date_to.date
LEFT JOIN date_dimension AS dimensional_date_valdt
  ON wb2_d_settl_cal.valdt = dimensional_date_valdt.date
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["wb2_d_settl_cal"])
])}
`
);
