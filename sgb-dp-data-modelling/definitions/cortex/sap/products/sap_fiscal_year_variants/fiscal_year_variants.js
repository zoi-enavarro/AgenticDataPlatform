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
  "moduleId": "sap_fiscal_year_variants"
};
const tableConfig = {
  "tableName": "fiscal_year_variants",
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
      "module_type": "fiscal_year_variants",
      "namespaced_module_type": "cortex_sap_products_fiscal_year_variants",
      "module_id": "sap_fiscal_year_variants",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides master definitions of SAP Fiscal Year Variants from T009, including calendar year markers, year-dependent indicators, and the number of posting and special periods. The data is captured at the granularity of Client (System) and Fiscal Year Variant, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "fiscal_year_variant_periv": "Fiscal Year Variant, PK",
    "calendar_year_xkale": "Calendar Year",
    "year_dependent_xjabh": "Year-Dependent",
    "number_of_posting_periods_anzbp": "Numberposting Periods",
    "number_of_special_periods_anzsp": "Numberspecial Periods",
    "fiscal_weeks_from_fy_start_xweek": "Fiscal Weeks From Fy Start",
    "offset_before_fiscal_year_fyofb": "Offset Before Fiscal Year",
    "offset_after_fiscal_year_fyofe": "Offset After Fiscal Year",
    "weekly_calendar_xweekquart": "Weekly Calendar",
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
    "fiscal_year_variant_periv",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t009.mandt AS client_mandt,
  t009.periv AS fiscal_year_variant_periv,
  t009.xkale AS calendar_year_xkale,
  t009.xjabh AS year_dependent_xjabh,
  t009.anzbp AS number_of_posting_periods_anzbp,
  t009.anzsp AS number_of_special_periods_anzsp,
  t009.xweek AS fiscal_weeks_from_fy_start_xweek,
  t009.fyofb AS offset_before_fiscal_year_fyofb,
  t009.fyofe AS offset_after_fiscal_year_fyofe,
  t009.xweekquart AS weekly_calendar_xweekquart,
  IFNULL(t009.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t009")} AS t009
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t009"])
])}
`
);
