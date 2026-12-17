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
  "moduleId": "sap_order_master_data"
};
const tableConfig = {
  "tableName": "order_master_data",
  "tags": [
    "sap",
    "manufacturing",
    "sap_pp",
    "sap_co",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "order_master_data",
      "namespaced_module_type": "cortex_sap_products_order_master_data",
      "module_id": "sap_order_master_data",
      "line_of_business": "manufacturing",
      "sap_module": "sap_pp",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Production Planning (PP), Controlling (CO) module in the Manufacturing, Finance domain and provides Enriched master records for all SAP system orders The data is captured at the granularity of Client (System) and Order Number, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "order_number_aufnr": "Order Number, PK",
    "order_type_auart": "Order Type",
    "order_category_autyp": "Order Category",
    "reference_order_refnr": "Reference Order",
    "entered_by_ernam": "Entered by",
    "created_on_erdat": "Created on",
    "year_of_created_on_erdat": "Year of Creation Date",
    "month_of_created_on_erdat": "Month of Creation Date",
    "quarter_of_created_on_erdat": "Quarter of Creation Date",
    "week_of_created_on_erdat": "Week of Creation Date",
    "last_changed_by_aenam": "Last Changed by",
    "change_date_aedat": "Change Date for Order Master",
    "description_ktext": "Description",
    "long_text_exists_ltext": "Long Text Exists",
    "company_code_bukrs": "Company Code",
    "plant_werks": "Plant",
    "business_area_gsber": "Business Area",
    "controlling_area_kokrs": "Controlling Area",
    "cost_collector_key_cckey": "Cost Collector Key",
    "responsible_cost_center_kostv": "Responsible Cost Center",
    "location_plant_stort": "Location Plant",
    "location_plant_sowrk": "Location Plant Details",
    "statistical_order_astkz": "Statistical Indicator",
    "currency_key_waers": "Currency Key",
    "order_status_astnr": "Order Status",
    "status_change_stdat": "Status Change Date",
    "reached_status_estnr": "Reached Status",
    "created_phas0": "Created Phase Indicator",
    "released_phas1": "Released Phase Indicator",
    "completed_phas2": "Completed Phase Indicator",
    "closed_phas3": "Closed Phase Indicator",
    "planned_release_pdat1": "Planned Release Date",
    "planned_completion_pdat2": "Planned Completion Date",
    "planned_closing_date_pdat3": "Planned Closing Date",
    "release_date_idat1": "Actual Release Date",
    "technical_completion_idat2": "Technical Completion Date",
    "close_idat3": "Actual Closing Date",
    "object_id_objid": "Object Id",
    "disallowed_trans_grp_vogrp": "Disallowed Transaction Group",
    "deletion_flag_loekz": "Deletion Flag",
    "plan_line_items_plgkz": "Plan Line Items Indicator",
    "usage_kvewe": "Usage Key",
    "application_kappl": "Application Key",
    "costing_sheet_kalsm": "Costing Sheet",
    "overhead_key_zschl": "Overhead Key",
    "processing_group_abkrs": "Processing Group",
    "settlement_cost_elem_kstar": "Settlement Cost Element",
    "cost_center_kostl": "Cost Center",
    "gl_account_saknr": "General Ledger Account",
    "allocation_set_setnm": "Allocation Set",
    "cost_center_true_postings_cycle": "Cost Center True Postings Cycle",
    "start_date_sdate": "Start Date",
    "sequence_number_seqnr": "Sequence Number",
    "applicant_user0": "Applicant Name",
    "telephone_user1": "Telephone Number",
    "person_responsible_user2": "Person Responsible",
    "telephone_user3": "Secondary Telephone Number",
    "estimated_costs_user4": "Estimated Costs",
    "application_date_user5": "Application Date",
    "department_user6": "Department Name",
    "work_start_user7": "Work Start Date",
    "end_of_work_user8": "End of Work Date",
    "work_approval_user9": "Work Approval Indicator",
    "object_number_objnr": "Object Number",
    "profit_center_prctr": "Profit Center",
    "wbs_element_pspel": "WBS Element",
    "variance_key_awsls": "Variance Key",
    "results_analysis_key_abgsl": "Results Analysis Key",
    "tax_jurisdiction_txjcd": "Tax Jurisdiction",
    "functional_area_func_area": "Functional Area",
    "object_class_scope": "Object Class",
    "integrated_planning_plint": "Integrated Planning Indicator",
    "sales_order_kdauf": "Sales Order",
    "sales_order_item_kdpos": "Sales Order Item",
    "external_order_no_aufex": "External Order Number",
    "investment_profile_ivpro": "Investment Profile",
    "logical_system_logsystem": "Logical System",
    "multiple_items_flg_mltps": "Multiple Items Indicator",
    "requesting_co_code_abukr": "Requesting Company Code",
    "request_cost_center_akstl": "Requesting Cost Center",
    "scale_sizecl": "Scale Size Class",
    "investment_reason_izwek": "Investment Reason",
    "envir_investment_umwkz": "Environmental Investment Reason",
    "cost_collector_kstempf": "Cost Collector",
    "interest_profile_zschm": "Interest Profile",
    "cost_collector_pkosa": "Cost Collector Product Key",
    "requesting_order_anfaufnr": "Requesting Order Number",
    "production_process_no_procnr": "Production Process Number",
    "process_category_proty": "Process Category",
    "refurbishment_order_rsord": "Refurbishment Order Indicator",
    "accounting_indicator_bemot": "Accounting Indicator",
    "address_number_adrnra": "Address Number",
    "time_created_erfzeit": "Time Created",
    "changed_at_aezeit": "Changed At Time",
    "costing_variant_cstg_vrnt": "Costing Variant",
    "cost_estimate_number_costestnr": "Cost Estimate Number",
    "person_responsible_veraa_user": "Person Responsible User Id",
    "joint_venture_vname": "Joint Venture Name",
    "recovery_indicator_recid": "Recovery Indicator",
    "equity_type_etype": "Equity Type",
    "joint_venture_object_type_otype": "Joint Venture Object Type",
    "jib_jibe_class_jv_jibcl": "Jib/Jibe Class",
    "jib_jibe_subclass_a_jv_jibsa": "Jib/Jibe Subclass a",
    "orig_cost_object_jv_oco": "Original Cost Object",
    "main_work_center_vaplz": "Main Work Center",
    "plant_for_workcenter_wawrk": "Plant for Work Center",
    "regulatory_indicator_ferc_ind": "Regulatory Indicator",
    "claim_creation_control_indicator_claim_control": "Claim Creation Control Indicator",
    "claim_inconsistent_with_order_update_needed": "Claim Inconsistent with Order",
    "claim_update_trigger_update_control": "Claim Update Trigger",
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
    "order_number_aufnr"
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
  aufk.mandt AS client_mandt,
  aufk.aufnr AS order_number_aufnr,
  aufk.auart AS order_type_auart,
  aufk.autyp AS order_category_autyp,
  aufk.refnr AS reference_order_refnr,
  aufk.ernam AS entered_by_ernam,
  aufk.erdat AS created_on_erdat,
  dimensional_date_erdat.cal_year AS year_of_created_on_erdat,
  dimensional_date_erdat.cal_month AS month_of_created_on_erdat,
  dimensional_date_erdat.cal_quarter AS quarter_of_created_on_erdat,
  dimensional_date_erdat.cal_week AS week_of_created_on_erdat,
  aufk.aenam AS last_changed_by_aenam,
  aufk.aedat AS change_date_aedat,
  aufk.ktext AS description_ktext,
  aufk.ltext AS long_text_exists_ltext,
  aufk.bukrs AS company_code_bukrs,
  aufk.werks AS plant_werks,
  aufk.gsber AS business_area_gsber,
  aufk.kokrs AS controlling_area_kokrs,
  aufk.cckey AS cost_collector_key_cckey,
  aufk.kostv AS responsible_cost_center_kostv,
  aufk.stort AS location_plant_stort,
  aufk.sowrk AS location_plant_sowrk,
  aufk.astkz AS statistical_order_astkz,
  aufk.waers AS currency_key_waers,
  aufk.astnr AS order_status_astnr,
  aufk.stdat AS status_change_stdat,
  aufk.estnr AS reached_status_estnr,
  aufk.phas0 AS created_phas0,
  aufk.phas1 AS released_phas1,
  aufk.phas2 AS completed_phas2,
  aufk.phas3 AS closed_phas3,
  aufk.pdat1 AS planned_release_pdat1,
  aufk.pdat2 AS planned_completion_pdat2,
  aufk.pdat3 AS planned_closing_date_pdat3,
  aufk.idat1 AS release_date_idat1,
  aufk.idat2 AS technical_completion_idat2,
  aufk.idat3 AS close_idat3,
  aufk.objid AS object_id_objid,
  aufk.vogrp AS disallowed_trans_grp_vogrp,
  aufk.loekz AS deletion_flag_loekz,
  aufk.plgkz AS plan_line_items_plgkz,
  aufk.kvewe AS usage_kvewe,
  aufk.kappl AS application_kappl,
  aufk.kalsm AS costing_sheet_kalsm,
  aufk.zschl AS overhead_key_zschl,
  aufk.abkrs AS processing_group_abkrs,
  aufk.kstar AS settlement_cost_elem_kstar,
  aufk.kostl AS cost_center_kostl,
  aufk.saknr AS gl_account_saknr,
  aufk.setnm AS allocation_set_setnm,
  aufk.cycle AS cost_center_true_postings_cycle,
  aufk.sdate AS start_date_sdate,
  aufk.seqnr AS sequence_number_seqnr,
  aufk.user0 AS applicant_user0,
  aufk.user1 AS telephone_user1,
  aufk.user2 AS person_responsible_user2,
  aufk.user3 AS telephone_user3,
  ${currency.amountWithDecimalShift("aufk.user4", "currency_decimal_waers")} AS estimated_costs_user4,
  aufk.user5 AS application_date_user5,
  aufk.user6 AS department_user6,
  aufk.user7 AS work_start_user7,
  aufk.user8 AS end_of_work_user8,
  aufk.user9 AS work_approval_user9,
  aufk.objnr AS object_number_objnr,
  aufk.prctr AS profit_center_prctr,
  aufk.pspel AS wbs_element_pspel,
  aufk.awsls AS variance_key_awsls,
  aufk.abgsl AS results_analysis_key_abgsl,
  aufk.txjcd AS tax_jurisdiction_txjcd,
  aufk.func_area AS functional_area_func_area,
  aufk.scope AS object_class_scope,
  aufk.plint AS integrated_planning_plint,
  aufk.kdauf AS sales_order_kdauf,
  aufk.kdpos AS sales_order_item_kdpos,
  aufk.aufex AS external_order_no_aufex,
  aufk.ivpro AS investment_profile_ivpro,
  aufk.logsystem AS logical_system_logsystem,
  aufk.flg_mltps AS multiple_items_flg_mltps,
  aufk.abukr AS requesting_co_code_abukr,
  aufk.akstl AS request_cost_center_akstl,
  aufk.sizecl AS scale_sizecl,
  aufk.izwek AS investment_reason_izwek,
  aufk.umwkz AS envir_investment_umwkz,
  aufk.kstempf AS cost_collector_kstempf,
  aufk.zschm AS interest_profile_zschm,
  aufk.pkosa AS cost_collector_pkosa,
  aufk.anfaufnr AS requesting_order_anfaufnr,
  aufk.procnr AS production_process_no_procnr,
  aufk.proty AS process_category_proty,
  aufk.rsord AS refurbishment_order_rsord,
  aufk.bemot AS accounting_indicator_bemot,
  aufk.adrnra AS address_number_adrnra,
  aufk.erfzeit AS time_created_erfzeit,
  aufk.aezeit AS changed_at_aezeit,
  aufk.cstg_vrnt AS costing_variant_cstg_vrnt,
  aufk.costestnr AS cost_estimate_number_costestnr,
  aufk.veraa_user AS person_responsible_veraa_user,
  aufk.vname AS joint_venture_vname,
  aufk.recid AS recovery_indicator_recid,
  aufk.etype AS equity_type_etype,
  aufk.otype AS joint_venture_object_type_otype,
  aufk.jv_jibcl AS jib_jibe_class_jv_jibcl,
  aufk.jv_jibsa AS jib_jibe_subclass_a_jv_jibsa,
  aufk.jv_oco AS orig_cost_object_jv_oco,
  aufk.vaplz AS main_work_center_vaplz,
  aufk.wawrk AS plant_for_workcenter_wawrk,
  aufk.ferc_ind AS regulatory_indicator_ferc_ind,
  aufk.claim_control AS claim_creation_control_indicator_claim_control,
  aufk.update_needed AS claim_inconsistent_with_order_update_needed,
  aufk.update_control AS claim_update_trigger_update_control,
  IFNULL(
    aufk.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "aufk")} AS aufk
LEFT JOIN currency_decimal AS currency_decimal_waers
  ON aufk.waers = currency_decimal_waers.currkey
LEFT JOIN date_dimension AS dimensional_date_erdat
  ON aufk.erdat = dimensional_date_erdat.date
${sql_helper.buildDynamicWhere([
    incremental.getFilter(ctx, ["aufk"])
  ])}
`
);
