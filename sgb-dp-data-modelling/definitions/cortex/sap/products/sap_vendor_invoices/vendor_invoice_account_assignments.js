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
  "moduleId": "sap_vendor_invoices"
};
const tableConfig = {
  "tableName": "vendor_invoice_account_assignments",
  "tags": [
    "sap",
    "finance",
    "sap_mm",
    "sap_fi",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "vendor_invoices",
      "namespaced_module_type": "cortex_sap_products_vendor_invoices",
      "module_id": "sap_vendor_invoices",
      "line_of_business": "finance",
      "sap_module": "sap_fi",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM), Financial Accounting (FI) module in the Finance, Supply Chain domain and provides financial account assignments for invoice line items from SAP RBCO, mapping transactions directly to cost centers, profit centers, G/L accounts, and WBS elements. The data is captured at the granularity of Client (System), Invoice Document Number, Fiscal Year, Invoice Item, Sequential Number Account Assignment, and Sequential Number Cobl, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "invoice_document_number_belnr": "Invoice Document Number, PK",
    "fiscal_year_gjahr": "Fiscal Year, PK",
    "invoice_item_buzei": "Invoice Item, PK",
    "sequential_number_account_assignment_zekkn": "Sequential Number of Account Assignment, PK",
    "sequential_number_cobl_nr": "Sequential Number in Account Assignment Document, PK",
    "main_asset_number_anln1": "Main Asset Number",
    "asset_subnumber_anln2": "Asset Subnumber",
    "routing_number_aplzl": "Routing Number for Operations",
    "order_number_aufnr": "Order Number",
    "settlement_reference_date_dabrz": "Settlement Reference Date",
    "commitment_item_fipos": "Commitment Item",
    "funds_center_fistl": "Funds Center",
    "functional_area_fkber": "Functional Area",
    "fund_geber": "Fund",
    "grant_number_grant_nbr": "Grant",
    "business_area_gsber": "Business Area",
    "real_estate_object_key_imkey": "Real Estate Object Key",
    "controlling_area_kokrs": "Controlling Area",
    "cost_center_kostl": "Cost Center",
    "cost_object_kstrg": "Cost Object",
    "profitability_segment_number_paobjnr": "Profitability Segment Number",
    "profit_center_prctr": "Profit Center",
    "wbs_element_ps_psp_pnr": "WBS Element",
    "rules_issuing_invoice_recid": "Rules for Issuing an Invoice",
    "general_ledger_account_saknr": "G/L Account Number",
    "sales_document_number_vbeln": "Sales Document Number",
    "sales_document_item_vbelp": "Sales Document Item",
    "partner_account_number_vptnr": "Partner Account Number",
    "unplanned_account_assignment_indicator_xunpl": "Indicator: Unplanned Account Assignment",
    "activity_type_lstar": "Activity Type",
    "business_process_prznr": "Business Process",
    "routing_number_operations_order_aufpl": "Routing Number of Operations in Order",
    "asset_value_date_bzdat": "Asset Value Date",
    "negative_posting_indicator_xnegp": "Indicator: Negative Posting",
    "used_earmarked_funds_indicator_erlkz": "Indicator: Used Earmarked Funds",
    "financial_management_area_fikrs": "Financial Management Area",
    "earmarked_funds_document_number_kblnr": "Earmarked Funds Document Number",
    "earmarked_funds_document_item_number_kblpos": "Earmarked Funds Document Item Number",
    "trading_partner_business_area_pargb": "Trading Partner Business Area",
    "personnel_number_pernr": "Personnel Number",
    "network_number_account_assignment_nplnr": "Network Number for Account Assignment",
    "operation_activity_number_vornr": "Operation/Activity Number",
    "assignment_number_zuonr": "Assignment Number",
    "tax_type_mwart": "Tax Type",
    "settlement_period_abper": "Settlement Period",
    "delivery_creation_date_ledat": "Delivery Creation Date",
    "quantity_menge_f": "Quantity (Floating Point)",
    "quantity_po_price_unit_bpmng_f": "Quantity PO Price Unit (Floating Point)",
    "budget_period_budget_pd": "Budget Period",
    "funded_program_measure": "Funded Program",
    "us_government_fields_fmfgus_key": "United States Federal Government Fields",
    "account_type_koart": "Account Type",
    "final_account_assignment_indicator_aa_final_ind": "Final Account Assignment Indicator",
    "final_account_assignment_quantity_aa_final_qty": "Final Account Assignment Quantity",
    "final_account_assignment_quantity_float_aa_final_qty_f": "Final Account Assignment Quantity (Float)",
    "parked_invoice_quantity_parked_qty": "Parked Invoice Quantity",
    "parked_invoice_quantity_float_parked_qty_f": "Parked Invoice Quantity (Float)",
    "plant_werks": "Plant",
    "debit_credit_indicator_shkzg": "Debit/Credit Indicator",
    "tax_code_mwskz": "Tax Code",
    "tax_jurisdiction_txjcd": "Tax Jurisdiction",
    "quantity_menge": "Quantity",
    "quantity_po_price_unit_bpmng": "Quantity in PO Price Units",
    "base_unit_measure_meins": "Base Unit of Measure",
    "blocking_reason_item_amount_spgrs": "Blocking Reason: Item Amount",
    "item_text_sgtxt": "Item Text",
    "line_item_cash_discount_not_liable_indicator_xskrl": "Indicator: Line Item Cash Discount Not Liable",
    "amount_wrbtr": "Amount in Document Currency (Sign-Flipped for Credit Memos)",
    "delivery_costs_distribution_amount_bnkan_fw": "Delivery Costs Distribution Amount (Sign-Flipped for Credit Memos)",
    "tax_base_amount_fwbas": "Tax Base Amount in Document Currency",
    "tax_base_amount_local_currency_hwbas": "Tax Base Amount in Local Currency",
    "year_of_asset_value_date_bzdat": "Year of Asset Value Date",
    "month_of_asset_value_date_bzdat": "Month of Asset Value Date",
    "quarter_of_asset_value_date_bzdat": "Quarter of Asset Value Date",
    "week_of_asset_value_date_bzdat": "Week of Asset Value Date",
    "year_of_delivery_creation_date_ledat": "Year of Delivery Creation Date",
    "month_of_delivery_creation_date_ledat": "Month of Delivery Creation Date",
    "quarter_of_delivery_creation_date_ledat": "Quarter of Delivery Creation Date",
    "week_of_delivery_creation_date_ledat": "Week of Delivery Creation Date",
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
    "invoice_document_number_belnr",
    "fiscal_year_gjahr",
    "invoice_item_buzei",
    "sequential_number_account_assignment_zekkn",
    "sequential_number_cobl_nr"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
  WITH date_dimension AS (
    ${date.getDateDimension()}
  ),
  currency_decimal AS (
    ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
  )
  SELECT
    rbco.mandt AS client_mandt,
    rbco.belnr AS invoice_document_number_belnr,
    rbco.gjahr AS fiscal_year_gjahr,
    rbco.buzei AS invoice_item_buzei,
    rbco.zekkn AS sequential_number_account_assignment_zekkn,
    rbco.cobl_nr AS sequential_number_cobl_nr,
    rbco.anln1 AS main_asset_number_anln1,
    rbco.anln2 AS asset_subnumber_anln2,
    rbco.aplzl AS routing_number_aplzl,
    rbco.aufnr AS order_number_aufnr,
    rbco.dabrz AS settlement_reference_date_dabrz,
    rbco.fipos AS commitment_item_fipos,
    rbco.fistl AS funds_center_fistl,
    rbco.fkber AS functional_area_fkber,
    rbco.geber AS fund_geber,
    rbco.grant_nbr AS grant_number_grant_nbr,
    rbco.gsber AS business_area_gsber,
    rbco.imkey AS real_estate_object_key_imkey,
    rbco.kokrs AS controlling_area_kokrs,
    rbco.kostl AS cost_center_kostl,
    rbco.kstrg AS cost_object_kstrg,
    rbco.paobjnr AS profitability_segment_number_paobjnr,
    rbco.prctr AS profit_center_prctr,
    rbco.ps_psp_pnr AS wbs_element_ps_psp_pnr,
    rbco.recid AS rules_issuing_invoice_recid,
    rbco.saknr AS general_ledger_account_saknr,
    rbco.vbeln AS sales_document_number_vbeln,
    rbco.vbelp AS sales_document_item_vbelp,
    rbco.vptnr AS partner_account_number_vptnr,
    rbco.xunpl AS unplanned_account_assignment_indicator_xunpl,
    rbco.lstar AS activity_type_lstar,
    rbco.prznr AS business_process_prznr,
    rbco.aufpl AS routing_number_operations_order_aufpl,
    rbco.bzdat AS asset_value_date_bzdat,
    rbco.xnegp AS negative_posting_indicator_xnegp,
    rbco.erlkz AS used_earmarked_funds_indicator_erlkz,
    rbco.fikrs AS financial_management_area_fikrs,
    rbco.kblnr AS earmarked_funds_document_number_kblnr,
    rbco.kblpos AS earmarked_funds_document_item_number_kblpos,
    rbco.pargb AS trading_partner_business_area_pargb,
    rbco.pernr AS personnel_number_pernr,
    rbco.nplnr AS network_number_account_assignment_nplnr,
    rbco.vornr AS operation_activity_number_vornr,
    rbco.zuonr AS assignment_number_zuonr,
    rbco.mwart AS tax_type_mwart,
    rbco.abper AS settlement_period_abper,
    rbco.ledat AS delivery_creation_date_ledat,
    rbco.menge_f AS quantity_menge_f,
    rbco.bpmng_f AS quantity_po_price_unit_bpmng_f,
    rbco.budget_pd AS budget_period_budget_pd,
    rbco.measure AS funded_program_measure,
    rbco.fmfgus_key AS us_government_fields_fmfgus_key,
    rbco.koart AS account_type_koart,
    rbco.aa_final_ind AS final_account_assignment_indicator_aa_final_ind,
    rbco.aa_final_qty AS final_account_assignment_quantity_aa_final_qty,
    rbco.aa_final_qty_f AS final_account_assignment_quantity_float_aa_final_qty_f,
    rbco.parked_qty AS parked_invoice_quantity_parked_qty,
    rbco.parked_qty_f AS parked_invoice_quantity_float_parked_qty_f,
    rbco.werks AS plant_werks,
    rbco.shkzg AS debit_credit_indicator_shkzg,
    rbco.mwskz AS tax_code_mwskz,
    rbco.txjcd AS tax_jurisdiction_txjcd,
    rbco.menge AS quantity_menge,
    rbco.bpmng AS quantity_po_price_unit_bpmng,
    rbco.meins AS base_unit_measure_meins,
    rbco.spgrs AS blocking_reason_item_amount_spgrs,
    rbco.sgtxt AS item_text_sgtxt,
    rbco.xskrl AS line_item_cash_discount_not_liable_indicator_xskrl,
    ${currency.amountWithDecimalShift("rbco.wrbtr", "currency_decimal")} AS amount_wrbtr,
    ${currency.amountWithDecimalShift("rbco.bnkan_fw", "currency_decimal")} AS delivery_costs_distribution_amount_bnkan_fw,
    ${currency.amountWithDecimalShift("rbco.fwbas", "currency_decimal")} AS tax_base_amount_fwbas,
    ${currency.amountWithDecimalShift("rbco.hwbas", "currency_decimal")} AS tax_base_amount_local_currency_hwbas,
    dimensional_date_bzdat.cal_year AS year_of_asset_value_date_bzdat,
    dimensional_date_bzdat.cal_month AS month_of_asset_value_date_bzdat,
    dimensional_date_bzdat.cal_quarter AS quarter_of_asset_value_date_bzdat,
    dimensional_date_bzdat.cal_week AS week_of_asset_value_date_bzdat,
    dimensional_date_ledat.cal_year AS year_of_delivery_creation_date_ledat,
    dimensional_date_ledat.cal_month AS month_of_delivery_creation_date_ledat,
    dimensional_date_ledat.cal_quarter AS quarter_of_delivery_creation_date_ledat,
    dimensional_date_ledat.cal_week AS week_of_delivery_creation_date_ledat,
    IFNULL(
      rbco.recordstamp,
      TIMESTAMP('1900-01-01 00:00:00+00')
    ) AS source_last_updated_at,
    CURRENT_TIMESTAMP() AS bq_loaded_at
  FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "rbco")} AS rbco
  LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "rbkp")} AS rbkp
    ON rbco.mandt = rbkp.mandt
    AND rbco.belnr = rbkp.belnr
    AND rbco.gjahr = rbkp.gjahr
  LEFT JOIN currency_decimal
    ON rbkp.waers = currency_decimal.currkey
  LEFT JOIN date_dimension AS dimensional_date_bzdat
    ON rbco.bzdat = dimensional_date_bzdat.date
  LEFT JOIN date_dimension AS dimensional_date_ledat
    ON rbco.ledat = dimensional_date_ledat.date
  ${sql_helper.buildDynamicWhere([
    incremental.getFilter(ctx, ["rbco"])
  ])}
  `
);
