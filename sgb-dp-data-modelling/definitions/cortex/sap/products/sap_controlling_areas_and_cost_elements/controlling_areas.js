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
  "moduleId": "sap_controlling_areas_and_cost_elements"
};
const tableConfig = {
  "tableName": "controlling_areas",
  "tags": [
    "sap",
    "finance",
    "sap_co",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "controlling_areas_and_cost_elements",
      "namespaced_module_type": "cortex_sap_products_controlling_areas_and_cost_elements",
      "module_id": "sap_controlling_areas_and_cost_elements",
      "line_of_business": "finance",
      "sap_module": "sap_co",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Controlling (CO) module in the Finance domain and provides master data details about SAP configured controlling areas from TKA01, including standard hierarchies, currency settings, chart of accounts, and fiscal year variants, to enable corporate overhead allocation. The data is captured at the granularity of Client (System) and Controlling Area, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "controlling_area_kokrs": "Controlling Area, PK",
    "controlling_area_name_bezei": "Name of the Controlling Area",
    "currency_code_waers": "Currency Key",
    "chart_of_accounts_ktopl": "Chart of Accounts",
    "fiscal_year_variant_lmona": "Fiscal Year Variant",
    "cocd_to_co_area_kokfi": "Allocation Code (Controlling Area Same As Company Code Or Cross-Company Code Cost Accounting)",
    "logical_system_logsystem": "Logical System",
    "distribution_method_alemt": "Method for Distributing Profit Centers Using ALE",
    "logical_system_master_data_md_logsystem": "Logical System for Master Data Maintenance",
    "cost_center_std_hierarchy_khinr": "Standard Hierarchy for Cost Centers",
    "convert_revenue_komp1": "Indicator: Revenue Must Be Converted",
    "productive_indicator_komp0": "Productive Indicator",
    "reserve_komp2": "Indicator: Reserve (Not Used At Present)",
    "operating_concern_erkrs": "Operating Concern",
    "dummy_profit_center_dprct": "Dummy Profit Center",
    "hierarchy_area_phinr": "Profit Center Hierarchy Area",
    "profit_center_ledger_pcldg": "Profit Center Ledger",
    "elim_intern_bus_vol_pcbel": "Elimination of Internal Bus Volume for Profit Center Acctg",
    "diff_ccode_currency_xwbuk": "Indicator: Different Company Code Currency Is Allowed",
    "hierarchy_area_bphinr": "Standard Hierarchy Area",
    "bus_proc_ale_active_xbpale": "Indicator: ALE for Active Business Process (Process Costs)",
    "celem_vend_dwnpaymnt_kstar_fin": "Cost Element for Vendor Downpayments W/O Purchase Order Reference",
    "revtyp_cus_downpaymt_kstar_fid": "Revenue Type for Debitor Downpayments Without Sales Order Reference",
    "profit_center_local_currency_pcacur": "Local Currency for Profit Center Accounting",
    "currency_type_for_profit_ctr_acctg_pcacurtp": "Currency Type of the Profit Center Report Currency",
    "transaction_currency_pcatrcur": "Store Transaction Currency in Ec-Pca",
    "currency_type_ctyp": "Currency Type for Controlling Area",
    "recon_ledger_active_rclac": "Reconciliation Ledger Active",
    "document_type_blart": "Document Type for Reconciliation Postings From Reconciliation Ledger",
    "fm_area_fikrs": "Financial Management Area",
    "acct_determination_for_primary_celms_rcl_primac": "Reconciliation Ledger: Account Determination for Primary Cost Elements",
    "ale_distribution_method_pca_alemt": "Method for Distributing Profit Centers Using ALE",
    "valuation_view_pca_valu": "Valuation View",
    "currency_and_valuation_profile_cvprof": "Currency and Valuation Profile",
    "cv_profile_active_cvact": "Indicator: Currency and Valuation Profile Active",
    "person_responsible_vname": "Person Responsible",
    "account_control_transfer_valuation_diff_pca_acc_diff": "Account Control When Transferring Valuation Differences",
    "valview_for_calcbase_tp_valohb": "Valuation View for Calculation Base",
    "default_profit_ctr_defprctr": "Default Profit Center for Nonassigned Processes",
    "hide_entry_in_input_help_f_obsolete": "Hide Entry in Input Help",
    "leading_fin_stmnt_version_leading_fsv": "Leading Financial Statement Version",
    "do_not_use_std_hier_auth_use_no_std": "Do Not Use Standard Hierarchy for Authorizations",
    "hierarchy_1_auth_use_add1": "Use First Alternative Hierarchy for Authorizations",
    "hierarchy_2_auth_use_add2": "Use Second Alternative Hierarchy for Authorizations",
    "do_not_use_std_hier_auth_ke_no_std": "Do Not Use Standard Hierarchy for Authorizations",
    "hierarchy_1_auth_ke_use_add1": "Use First Alternative Hierarchy for Authorizations",
    "hierarchy_2_auth_ke_use_add2": "Use Second Alternative Hierarchy for Authorizations",
    "alternative_use_of_object_currency_objcur_use": "Alternative Use of Object Currency",
    "exchange_rate_type_objcur_kurst": "Exchange Rate Type",
    "transltn_date_type_objcur_curdt": "Translation Date Type",
    "source_currency_type_objcur_srcct": "Source Currency Type",
    "equal_currency_preferred_objcur_srcal": "Equal Currency Preferred",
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
    "controlling_area_kokrs"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tka01.mandt AS client_mandt,
  tka01.kokrs AS controlling_area_kokrs,
  tka01.bezei AS controlling_area_name_bezei,
  tka01.waers AS currency_code_waers,
  tka01.ktopl AS chart_of_accounts_ktopl,
  tka01.lmona AS fiscal_year_variant_lmona,
  tka01.kokfi AS cocd_to_co_area_kokfi,
  tka01.logsystem AS logical_system_logsystem,
  tka01.alemt AS distribution_method_alemt,
  tka01.md_logsystem AS logical_system_master_data_md_logsystem,
  tka01.khinr AS cost_center_std_hierarchy_khinr,
  tka01.komp1 AS convert_revenue_komp1,
  tka01.komp0 AS productive_indicator_komp0,
  tka01.komp2 AS reserve_komp2,
  tka01.erkrs AS operating_concern_erkrs,
  tka01.dprct AS dummy_profit_center_dprct,
  tka01.phinr AS hierarchy_area_phinr,
  tka01.pcldg AS profit_center_ledger_pcldg,
  tka01.pcbel AS elim_intern_bus_vol_pcbel,
  tka01.xwbuk AS diff_ccode_currency_xwbuk,
  tka01.bphinr AS hierarchy_area_bphinr,
  tka01.xbpale AS bus_proc_ale_active_xbpale,
  tka01.kstar_fin AS celem_vend_dwnpaymnt_kstar_fin,
  tka01.kstar_fid AS revtyp_cus_downpaymt_kstar_fid,
  tka01.pcacur AS profit_center_local_currency_pcacur,
  tka01.pcacurtp AS currency_type_for_profit_ctr_acctg_pcacurtp,
  tka01.pcatrcur AS transaction_currency_pcatrcur,
  tka01.ctyp AS currency_type_ctyp,
  tka01.rclac AS recon_ledger_active_rclac,
  tka01.blart AS document_type_blart,
  tka01.fikrs AS fm_area_fikrs,
  tka01.rcl_primac AS acct_determination_for_primary_celms_rcl_primac,
  tka01.pca_alemt AS ale_distribution_method_pca_alemt,
  tka01.pca_valu AS valuation_view_pca_valu,
  tka01.cvprof AS currency_and_valuation_profile_cvprof,
  tka01.cvact AS cv_profile_active_cvact,
  tka01.vname AS person_responsible_vname,
  tka01.pca_acc_diff AS account_control_transfer_valuation_diff_pca_acc_diff,
  tka01.tp_valohb AS valview_for_calcbase_tp_valohb,
  tka01.defprctr AS default_profit_ctr_defprctr,
  tka01.f_obsolete AS hide_entry_in_input_help_f_obsolete,
  tka01.leading_fsv AS leading_fin_stmnt_version_leading_fsv,
  tka01.auth_use_no_std AS do_not_use_std_hier_auth_use_no_std,
  tka01.auth_use_add1 AS hierarchy_1_auth_use_add1,
  tka01.auth_use_add2 AS hierarchy_2_auth_use_add2,
  tka01.auth_ke_no_std AS do_not_use_std_hier_auth_ke_no_std,
  tka01.auth_ke_use_add1 AS hierarchy_1_auth_ke_use_add1,
  tka01.auth_ke_use_add2 AS hierarchy_2_auth_ke_use_add2,
  tka01.objcur_use AS alternative_use_of_object_currency_objcur_use,
  tka01.objcur_kurst AS exchange_rate_type_objcur_kurst,
  tka01.objcur_curdt AS transltn_date_type_objcur_curdt,
  tka01.objcur_srcct AS source_currency_type_objcur_srcct,
  tka01.objcur_srcal AS equal_currency_preferred_objcur_srcal,
  IFNULL(tka01.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM 
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "tka01")} AS tka01
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tka01"])
])}
`
);
