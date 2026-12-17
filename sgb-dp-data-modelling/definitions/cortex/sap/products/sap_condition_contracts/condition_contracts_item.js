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
  "tableName": "condition_contracts_item",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD), Materials Management (MM) module in the Sales, Supply Chain domain and provides line-item SAP Condition Contract Settlement rules from WCOCOI (e.g., eligibility criteria, materials, and settlement parameters) to define contract settlement conditions. The data is captured at the granularity of Condition Contract Number and Item Number Item, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "condition_contract_num": "Condition Contract, PK",
    "item_guid": "Item Guid, PK",
    "condition_contract_guid": "Condition Contract Guid",
    "eligible_customer_eligible_cust": "Eligible Customer",
    "eligible_supplier_eligible_vendor": "Eligible Supplier",
    "list_number_list_num": "List Number",
    "exclude_partner_exclusion": "Exclude Partner",
    "reference_f_partner_reference": "Reference F Partner",
    "inactive_cc_partner_deact": "Inactive Cc/Partner",
    "valid_from_date_from": "Valid From",
    "valid_to_date_to": "Valid to",
    "plant_eligible_plant": "Plant",
    "quantity": "Quantity",
    "unit_of_measure": "Unit of Measure",
    "amount": "Amount",
    "currency": "Currency",
    "material": "Material",
    "external_eligible_guid_ext_guid": "External Eligible Guid",
    "year_of_valid_from_date_from": "Year of Valid From",
    "quarter_of_valid_from_date_from": "Quarter of Valid From",
    "month_of_valid_from_date_from": "Month of Valid From",
    "week_of_valid_from_date_from": "Week of Valid From",
    "year_of_valid_to_date_to": "Year of Valid to",
    "quarter_of_valid_to_date_to": "Quarter of Valid to",
    "month_of_valid_to_date_to": "Month of Valid to",
    "week_of_valid_to_date_to": "Week of Valid to",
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
    "item_guid"

  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH
  date_dimension AS (
    ${date.getDateDimension()}
  ),
  currency_decimal AS (
    ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
  )
SELECT
  wcocoi.client AS client_mandt,
  wcocoi.num AS condition_contract_num,
  wcocoi.item_guid AS item_guid,
  wcocoi.guid AS condition_contract_guid,
  wcocoi.eligible_cust AS eligible_customer_eligible_cust,
  wcocoi.eligible_vendor AS eligible_supplier_eligible_vendor,
  wcocoi.list_num AS list_number_list_num,
  wcocoi.exclusion AS exclude_partner_exclusion,
  wcocoi.reference AS reference_f_partner_reference,
  wcocoi.deact AS inactive_cc_partner_deact,
  wcocoi.date_from AS valid_from_date_from,
  wcocoi.date_to AS valid_to_date_to,
  wcocoi.eligible_plant AS plant_eligible_plant,
  wcocoi.quantity AS quantity,
  wcocoi.unit_of_measure AS unit_of_measure,
  ${currency.amountWithDecimalShift("wcocoi.amount", "currency_decimal")} AS amount,
  wcocoi.currency AS currency,
  wcocoi.material AS material,
  wcocoi.ext_guid AS external_eligible_guid_ext_guid,
  dimensional_date_date_from.cal_year AS year_of_valid_from_date_from,
  dimensional_date_date_from.cal_quarter AS quarter_of_valid_from_date_from,
  dimensional_date_date_from.cal_month AS month_of_valid_from_date_from,
  dimensional_date_date_from.cal_week AS week_of_valid_from_date_from,
  dimensional_date_date_to.cal_year AS year_of_valid_to_date_to,
  dimensional_date_date_to.cal_quarter AS quarter_of_valid_to_date_to,
  dimensional_date_date_to.cal_month AS month_of_valid_to_date_to,
  dimensional_date_date_to.cal_week AS week_of_valid_to_date_to,
  IFNULL(
    wcocoi.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "wcocoi")} AS wcocoi
LEFT JOIN currency_decimal
  ON wcocoi.currency = currency_decimal.currkey
LEFT JOIN date_dimension AS dimensional_date_date_from
  ON wcocoi.date_from = dimensional_date_date_from.date
LEFT JOIN date_dimension AS dimensional_date_date_to
  ON wcocoi.date_to = dimensional_date_date_to.date
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["wcocoi"])
])}
`
);
