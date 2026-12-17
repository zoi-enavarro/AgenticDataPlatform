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
  "tableName": "fiscal_year_variant_periods",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides period definitions from SAP T009B, mapping calendar months and days to corporate fiscal posting periods and periods shifts. The data is captured at the granularity of Client (System), Fiscal Year Variant, Calendar Month Vmonat, and Calendar Day, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "fiscal_year_variant_periv": "Fiscal Year Variant, PK",
    "year_bdatj": "Year, PK",
    "calendar_month_bumon": "Calendar Month, PK",
    "calendar_day_butag": "Calendar Day, PK",
    "posting_period_poper": "Posting Period",
    "year_shift_reljr": "Year Shift",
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
    "year_bdatj",
    "calendar_month_bumon",
    "calendar_day_butag",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t009b.mandt AS client_mandt,
  t009b.periv AS fiscal_year_variant_periv,
  t009b.bdatj AS year_bdatj,
  t009b.bumon AS calendar_month_bumon,
  t009b.butag AS calendar_day_butag,
  t009b.poper AS posting_period_poper,
  t009b.reljr AS year_shift_reljr,
  IFNULL(t009b.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t009b")} AS t009b
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t009b"])
])}
`
);
