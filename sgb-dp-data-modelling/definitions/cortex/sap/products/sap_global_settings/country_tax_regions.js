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
  "tableName": "country_tax_regions",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM), Controlling (CO), Production Planning (PP), Project System (PS) module in the Cross-Functional domain and provides Stores state, provincial, and regional master details from SAP T005S and T005U alongside language-specific descriptions to enable regional tax key lookups. The data is captured at the granularity of Client (System), Country Key, Region, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "country_key_land1": "Country Key, PK",
    "region_bland": "Region Key (State / Province / County), PK",
    "language_key_spras": "Language Key, PK",
    "region_name_bezei": "Region / State / Province Description",
    "provincial_tax_code_fprcd": "Provincial Tax Code",
    "state_of_manufacture_herbl": "State of Manufacture",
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
    "country_key_land1",
    "region_bland",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t005s.mandt AS client_mandt,
  t005s.land1 AS country_key_land1,
  t005s.bland AS region_bland,
  t005u.spras AS language_key_spras,
  t005u.bezei AS region_name_bezei,
  t005s.fprcd AS provincial_tax_code_fprcd,
  t005s.herbl AS state_of_manufacture_herbl,
  GREATEST(
    IFNULL(t005s.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t005u.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t005s")} AS t005s
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t005u")} AS t005u
  ON t005s.mandt = t005u.mandt
  AND t005s.land1 = t005u.land1
  AND t005s.bland = t005u.bland
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t005s", "t005u"])
])}
`
);
