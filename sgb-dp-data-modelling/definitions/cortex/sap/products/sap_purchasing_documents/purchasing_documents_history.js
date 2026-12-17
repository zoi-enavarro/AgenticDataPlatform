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
  "moduleId": "sap_purchasing_documents"
};
const tableConfig = {
  "tableName": "purchasing_documents_history",
  "tags": [
    "sap",
    "supply_chain",
    "sap_mm",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "purchasing_documents",
      "namespaced_module_type": "cortex_sap_products_purchasing_documents",
      "module_id": "sap_purchasing_documents",
      "line_of_business": "supply_chain",
      "sap_module": "sap_mm",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides the historical transactions and updates for purchasing documents from EKBE. The data is captured at the granularity of Client (System), Purchasing Document, Item, Seq No Of Account Assgt, Trans Event Type, Material Doc Year, Material Document, and Material Doc Item, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "purchasing_document_ebeln": "Purchasing Document, PK",
    "item_ebelp": "Item, PK",
    "seq_number_of_account_assignment_zekkn": "Sequential Number of Account Assignment, PK",
    "transaction_event_type_vgabe": "Transaction/Event Type, PK",
    "material_document_year_gjahr": "Material Document Year, PK",
    "material_document_belnr": "Material Document, PK",
    "material_document_item_buzei": "Material Document.Item, PK",
    "po_history_category_bewtp": "PO History Category",
    "movement_type_bwart": "Movement Type",
    "posting_date_budat": "Posting Date",
    "quantity_menge": "Quantity",
    "quantity_in_opun_bpmng": "Quantity in Order Price Unit",
    "amount_in_loc_cur_dmbtr": "Amount in Local Currency",
    "amount_wrbtr": "Amount",
    "currency_waers": "Currency",
    "gr_ir_clearing_value_in_local_currency_arewr": "Goods Receipt/Invoice Receipt Clearing Value in Local Currency",
    "gr_blck_stock_in_oun_wesbs": "Goods Receipt Blocked Stock in Order Unit",
    "gr_blocked_stck_opun_bpwes": "Goods Receipt Blocked Stock in Order Price Unit",
    "debit_credit_ind_shkzg": "Debit/Credit Ind",
    "valuation_type_bwtar": "Valuation Type",
    "delivery_completed_elikz": "Delivery Completed",
    "reference_xblnr": "Reference",
    "fisc_year_reference_document_lfgja": "Fiscal Year Reference Document",
    "reference_document_lfbnr": "Reference Document",
    "reference_document_item_lfpos": "Reference Document Item",
    "reason_for_movement_grund": "Reason for Movement",
    "entry_date_cpudt": "Entry Date",
    "time_of_entry_cputm": "Time of Entry",
    "invoice_value_reewr": "Invoice Value",
    "compliance_with_shipping_instr_evere": "Compliance with Shipping Instr",
    "invoice_value_in_fc_refwr": "Invoice Value in Foreign Currency",
    "material_matnr": "Material",
    "plant_werks": "Plant",
    "revgr_despite_ir_xwsbr": "Revgr Despite Invoice Receipt",
    "sequential_number_etens": "Sequential Number",
    "document_condition_number_knumv": "Document Condition Number",
    "tax_code_mwskz": "Tax Code",
    "tax_country": "Tax Country",
    "del_note_quantity_lsmng": "Del Note Quantity",
    "delivery_note_unit_lsmeh": "Delivery Note Unit",
    "material_ematn": "Material",
    "gr_ir_clearing_value_in_fc_areww": "Goods Receipt/Invoice Receipt Clearing Value in Foreign Currency",
    "local_currency_hswae": "Local Currency",
    "quantity_bamng": "Quantity",
    "batch_charg": "Batch",
    "document_date_bldat": "Document Date",
    "calcn_of_value_open_xwoff": "Calcn of Value Open",
    "unplanned_account_assgmt_inv_verification_xunpl": "Unplanned Account Assignment: Invoice Verification",
    "created_by_ernam": "Created by",
    "service_srvpos": "Service",
    "package_number_packno": "Package Number",
    "service_line_introw": "Service Line",
    "seq_number_of_po_acc_assignment_bekkn": "Sequential Number of PO Account Assignment",
    "srv_returns_indicator_lemin": "Service Returns Indicator",
    "gr_ir_clearing_value_in_fc_arewb": "Goods Receipt/Invoice Receipt Clearing Value in Foreign Currency",
    "fc_invoice_amount_rewrb": "Foreign Currency Invoice Amount",
    "sap_release_saprl": "Sap Release",
    "quantity_menge_pop": "Quantity",
    "quantity_in_opun_bpmng_pop": "Quantity in Order Price Unit",
    "amount_in_loc_cur_dmbtr_pop": "Amount in Local Currency",
    "amount_wrbtr_pop": "Amount",
    "value_gr_blocked_stock_in_oun_wesbb": "Value Goods Receipt Blocked Stock in Order Unit",
    "valuated_gr_blocked_stock_in_opun_bpweb": "Valuated Goods Receipt Blocked Stock in Order Price Unit",
    "origin_acceptance_weora": "Origin Acceptance",
    "gr_ir_clearing_value_in_local_currency_arewr_pop": "Goods Receipt/Invoice Receipt Clearing Value in Local Currency",
    "exch_rate_diff_amount_kudif": "Exchange Rate Difference Amount",
    "retention_in_document_currency_retamt_fc": "Retention in Document Currency",
    "retention_in_company_code_currency_retamt_lc": "Retention in Company Code Currency",
    "posted_retention_in_document_currency_retamtp_fc": "Posted Retention in Document Currency",
    "posted_security_retention_in_cc_currency_retamtp_lc": "Posted Security Retention in Cc Currency",
    "multiple_account_assignment_xmacc": "Multiple Account Assignment",
    "exchange_rate_wkurs": "Exchange Rate",
    "origin_of_an_invoice_item_inv_item_origin": "Origin of an Invoice Item",
    "delivery_vbeln_st": "Delivery",
    "item_vbelp_st": "Item",
    "stock_segment_sgt_scat": "Stock Segment",
    "ses_unit_of_measure_sesuom": "Ses Unit of Measure",
    "logical_system_logsy": "Logical System",
    "slqupd_et_upd": "Schedule Line Updated",
    "quantity_in_parallel_uom_cwm_bamng": "Quantity in Parallel Unit of Measure",
    "gr_blocked_stock_in_base_parallel_uom_cwm_wesbs": "Goods Receipt Blocked Stock in Base/Parallel Unit of Measure",
    "puom_type_cwm_ty2tq": "Parallel Unit of Measure Type",
    "gr_blkd_stk_in_basis_or_parallel_uom_cwm_wesbb": "Goods Receipt Blkd Stk in Basis Or Parallel Unit of Measure",
    "die_complete_flag_j_sc_die_comp_f": "Die Complete Flag",
    "season_year_fsh_season_year": "Season Year",
    "season_fsh_season": "Season",
    "collection_fsh_collection": "Collection",
    "theme_fsh_theme": "Theme",
    "quantity_quantity_diff": "Quantity",
    "characteristic_value_1_wrf_charstc1": "Characteristic Value 1",
    "characteristic_value_2_wrf_charstc2": "Characteristic Value 2",
    "characteristic_value_3_wrf_charstc3": "Characteristic Value 3",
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
    "purchasing_document_ebeln",
    "item_ebelp",
    "seq_number_of_account_assignment_zekkn",
    "transaction_event_type_vgabe",
    "material_document_year_gjahr",
    "material_document_belnr",
    "material_document_item_buzei"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH currency_decimal AS (
  ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
)
SELECT
  ekbe.mandt AS client_mandt,
  ekbe.ebeln AS purchasing_document_ebeln,
  ekbe.ebelp AS item_ebelp,
  ekbe.zekkn AS seq_number_of_account_assignment_zekkn,
  ekbe.vgabe AS transaction_event_type_vgabe,
  ekbe.gjahr AS material_document_year_gjahr,
  ekbe.belnr AS material_document_belnr,
  ekbe.buzei AS material_document_item_buzei,
  ekbe.bewtp AS po_history_category_bewtp,
  ekbe.bwart AS movement_type_bwart,
  ekbe.budat AS posting_date_budat,
  ekbe.menge AS quantity_menge,
  ekbe.bpmng AS quantity_in_opun_bpmng,
  ${currency.amountWithDecimalShift("ekbe.dmbtr", "currency_decimal_hswae")} AS amount_in_loc_cur_dmbtr,
  ${currency.amountWithDecimalShift("ekbe.wrbtr", "currency_decimal_waers")} AS amount_wrbtr,
  ekbe.waers AS currency_waers,
  ${currency.amountWithDecimalShift("ekbe.arewr", "currency_decimal_hswae")} AS gr_ir_clearing_value_in_local_currency_arewr,
  ekbe.wesbs AS gr_blck_stock_in_oun_wesbs,
  ekbe.bpwes AS gr_blocked_stck_opun_bpwes,
  ekbe.shkzg AS debit_credit_ind_shkzg,
  ekbe.bwtar AS valuation_type_bwtar,
  ekbe.elikz AS delivery_completed_elikz,
  ekbe.xblnr AS reference_xblnr,
  ekbe.lfgja AS fisc_year_reference_document_lfgja,
  ekbe.lfbnr AS reference_document_lfbnr,
  ekbe.lfpos AS reference_document_item_lfpos,
  ekbe.grund AS reason_for_movement_grund,
  ekbe.cpudt AS entry_date_cpudt,
  ekbe.cputm AS time_of_entry_cputm,
  ${currency.amountWithDecimalShift("ekbe.reewr", "currency_decimal_hswae")} AS invoice_value_reewr,
  ekbe.evere AS compliance_with_shipping_instr_evere,
  ${currency.amountWithDecimalShift("ekbe.refwr", "currency_decimal_waers")} AS invoice_value_in_fc_refwr,
  ekbe.matnr AS material_matnr,
  ekbe.werks AS plant_werks,
  ekbe.xwsbr AS revgr_despite_ir_xwsbr,
  ekbe.etens AS sequential_number_etens,
  ekbe.knumv AS document_condition_number_knumv,
  ekbe.mwskz AS tax_code_mwskz,
  ekbe.tax_country AS tax_country,
  ekbe.lsmng AS del_note_quantity_lsmng,
  ekbe.lsmeh AS delivery_note_unit_lsmeh,
  ekbe.ematn AS material_ematn,
  ${currency.amountWithDecimalShift("ekbe.areww", "currency_decimal_waers")} AS gr_ir_clearing_value_in_fc_areww,
  ekbe.hswae AS local_currency_hswae,
  ekbe.bamng AS quantity_bamng,
  ekbe.charg AS batch_charg,
  ekbe.bldat AS document_date_bldat,
  ekbe.xwoff AS calcn_of_value_open_xwoff,
  ekbe.xunpl AS unplanned_account_assgmt_inv_verification_xunpl,
  ekbe.ernam AS created_by_ernam,
  ekbe.srvpos AS service_srvpos,
  ekbe.packno AS package_number_packno,
  ekbe.introw AS service_line_introw,
  ekbe.bekkn AS seq_number_of_po_acc_assignment_bekkn,
  ekbe.lemin AS srv_returns_indicator_lemin,
  ${currency.amountWithDecimalShift("ekbe.arewb", "currency_decimal_waers")} AS gr_ir_clearing_value_in_fc_arewb,
  ${currency.amountWithDecimalShift("ekbe.rewrb", "currency_decimal_waers")} AS fc_invoice_amount_rewrb,
  ekbe.saprl AS sap_release_saprl,
  ekbe.menge_pop AS quantity_menge_pop,
  ekbe.bpmng_pop AS quantity_in_opun_bpmng_pop,
  ${currency.amountWithDecimalShift("ekbe.dmbtr_pop", "currency_decimal_hswae")} AS amount_in_loc_cur_dmbtr_pop,
  ${currency.amountWithDecimalShift("ekbe.wrbtr_pop", "currency_decimal_waers")} AS amount_wrbtr_pop,
  ekbe.wesbb AS value_gr_blocked_stock_in_oun_wesbb,
  ekbe.bpweb AS valuated_gr_blocked_stock_in_opun_bpweb,
  ekbe.weora AS origin_acceptance_weora,
  ${currency.amountWithDecimalShift("ekbe.arewr_pop", "currency_decimal_hswae")} AS gr_ir_clearing_value_in_local_currency_arewr_pop,
  ${currency.amountWithDecimalShift("ekbe.kudif", "currency_decimal_waers")} AS exch_rate_diff_amount_kudif,
  ${currency.amountWithDecimalShift("ekbe.retamt_fc", "currency_decimal_waers")} AS retention_in_document_currency_retamt_fc,
  ${currency.amountWithDecimalShift("ekbe.retamt_lc", "currency_decimal_hswae")} AS retention_in_company_code_currency_retamt_lc,
  ${currency.amountWithDecimalShift("ekbe.retamtp_fc", "currency_decimal_waers")} AS posted_retention_in_document_currency_retamtp_fc,
  ${currency.amountWithDecimalShift("ekbe.retamtp_lc", "currency_decimal_hswae")} AS posted_security_retention_in_cc_currency_retamtp_lc,
  ekbe.xmacc AS multiple_account_assignment_xmacc,
  ekbe.wkurs AS exchange_rate_wkurs,
  ekbe.inv_item_origin AS origin_of_an_invoice_item_inv_item_origin,
  ekbe.vbeln_st AS delivery_vbeln_st,
  ekbe.vbelp_st AS item_vbelp_st,
  ekbe.sgt_scat AS stock_segment_sgt_scat,
  ekbe.sesuom AS ses_unit_of_measure_sesuom,
  ekbe.logsy AS logical_system_logsy,
  ekbe.et_upd AS slqupd_et_upd,
  ekbe.cwm_bamng AS quantity_in_parallel_uom_cwm_bamng,
  ekbe.cwm_wesbs AS gr_blocked_stock_in_base_parallel_uom_cwm_wesbs,
  ekbe.cwm_ty2tq AS puom_type_cwm_ty2tq,
  ekbe.cwm_wesbb AS gr_blkd_stk_in_basis_or_parallel_uom_cwm_wesbb,
  ekbe.j_sc_die_comp_f AS die_complete_flag_j_sc_die_comp_f,
  ekbe.fsh_season_year AS season_year_fsh_season_year,
  ekbe.fsh_season AS season_fsh_season,
  ekbe.fsh_collection AS collection_fsh_collection,
  ekbe.fsh_theme AS theme_fsh_theme,
  ekbe.qty_diff AS quantity_quantity_diff,
  ekbe.wrf_charstc1 AS characteristic_value_1_wrf_charstc1,
  ekbe.wrf_charstc2 AS characteristic_value_2_wrf_charstc2,
  ekbe.wrf_charstc3 AS characteristic_value_3_wrf_charstc3,
  IFNULL(
    ekbe.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "ekbe")} AS ekbe
LEFT JOIN currency_decimal AS currency_decimal_waers
  ON ekbe.waers = currency_decimal_waers.currkey
LEFT JOIN currency_decimal AS currency_decimal_hswae
  ON ekbe.hswae = currency_decimal_hswae.currkey
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["ekbe"])
])}
`
);
