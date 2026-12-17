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
  "moduleId": "sap_global_settings"
};
const tableConfig = {
  "tableName": "company_codes",
  "tags": [
    "sap",
    "cross_domain",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "consumption_product",
      "module_type": "global_settings",
      "namespaced_module_type": "cortex_sap_products_global_settings",
      "module_id": "sap_global_settings",
      "line_of_business": "cross_domain",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM), Controlling (CO), Production Planning (PP), Project System (PS) module in the Cross-Functional domain and provides the core enterprise structures by providing company definitions from SAP T001, detailing organizational locations, base currency identifiers, charts of accounts, and active fiscal year variants. The data is captured at the granularity of Client (System) and Company Code, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "company_code_bukrs": "Company Code, PK",
    "currency_code_waers": "Currency Key",
    "company_text_butxt": "Name of the Company Code",
    "city_name_ort01": "City",
    "country_land1": "Country Key",
    "language_spras": "Language Key",
    "chart_of_accounts_ktopl": "Chart of Accounts",
    "fiscal_year_variant_periv": "Fiscal Year Variant",
    "company_rcomp": "Company",
    "credit_control_area_kkber": "Credit Control Area",
    "country_chart_of_accounts_ktop2": "Country Chart of Accounts",
    "funds_management_fikrs": "Financial Management Area",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "view";
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "company_code_bukrs"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t001.mandt AS client_mandt,
  t001.bukrs AS company_code_bukrs,
  t001.waers AS currency_code_waers,
  t001.butxt AS company_text_butxt,
  t001.ort01 AS city_name_ort01,
  t001.land1 AS country_land1,
  t001.spras AS language_spras,
  t001.ktopl AS chart_of_accounts_ktopl,
  t001.periv AS fiscal_year_variant_periv,
  t001.rcomp AS company_rcomp,
  t001.kkber AS credit_control_area_kkber,
  t001.ktop2 AS country_chart_of_accounts_ktop2,
  t001.fikrs AS funds_management_fikrs,
  IFNULL(t001.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM 
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t001")} AS t001
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t001"])
])}
`
);
