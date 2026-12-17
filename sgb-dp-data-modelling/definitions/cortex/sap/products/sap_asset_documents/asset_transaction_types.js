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
  "moduleId": "sap_asset_documents"
};
const tableConfig = {
  "tableName": "asset_transaction_types",
  "tags": [
    "sap",
    "finance",
    "sap_fi",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "asset_documents",
      "namespaced_module_type": "cortex_sap_products_asset_documents",
      "module_id": "sap_asset_documents",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI) module in the Finance domain and provides Asset Transaction Types details the business transaction types used in asset accounting, including capitalization flags, retirement rules, and group mappings. The data is captured at the granularity of system default keys, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "language_key_spras": "Language Key, PK",
    "transaction_type_bwasl": "Asset Transaction Type, PK",
    "transaction_type_name_bwatxt": "Transaction Type Name",
    "transaction_type_group_bwagrp": "Transaction Type Group",
    "transaction_type_group_name_bwgtxt": "Transaction Type Group Name",
    "transaction_in_past_xverga": "Transaction in Past Allowed",
    "capitalize_fixed_asset_xaktiv": "Capitalize Fixed Asset",
    "deactivate_fixed_asset_xdeakt": "Deactivate Fixed Asset",
    "gain_loss_from_asset_retirement_xabgmm": "Gain/Loss From Asset Retirement",
    "retirement_with_revenue_xerlos": "Retirement with Revenue",
    "transfer_between_affiliates_gross_xaverb": "Transfer Between Affiliated Companies (Gross)",
    "cannot_be_used_manually_xabuch": "Cannot Be Used Manually",
    "consolidation_transaction_type_bwakon": "Consolidation Transaction Type",
    "account_assignment_to_project_xprjkt": "Account Assignment to Project",
    "debit_credit_indicator_anshkz": "Debit/Credit Indicator",
    "offsetting_transaction_type_bwaslg": "Offsetting Transaction Type",
    "document_type_blart": "Document Type",
    "repay_investment_support_xabinv": "Repay Investment Support",
    "acquisition_in_same_year_bwasln": "Acquisition in Same Year",
    "asset_history_sheet_group_gittgr": "Asset History Sheet Group",
    "lva_retirement_simulation_xabgwg": "Lva Retirement Simulation",
    "retirement_intangibles_simulation_xabimm": "Retirement Intangibles Simulation",
    "individual_check_required_xusbwa": "Individual Check Required",
    "adopt_depreciation_start_date_xumbhi": "Adopt Depreciation Start Date for Transfer",
    "post_gain_loss_to_asset_xifrel": "Post Gain/Loss to Asset",
    "budget_relevant_xcoobj": "Budget-Relevant",
    "post_to_affiliate_net_xaverbn": "Post to Affiliated Company (Net)",
    "enter_gross_acquisition_xzugbr": "Enter Gross Acquisition (Including Depreciation)",
    "changeover_year_set_xumja": "Set Changeover Year",
    "asset_transaction_category_rsn_code": "Asset Transaction Category",
    "transaction_type_obsolete_xobs": "Transaction Type Obsolete",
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
    "language_key_spras",
    "transaction_type_bwasl"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tabw.mandt AS client_mandt,
  tabwt.spras AS language_key_spras,
  tabw.bwasl AS transaction_type_bwasl,
  tabwt.bwatxt AS transaction_type_name_bwatxt,
  tabw.bwagrp AS transaction_type_group_bwagrp,
  tabwh.bwgtxt AS transaction_type_group_name_bwgtxt,
  tabw.xverga AS transaction_in_past_xverga,
  tabw.xaktiv AS capitalize_fixed_asset_xaktiv,
  tabw.xdeakt AS deactivate_fixed_asset_xdeakt,
  tabw.xabgmm AS gain_loss_from_asset_retirement_xabgmm,
  tabw.xerlos AS retirement_with_revenue_xerlos,
  tabw.xaverb AS transfer_between_affiliates_gross_xaverb,
  tabw.xabuch AS cannot_be_used_manually_xabuch,
  tabw.bwakon AS consolidation_transaction_type_bwakon,
  tabw.xprjkt AS account_assignment_to_project_xprjkt,
  tabw.anshkz AS debit_credit_indicator_anshkz,
  tabw.bwaslg AS offsetting_transaction_type_bwaslg,
  tabw.blart AS document_type_blart,
  tabw.xabinv AS repay_investment_support_xabinv,
  tabw.bwasln AS acquisition_in_same_year_bwasln,
  tabw.gittgr AS asset_history_sheet_group_gittgr,
  tabw.xabgwg AS lva_retirement_simulation_xabgwg,
  tabw.xabimm AS retirement_intangibles_simulation_xabimm,
  tabw.xusbwa AS individual_check_required_xusbwa,
  tabw.xumbhi AS adopt_depreciation_start_date_xumbhi,
  tabw.xifrel AS post_gain_loss_to_asset_xifrel,
  tabw.xcoobj AS budget_relevant_xcoobj,
  tabw.xaverbn AS post_to_affiliate_net_xaverbn,
  tabw.xzugbr AS enter_gross_acquisition_xzugbr,
  tabw.xumja AS changeover_year_set_xumja,
  tabw.rsn_code AS asset_transaction_category_rsn_code,
  tabw.xobs AS transaction_type_obsolete_xobs,
  GREATEST(
    IFNULL(tabw.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(tabwt.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(tabwh.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "tabw")} AS tabw
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "tabwt")} AS tabwt
  ON tabw.mandt = tabwt.mandt
  AND tabw.bwasl = tabwt.bwasl
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "tabwh")} AS tabwh
  ON tabw.mandt = tabwh.mandt
  AND tabw.bwagrp = tabwh.bwagrp
  AND tabwt.spras = tabwh.spras
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tabw", "tabwt", "tabwh"])
])}
`
);
