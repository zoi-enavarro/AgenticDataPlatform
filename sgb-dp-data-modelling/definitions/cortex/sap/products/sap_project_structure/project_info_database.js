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
  "moduleId": "sap_project_structure"
};
const tableConfig = {
  "tableName": "project_info_database",
  "tags": [
    "sap",
    "finance",
    "sap_ps",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "project_structure",
      "namespaced_module_type": "cortex_sap_products_project_structure",
      "module_id": "sap_project_structure",
      "line_of_business": "finance",
      "sap_module": "sap_ps",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Project System (PS), Controlling (CO) module in the Finance, Supply Chain domain and provides actual, budget, commitment, and planning values by period and fiscal year for SAP projects and WBS elements from the Project Info Database (RPSCO). The data is captured at the granularity of Client (System), Object Number, Ledger, Value Type, Object Indicator, Fiscal Year, Value Category, Budget Type, Version, Category, Fund, Transaction Currency, and Period Block, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "object_number_objnr": "Object Number, PK",
    "ledger_lednr": "Ledger, PK",
    "value_type_wrttp": "Value Type, PK",
    "object_indicator_trgkz": "Object Indicator, PK",
    "fiscal_year_gjahr": "Fiscal Year, PK",
    "value_category_acpos": "Value Category, PK",
    "budget_type_vorga": "Budget Type, PK",
    "version_versn": "Version, PK",
    "category_abkat": "Category, PK",
    "fund_geber": "Fund, PK",
    "transaction_currency_twaer": "Transaction Currency, PK",
    "period_block_perbl": "Period Block, PK",
    "debit_type_beltp": "Debit Type",
    "period_value_wlp00": "Period Value 00",
    "period_value_wlp01": "Period Value 01",
    "period_value_wlp02": "Period Value 02",
    "period_value_wlp03": "Period Value 03",
    "period_value_wlp04": "Period Value 04",
    "period_value_wlp05": "Period Value 05",
    "period_value_wlp06": "Period Value 06",
    "period_value_wlp07": "Period Value 07",
    "period_value_wlp08": "Period Value 08",
    "period_value_wlp09": "Period Value 09",
    "period_value_wlp10": "Period Value 10",
    "period_value_wlp11": "Period Value 11",
    "period_value_wlp12": "Period Value 12",
    "period_value_wlp13": "Period Value 13",
    "period_value_wlp14": "Period Value 14",
    "period_value_wlp15": "Period Value 15",
    "period_value_wlp16": "Period Value 16",
    "annual_value_wtp00": "Annual Value 00",
    "annual_value_wtp01": "Annual Value 01",
    "annual_value_wtp02": "Annual Value 02",
    "annual_value_wtp03": "Annual Value 03",
    "annual_value_wtp04": "Annual Value 04",
    "annual_value_wtp05": "Annual Value 05",
    "annual_value_wtp06": "Annual Value 06",
    "annual_value_wtp07": "Annual Value 07",
    "annual_value_wtp08": "Annual Value 08",
    "annual_value_wtp09": "Annual Value 09",
    "annual_value_wtp10": "Annual Value 10",
    "annual_value_wtp11": "Annual Value 11",
    "annual_value_wtp12": "Annual Value 12",
    "annual_value_wtp13": "Annual Value 13",
    "annual_value_wtp14": "Annual Value 14",
    "annual_value_wtp15": "Annual Value 15",
    "annual_value_wtp16": "Annual Value 16",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];

const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const materializationType = tableConfig.materializationType || "incremental";

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "object_number_objnr",
    "ledger_lednr",
    "value_type_wrttp",
    "object_indicator_trgkz",
    "fiscal_year_gjahr",
    "value_category_acpos",
    "budget_type_vorga",
    "version_versn",
    "category_abkat",
    "fund_geber",
    "transaction_currency_twaer",
    "period_block_perbl"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
    SELECT
      rpsco.mandt AS client_mandt,
      rpsco.objnr AS object_number_objnr,
      rpsco.lednr AS ledger_lednr,
      rpsco.wrttp AS value_type_wrttp,
      rpsco.trgkz AS object_indicator_trgkz,
      rpsco.gjahr AS fiscal_year_gjahr,
      rpsco.acpos AS value_category_acpos,
      rpsco.vorga AS budget_type_vorga,
      rpsco.versn AS version_versn,
      rpsco.abkat AS category_abkat,
      rpsco.geber AS fund_geber,
      rpsco.twaer AS transaction_currency_twaer,
      rpsco.perbl AS period_block_perbl,
      rpsco.beltp AS debit_type_beltp,
      rpsco.wlp00 AS period_value_wlp00,
      rpsco.wlp01 AS period_value_wlp01,
      rpsco.wlp02 AS period_value_wlp02,
      rpsco.wlp03 AS period_value_wlp03,
      rpsco.wlp04 AS period_value_wlp04,
      rpsco.wlp05 AS period_value_wlp05,
      rpsco.wlp06 AS period_value_wlp06,
      rpsco.wlp07 AS period_value_wlp07,
      rpsco.wlp08 AS period_value_wlp08,
      rpsco.wlp09 AS period_value_wlp09,
      rpsco.wlp10 AS period_value_wlp10,
      rpsco.wlp11 AS period_value_wlp11,
      rpsco.wlp12 AS period_value_wlp12,
      rpsco.wlp13 AS period_value_wlp13,
      rpsco.wlp14 AS period_value_wlp14,
      rpsco.wlp15 AS period_value_wlp15,
      rpsco.wlp16 AS period_value_wlp16,
      rpsco.wtp00 AS annual_value_wtp00,
      rpsco.wtp01 AS annual_value_wtp01,
      rpsco.wtp02 AS annual_value_wtp02,
      rpsco.wtp03 AS annual_value_wtp03,
      rpsco.wtp04 AS annual_value_wtp04,
      rpsco.wtp05 AS annual_value_wtp05,
      rpsco.wtp06 AS annual_value_wtp06,
      rpsco.wtp07 AS annual_value_wtp07,
      rpsco.wtp08 AS annual_value_wtp08,
      rpsco.wtp09 AS annual_value_wtp09,
      rpsco.wtp10 AS annual_value_wtp10,
      rpsco.wtp11 AS annual_value_wtp11,
      rpsco.wtp12 AS annual_value_wtp12,
      rpsco.wtp13 AS annual_value_wtp13,
      rpsco.wtp14 AS annual_value_wtp14,
      rpsco.wtp15 AS annual_value_wtp15,
      rpsco.wtp16 AS annual_value_wtp16,
      GREATEST(
        IFNULL(rpsco.recordstamp, TIMESTAMP("1900-01-01 00:00:00+00"))
      ) AS source_last_updated_at,
      CURRENT_TIMESTAMP() AS bq_loaded_at
    FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "rpsco")} AS rpsco
    ${sql_helper.buildDynamicWhere([
    incremental.getFilter(ctx, ["rpsco"])
  ])}
  `
);
