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
  "moduleId": "sap_treasury_positions"
};
const tableConfig = {
  "tableName": "financial_transaction_activities",
  "tags": [
    "sap",
    "finance",
    "sap_trm",
    "source_aligned_product",
    "transactional",
    "hourly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "treasury_positions",
      "namespaced_module_type": "cortex_sap_products_treasury_positions",
      "module_id": "sap_treasury_positions",
      "line_of_business": "finance",
      "sap_module": "sap_trm",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Treasury and Risk Management (TRM) module in the Treasury domain and provides Treasury Financial Transaction Activities The data is captured at the granularity of Client (System), Company Code, Financial Transaction, Activity Rfhazu, Entered On Dcrdat, and Entry Time Tcrtim, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "company_code_bukrs": "Company Code, PK",
    "transaction_rfha": "Transaction, PK",
    "activity_rfhazu": "Activity, PK",
    "entered_by_cruser": "Entered by",
    "entered_on_dcrdat": "Entered on, PK",
    "entry_time_tcrtim": "Entry Time, PK",
    "last_changed_by_upuser": "Last Changed by",
    "changed_on_dupdat": "Changed on",
    "time_changed_tuptim": "Time Changed",
    "product_type_sgsart": "Product Type",
    "transaction_type_sfhaart": "Transaction Type",
    "activity_category_sfgzustt": "Activity Category",
    "transition_function_sfunktv": "Transition Function",
    "last_function_sfunktl": "Last Function",
    "previous_activity_rofhazu": "Previous Activity",
    "supplemented_activ_rfhazux": "Supplemented Activ",
    "active_status_saktiv": "Active Status",
    "reason_for_reversal_sstogrd": "Reason for Reversal",
    "trader_rdealer": "Trader",
    "contract_date_dvtrab": "Contract Date",
    "contract_concl_time_tvtrab": "Contract.Concl.Time",
    "contact_person_gsppart": "Contact Person",
    "file_number_xakt": "File Number",
    "external_reference_nordext": "External Reference",
    "term_start_dblfz": "Term Start",
    "term_end_delfz": "Term End",
    "fixing_date_dfix": "Fixing Date",
    "fixing_reference_id_fixing_ref_id": "Fixing Reference Id",
    "term_end_inclusive_sincle": "Term End Inclusive",
    "activity_transition_dzstnd": "Activity Transition",
    "interest_rollover_sznspro": "Interest/Rollover",
    "defer_int_payment_date_dznsstd": "Defer.Internalpmnt Date",
    "transaction_rate_kkurs": "Transaction Rate",
    "spot_rate_kkassa": "Spot Rate",
    "swap_rate_kswap": "Swap Rate",
    "leading_currency_wlwaers": "Leading Currency",
    "following_currency_wfwaers": "Following Currency",
    "limit_type_limitart": "Limit Type",
    "limit_date_limitdat": "Limit Date",
    "direction_rkondgr": "Direction",
    "reference_currency_liwaers": "Reference Currency",
    "liquidity_effect_kwliqui": "Liquidity Effect",
    "confirmation_status_sconfirm": "Confirmation Status",
    "confirmation_date_dexdat": "Confirmation Date",
    "user_uexnam": "User",
    "counterconfirmation_sreconfirm": "Counterconfirmation",
    "counterconfirm_date_dredat": "Counterconfirm Date",
    "user_urenam": "User",
    "order_date_dorder": "Order Date",
    "reservation_date_danst": "Reservation Date",
    "order_time_tanst": "Order Time",
    "reservation_reason_sanst": "Reservation Reason",
    "expenses_key_sspesen": "Expenses Key",
    "limit_price_buprclim": "Limit Price",
    "currency_unit_srunitlim": "Currency Unit",
    "limit_price_bpprclim": "Limit Price",
    "sale_6b_jverk6b": "Sale \u00a76B",
    "effect_interest_rate_peffzins": "Effect.Interest Rate",
    "given_effective_ir_peffzins_given": "Given Effective Invoice Receipt",
    "eff_ir_termination_peffzcall": "Eff Invoice Receipt Termination",
    "effect_int_method_seffmeth": "Effect Internal Method",
    "notice_date": "Notice Date",
    "rounding_rule": "Rounding Rule",
    "spot_rate_maturity_bpprc_spot2": "Spot Rate Maturity",
    "spot_1_bpprc_spot1": "Spot 1",
    "margin_rate_bpprc_marg": "Margin Rate",
    "int_rate_cost_cryfwd_coc_rate": "Internalrate Cost Cryfwd",
    "forward_date": "Forward Date",
    "not_delivered_snotdelivered": "Not Delivered",
    "yield_to_worst_peffz_worst": "Yield to Worst",
    "yield_to_worst_end_date_peffz_worst_dt": "Yield to Worst End Date",
    "time_zone_of_contract_date_and_time_zvtrab": "Time Zone of Contract Date and Time",
    "upper_limit_amount_in_payment_currency_nom_up_limit": "Upper Limit Amount in Payment Currency",
    "lower_limit_amount_in_payment_currency_nom_low_limit": "Lower Limit Amount in Payment Currency",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "incremental";
const currency = require("includes/currency.js");
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "client_mandt",
    "company_code_bukrs",
    "transaction_rfha",
    "activity_rfhazu",
    "entered_on_dcrdat",
    "entry_time_tcrtim"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH currency_decimal AS (
  ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
)
SELECT
  vtbfhazu.mandt AS client_mandt,
  vtbfhazu.bukrs AS company_code_bukrs,
  vtbfhazu.rfha AS transaction_rfha,
  vtbfhazu.rfhazu AS activity_rfhazu,
  vtbfhazu.cruser AS entered_by_cruser,
  vtbfhazu.dcrdat AS entered_on_dcrdat,
  vtbfhazu.tcrtim AS entry_time_tcrtim,
  vtbfhazu.upuser AS last_changed_by_upuser,
  vtbfhazu.dupdat AS changed_on_dupdat,
  vtbfhazu.tuptim AS time_changed_tuptim,
  vtbfhazu.sgsart AS product_type_sgsart,
  vtbfhazu.sfhaart AS transaction_type_sfhaart,
  vtbfhazu.sfgzustt AS activity_category_sfgzustt,
  vtbfhazu.sfunktv AS transition_function_sfunktv,
  vtbfhazu.sfunktl AS last_function_sfunktl,
  vtbfhazu.rofhazu AS previous_activity_rofhazu,
  vtbfhazu.rfhazux AS supplemented_activ_rfhazux,
  vtbfhazu.saktiv AS active_status_saktiv,
  vtbfhazu.sstogrd AS reason_for_reversal_sstogrd,
  vtbfhazu.rdealer AS trader_rdealer,
  vtbfhazu.dvtrab AS contract_date_dvtrab,
  vtbfhazu.tvtrab AS contract_concl_time_tvtrab,
  vtbfhazu.gsppart AS contact_person_gsppart,
  vtbfhazu.xakt AS file_number_xakt,
  vtbfhazu.nordext AS external_reference_nordext,
  vtbfhazu.dblfz AS term_start_dblfz,
  vtbfhazu.delfz AS term_end_delfz,
  vtbfhazu.dfix AS fixing_date_dfix,
  vtbfhazu.fixing_ref_id AS fixing_reference_id_fixing_ref_id,
  vtbfhazu.sincle AS term_end_inclusive_sincle,
  vtbfhazu.dzstnd AS activity_transition_dzstnd,
  vtbfhazu.sznspro AS interest_rollover_sznspro,
  vtbfhazu.dznsstd AS defer_int_payment_date_dznsstd,
  vtbfhazu.kkurs AS transaction_rate_kkurs,
  vtbfhazu.kkassa AS spot_rate_kkassa,
  vtbfhazu.kswap AS swap_rate_kswap,
  vtbfhazu.wlwaers AS leading_currency_wlwaers,
  vtbfhazu.wfwaers AS following_currency_wfwaers,
  vtbfhazu.limitart AS limit_type_limitart,
  vtbfhazu.limitdat AS limit_date_limitdat,
  vtbfhazu.rkondgr AS direction_rkondgr,
  vtbfhazu.liwaers AS reference_currency_liwaers,
  vtbfhazu.kwliqui AS liquidity_effect_kwliqui,
  vtbfhazu.sconfirm AS confirmation_status_sconfirm,
  vtbfhazu.dexdat AS confirmation_date_dexdat,
  vtbfhazu.uexnam AS user_uexnam,
  vtbfhazu.sreconfirm AS counterconfirmation_sreconfirm,
  vtbfhazu.dredat AS counterconfirm_date_dredat,
  vtbfhazu.urenam AS user_urenam,
  vtbfhazu.dorder AS order_date_dorder,
  vtbfhazu.danst AS reservation_date_danst,
  vtbfhazu.tanst AS order_time_tanst,
  vtbfhazu.sanst AS reservation_reason_sanst,
  vtbfhazu.sspesen AS expenses_key_sspesen,
  vtbfhazu.buprclim AS limit_price_buprclim,
  vtbfhazu.srunitlim AS currency_unit_srunitlim,
  vtbfhazu.bpprclim AS limit_price_bpprclim,
  vtbfhazu.jverk6b AS sale_6b_jverk6b,
  vtbfhazu.peffzins AS effect_interest_rate_peffzins,
  vtbfhazu.peffzins_given AS given_effective_ir_peffzins_given,
  vtbfhazu.peffzcall AS eff_ir_termination_peffzcall,
  vtbfhazu.seffmeth AS effect_int_method_seffmeth,
  vtbfhazu.notice_date AS notice_date,
  vtbfhazu.rounding_rule AS rounding_rule,
  vtbfhazu.bpprc_spot2 AS spot_rate_maturity_bpprc_spot2,
  vtbfhazu.bpprc_spot1 AS spot_1_bpprc_spot1,
  vtbfhazu.bpprc_marg AS margin_rate_bpprc_marg,
  vtbfhazu.coc_rate AS int_rate_cost_cryfwd_coc_rate,
  vtbfhazu.forward_date AS forward_date,
  vtbfhazu.snotdelivered AS not_delivered_snotdelivered,
  vtbfhazu.peffz_worst AS yield_to_worst_peffz_worst,
  vtbfhazu.peffz_worst_dt AS yield_to_worst_end_date_peffz_worst_dt,
  vtbfhazu.zvtrab AS time_zone_of_contract_date_and_time_zvtrab,
  ${currency.amountWithDecimalShift("vtbfhazu.nom_up_limit", "currency_decimal_wgschft")} AS upper_limit_amount_in_payment_currency_nom_up_limit,
  ${currency.amountWithDecimalShift("vtbfhazu.nom_low_limit", "currency_decimal_wgschft")} AS lower_limit_amount_in_payment_currency_nom_low_limit,
  GREATEST(
    IFNULL(vtbfhazu.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(vtbfha.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "vtbfhazu")} AS vtbfhazu
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "vtbfha")} AS vtbfha
  ON vtbfhazu.mandt = vtbfha.mandt
  AND vtbfhazu.bukrs = vtbfha.bukrs
  AND vtbfhazu.rfha = vtbfha.rfha
LEFT JOIN currency_decimal AS currency_decimal_wgschft
  ON vtbfha.wgschft = currency_decimal_wgschft.currkey
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["vtbfhazu", "vtbfha"])
])}
`
);
