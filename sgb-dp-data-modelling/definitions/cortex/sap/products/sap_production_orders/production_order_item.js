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
  "moduleId": "sap_production_orders"
};
const tableConfig = {
  "tableName": "production_order_item",
  "tags": [
    "sap",
    "manufacturing",
    "sap_pp",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "production_orders",
      "namespaced_module_type": "cortex_sap_products_production_orders",
      "module_id": "sap_production_orders",
      "line_of_business": "manufacturing",
      "sap_module": "sap_pp",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Production Planning (PP) module in the Manufacturing domain and provides Item-level material numbers, plants, batch assignments, and goods receipt values The data is captured at the granularity of Client (System), Order Number, and Order Item Number, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "order_number_aufnr": "Order Number, PK",
    "order_item_number_posnr": "Order Item Number, PK",
    "special_procurement_psobs": "Special Procurement",
    "quota_arrangement_qunum": "Quota Arrangement",
    "quota_arrangemt_item_qupos": "Quota Arrangement Item",
    "wbs_element_projn": "WBS Element",
    "planned_order_plnum": "Planned Order Number",
    "planned_start_date_strmp": "Planned Start Date",
    "year_of_planned_start_date_strmp": "Year of Planned Start Date",
    "month_of_planned_start_date_strmp": "Month of Planned Start Date",
    "quarter_of_planned_start_date_strmp": "Quarter of Planned Start Date",
    "week_of_planned_start_date_strmp": "Week of Planned Start Date",
    "planned_opening_date_etrmp": "Planned Opening Date",
    "sales_order_number_kdauf": "Sales Order Number",
    "sales_order_item_kdpos": "Sales Order Item",
    "sales_order_schedule_kdein": "Sales Order Schedule Line",
    "procurement_type_beskz": "Procurement Type",
    "scrap_quantity_psamg": "Item Scrap Quantity",
    "order_item_quantity_psmng": "Order Item Quantity",
    "qty_of_goods_recvd_wemng": "Quantity of Goods Received",
    "expect_variance_recept_iamng": "Expected Variance Receipt Quantity",
    "order_unit_of_meas_amein": "Order Unit of Measure",
    "base_unit_of_measure_meins": "Base Unit of Measure",
    "material_number_matnr": "Material Number",
    "scrap_quantity_pamng": "Component Scrap Quantity",
    "planned_order_qty_pgmng": "Planned Order Quantity",
    "acct_assignment_cat_knttp": "Account Assignment Category",
    "partial_conversion_tpauf": "Partial Conversion Indicator",
    "actual_deliv_date_ltrmi": "Actual Delivery Date",
    "delivery_date_from_planned_order_ltrmp": "Delivery Date From Planned Order",
    "cost_estimate_number_kalnr": "Cost Estimate Number",
    "overdeliv_tolerance_uebto": "Overdelivery Tolerance",
    "unltd_overdelivery_uebtk": "Unlimited Overdelivery Allowed",
    "underdel_tolerance_untto": "Underdelivery Tolerance",
    "stock_type_insmk": "Stock Type",
    "goods_receipt_wepos": "Goods Receipt Indicator",
    "valuation_type_bwtar": "Valuation Type",
    "valuation_category_bwtty": "Valuation Category",
    "planning_plant_pwerk": "Planning Plant",
    "storage_location_lgort": "Storage Location",
    "numerator_umrez": "Numerator",
    "denominator_umren": "Denominator",
    "gr_processing_time_webaz": "Goods Receipt Processing Time",
    "delivery_completed_elikz": "Delivery Completed",
    "run_schedule_header_safnr": "Run Schedule Header",
    "production_version_verid": "Production Version",
    "bom_explosion_number_sernr": "Bom Explosion Number",
    "standard_variant_techs": "Standard Variant",
    "plant_dwerk": "Plant",
    "order_category_dauty": "Order Category",
    "order_type_dauat": "Order Type",
    "basic_finish_date_dgltp": "Basic Finish Date",
    "scheduled_finish_dglts": "Scheduled Finish Date",
    "released_indicator_dfrei": "Released Indicator",
    "not_relevant_dnrel": "Not Relevant Indicator",
    "distribution_key_verto": "Distribution Key",
    "special_stock_sobkz": "Special Stock",
    "consumption_kzvbr": "Consumption Indicator",
    "value_of_goods_received_wewrt": "Value of Goods Received",
    "gr_non_valuated_weunb": "Goods Receipt Non-Valuated",
    "unloading_point_ablad": "Unloading Point",
    "goods_recipient_wempf": "Goods Recipient",
    "batch_charg": "Batch Number",
    "business_area_gsber": "Business Area",
    "gr_can_be_changed_weaed": "Goods Receipt Can Be Changed",
    "internal_object_no_cuobj": "Internal Object Number",
    "kanban_indicator_kbnkz": "Kanban Indicator",
    "settlement_res_no_arsnr": "Settlement Reservation Number",
    "item_settlem_reser_arsps": "Item Settlement Reservation",
    "reservation_krsnr": "Reservation",
    "item_number_of_reservation_krsps": "Item Number of Reservation",
    "cost_collector_key_kckey": "Cost Collector Key",
    "repetitive_mfg_rtp01": "Repetitive Manufacturing Indicator",
    "kanban_rtp02": "Kanban Repetitive Manufacturing Indicator",
    "sales_order_stock_rtp03": "Sales Order Stock Indicator",
    "external_ppc_rtp04": "External Production Planning Control",
    "valid_from_ksvon": "Valid From Date",
    "valid_to_ksbis": "Valid to Date",
    "object_number_objnp": "Object Number",
    "not_relevant_ndisr": "Not Relevant for Planning",
    "committed_qty_vfmng": "Committed Quantity",
    "overall_commitment_gsbtr": "Overall Commitment",
    "type_avail_check_kzavc": "Type of Availability Check",
    "spec_stk_valuation_kzbws": "Special Stock Valuation",
    "deletion_flag_xloek": "Deletion Flag",
    "serial_no_profile_sernp": "Serial Number Profile",
    "no_serial_numbers_anzsn": "Number of Serial Numbers",
    "change_indicator_objtype": "Change Indicator",
    "change_process_type_ch_proc": "Change Process Type",
    "fixed_price_co_product_fxpru": "Fixed Price Controlling-Product",
    "internal_object_no_cuobj_root": "Internal Object Number Root",
    "mrp_area_berid": "Mrp Area",
    "standard_variant_techs_copy": "Standard Variant Copy",
    "stock_segment_sgt_scat": "Stock Segment",
    "customer_kunnr2": "Customer Number",
    "season_year_fsh_season_year": "Season Year",
    "season_fsh_season": "Season",
    "collection_fsh_collection": "Collection",
    "theme_fsh_theme": "Theme",
    "allocated_stock_quantity_fsh_salloc_qty": "Allocated Stock Quantity",
    "number_of_original_order_mill_oc_aufnr_u": "Number of Original Order",
    "confirmed_quantity_mill_oc_rumng": "Confirmed Quantity",
    "sequence_mill_oc_sort": "Sequence Number",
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
    "order_number_aufnr",
    "order_item_number_posnr"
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
  afpo.mandt AS client_mandt,
  afpo.aufnr AS order_number_aufnr,
  afpo.posnr AS order_item_number_posnr,
  afpo.psobs AS special_procurement_psobs,
  afpo.qunum AS quota_arrangement_qunum,
  afpo.qupos AS quota_arrangemt_item_qupos,
  afpo.projn AS wbs_element_projn,
  afpo.plnum AS planned_order_plnum,
  afpo.strmp AS planned_start_date_strmp,
  dimensional_date_strmp.cal_year AS year_of_planned_start_date_strmp,
  dimensional_date_strmp.cal_month AS month_of_planned_start_date_strmp,
  dimensional_date_strmp.cal_quarter AS quarter_of_planned_start_date_strmp,
  dimensional_date_strmp.cal_week AS week_of_planned_start_date_strmp,
  afpo.etrmp AS planned_opening_date_etrmp,
  afpo.kdauf AS sales_order_number_kdauf,
  afpo.kdpos AS sales_order_item_kdpos,
  afpo.kdein AS sales_order_schedule_kdein,
  afpo.beskz AS procurement_type_beskz,
  afpo.psamg AS scrap_quantity_psamg,
  afpo.psmng AS order_item_quantity_psmng,
  afpo.wemng AS qty_of_goods_recvd_wemng,
  afpo.iamng AS expect_variance_recept_iamng,
  afpo.amein AS order_unit_of_meas_amein,
  afpo.meins AS base_unit_of_measure_meins,
  afpo.matnr AS material_number_matnr,
  afpo.pamng AS scrap_quantity_pamng,
  afpo.pgmng AS planned_order_qty_pgmng,
  afpo.knttp AS acct_assignment_cat_knttp,
  afpo.tpauf AS partial_conversion_tpauf,
  afpo.ltrmi AS actual_deliv_date_ltrmi,
  afpo.ltrmp AS delivery_date_from_planned_order_ltrmp,
  afpo.kalnr AS cost_estimate_number_kalnr,
  afpo.uebto AS overdeliv_tolerance_uebto,
  afpo.uebtk AS unltd_overdelivery_uebtk,
  afpo.untto AS underdel_tolerance_untto,
  afpo.insmk AS stock_type_insmk,
  afpo.wepos AS goods_receipt_wepos,
  afpo.bwtar AS valuation_type_bwtar,
  afpo.bwtty AS valuation_category_bwtty,
  afpo.pwerk AS planning_plant_pwerk,
  afpo.lgort AS storage_location_lgort,
  afpo.umrez AS numerator_umrez,
  afpo.umren AS denominator_umren,
  afpo.webaz AS gr_processing_time_webaz,
  afpo.elikz AS delivery_completed_elikz,
  afpo.safnr AS run_schedule_header_safnr,
  afpo.verid AS production_version_verid,
  afpo.sernr AS bom_explosion_number_sernr,
  afpo.techs AS standard_variant_techs,
  afpo.dwerk AS plant_dwerk,
  afpo.dauty AS order_category_dauty,
  afpo.dauat AS order_type_dauat,
  afpo.dgltp AS basic_finish_date_dgltp,
  afpo.dglts AS scheduled_finish_dglts,
  afpo.dfrei AS released_indicator_dfrei,
  afpo.dnrel AS not_relevant_dnrel,
  afpo.verto AS distribution_key_verto,
  afpo.sobkz AS special_stock_sobkz,
  afpo.kzvbr AS consumption_kzvbr,
  ${currency.amountWithDecimalShift("afpo.wewrt", "currency_decimal_waers")} AS value_of_goods_received_wewrt,
  afpo.weunb AS gr_non_valuated_weunb,
  afpo.ablad AS unloading_point_ablad,
  afpo.wempf AS goods_recipient_wempf,
  afpo.charg AS batch_charg,
  afpo.gsber AS business_area_gsber,
  afpo.weaed AS gr_can_be_changed_weaed,
  afpo.cuobj AS internal_object_no_cuobj,
  afpo.kbnkz AS kanban_indicator_kbnkz,
  afpo.arsnr AS settlement_res_no_arsnr,
  afpo.arsps AS item_settlem_reser_arsps,
  afpo.krsnr AS reservation_krsnr,
  afpo.krsps AS item_number_of_reservation_krsps,
  afpo.kckey AS cost_collector_key_kckey,
  afpo.rtp01 AS repetitive_mfg_rtp01,
  afpo.rtp02 AS kanban_rtp02,
  afpo.rtp03 AS sales_order_stock_rtp03,
  afpo.rtp04 AS external_ppc_rtp04,
  afpo.ksvon AS valid_from_ksvon,
  afpo.ksbis AS valid_to_ksbis,
  afpo.objnp AS object_number_objnp,
  afpo.ndisr AS not_relevant_ndisr,
  afpo.vfmng AS committed_qty_vfmng,
  afpo.gsbtr AS overall_commitment_gsbtr,
  afpo.kzavc AS type_avail_check_kzavc,
  afpo.kzbws AS spec_stk_valuation_kzbws,
  afpo.xloek AS deletion_flag_xloek,
  afpo.sernp AS serial_no_profile_sernp,
  afpo.anzsn AS no_serial_numbers_anzsn,
  afpo.objtype AS change_indicator_objtype,
  afpo.ch_proc AS change_process_type_ch_proc,
  afpo.fxpru AS fixed_price_co_product_fxpru,
  afpo.cuobj_root AS internal_object_no_cuobj_root,
  afpo.berid AS mrp_area_berid,
  afpo.techs_copy AS standard_variant_techs_copy,
  afpo.sgt_scat AS stock_segment_sgt_scat,
  afpo.kunnr2 AS customer_kunnr2,
  afpo.fsh_season_year AS season_year_fsh_season_year,
  afpo.fsh_season AS season_fsh_season,
  afpo.fsh_collection AS collection_fsh_collection,
  afpo.fsh_theme AS theme_fsh_theme,
  afpo.fsh_salloc_qty AS allocated_stock_quantity_fsh_salloc_qty,
  afpo.mill_oc_aufnr_u AS number_of_original_order_mill_oc_aufnr_u,
  afpo.mill_oc_rumng AS confirmed_quantity_mill_oc_rumng,
  afpo.mill_oc_sort AS sequence_mill_oc_sort,
  IFNULL(
    afpo.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "afpo")} AS afpo
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "aufk")} AS aufk
  ON afpo.mandt = aufk.mandt
  AND afpo.aufnr = aufk.aufnr
LEFT JOIN currency_decimal AS currency_decimal_waers
  ON aufk.waers = currency_decimal_waers.currkey
LEFT JOIN date_dimension AS dimensional_date_strmp
  ON afpo.strmp = dimensional_date_strmp.date
${sql_helper.buildDynamicWhere([
    incremental.getFilter(ctx, ["afpo"])
  ])}
`
);
