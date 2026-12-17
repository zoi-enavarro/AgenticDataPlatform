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
  "moduleId": "sap_cost_and_profit_centers"
};
const tableConfig = {
  "tableName": "cost_centers",
  "tags": [
    "sap",
    "finance",
    "sap_co",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "cost_and_profit_centers",
      "namespaced_module_type": "cortex_sap_products_cost_and_profit_centers",
      "module_id": "sap_cost_and_profit_centers",
      "line_of_business": "finance",
      "sap_module": "sap_co",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Controlling (CO) module in the Finance domain and provides cost center master definitions from CSKS and CSKT, including valid date ranges, company codes, departments, responsible persons, lock indicators, and multi-lingual names/descriptions, to support corporate spend tracking. The data is captured at the granularity of Client (System), Controlling Area, Cost Center, Valid To, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "controlling_area_kokrs": "Controlling Area, PK",
    "cost_center_kostl": "Cost Center, PK",
    "valid_to_datbi": "Valid to, PK",
    "language_spras": "Language Key of Description, PK",
    "valid_from_datab": "Valid From",
    "lock_indicator_for_actual_primary_postings_bkzkp": "Actual Primary Costs",
    "lock_indicator_for_plan_primary_costs_pkzkp": "Plan Primary Costs",
    "company_code_bukrs": "Company Code",
    "business_area_gsber": "Business Area",
    "cost_center_category_kosar": "Cost Center Category",
    "person_responsible_verak": "Person Responsible",
    "user_responsible_verak_user": "User Responsible",
    "currency_key_waers": "Currency",
    "costing_sheet_kalsm": "Costing Sheet",
    "tax_jurisdiction_txjcd": "Tax Jurisdiction",
    "profit_center_prctr": "Profit Center",
    "plant_werks": "Plant",
    "logical_system_logsystem": "Logical System",
    "created_on_ersda": "Entered on",
    "entered_by_usnam": "Created by",
    "lock_indicator_for_actual_secondary_costs_bkzks": "Actual Secondary Costs",
    "lock_indicator_for_actual_revenue_postings_bkzer": "Actual Revenues",
    "lock_indicator_for_commitment_update_bkzob": "Commitment Update",
    "lock_indicator_for_plan_secondary_costs_pkzks": "Plan Secondary Costs",
    "lock_indicator_for_planning_revenues_pkzer": "Plan Revenues",
    "indicator_for_allowed_allocation_methods_vmeth": "Allocation Methods",
    "indicator_for_recording_consumption_quantities_mgefl": "Record Quantity",
    "department_abtei": "Department",
    "subsequent_cost_center_nkost": "Subsequent Cost Center",
    "usage_of_the_condition_table_kvewe": "Usage",
    "application_kappl": "Application",
    "co_cca_overhead_key_koszschl": "Overhead Key",
    "country_key_land1": "Country/Region Key",
    "title_anred": "Title",
    "name1_name1": "Name",
    "name2_name2": "Name 2",
    "name3_name3": "Name 3",
    "name4_name4": "Name 4",
    "city_ort01": "City",
    "district_ort02": "District",
    "street_and_house_number_stras": "Street",
    "po_box_pfach": "PO Box",
    "postal_code_pstlz": "Postal Code",
    "po_box_postal_code_pstl2": "P.O Box Postal Code",
    "region_regio": "Region",
    "language_key_spras": "Language Key",
    "telebox_number_telbx": "Telebox Number",
    "first_telephone_number_telf1": "Telephone 1",
    "second_telephone_number_telf2": "Telephone 2",
    "fax_number_telfx": "Fax Number",
    "teletex_number_teltx": "Teletex Number",
    "telex_number_telx1": "Telex Number",
    "data_communication_line_no_datlt": "Data Line",
    "printer_destination_for_cctr_report_drnam": "Printer Destination",
    "standard_hierarchy_area_khinr": "Hierarchy Area",
    "cost_collector_key_cckey": "Cost Collector Key",
    "completion_flag_for_the_cost_center_master_record_kompl": "Complete",
    "indicator_object_is_statistical_stakz": "Statistics Indicator",
    "object_number_objnr": "Object Number",
    "function_of_cost_center_funkt": "Function",
    "alternative_function_of_cost_center_afunk": "Altern Function",
    "template_for_activity_independent_formula_planning_cpi_templ": "Acty-Indep Formplng Temp",
    "template_for_activity_dependent_formula_planning_cpd_templ": "Acty-Dependent Form.Plng Temp",
    "functional_area_func_area": "Functional Area",
    "template_activity_independent_allocation_to_cost_center_sci_templ": "Acty-Indep Alloc Temp",
    "template_activity_dependent_allocation_to_cost_center_scd_templ": "Acty-Dependent Alloc Template",
    "template_actual_statistical_key_figure_on_cost_center_ski_templ": "Templ.: Act Stat Key Figure",
    "template_act_stat_key_figure_cost_centeractivity_type_skd_templ": "Templ.: Act Stat Key Figure",
    "joint_venture_vname": "Joint Venture",
    "recovery_indicator_recid": "Recovery Indicator",
    "equity_type_etype": "Equity Type",
    "joint_venture_object_type_jv_otype": "Joint Venture Object Type",
    "jibjibe_class_jv_jibcl": "Jib/Jibe Class",
    "jibjibe_subclass_a_jv_jibsa": "Jib/Jibe Subclass a",
    "budget_carrying_cost_center_budget_carrying_cost_ctr": "Budget-Carrying Cost Center",
    "budget_availability_ctrl_prfl_avc_profile": "Budget Availability Ctrl Prfl",
    "budget_availability_control_is_active_avc_active": "Budget Availability Control Is Active",
    "fund_fund": "Fund",
    "grant_grant_id": "Grant",
    "fund_fixed_assignment_fund_fix_assigned": "Fund Fixed Assignment",
    "grant_fixed_assignment_grant_fix_assigned": "Grant Fixed Assignment",
    "functional_area_fixed_assignment_func_area_fix_assigned": "Functional Area Fixed Assignment",
    "regulatory_indicator_ferc_ind": "Regulatory Indicator",
    "general_name_ktext": "Name",
    "description_ltext": "Description",
    "search_term_for_matchcode_use_mctxt": "Cost Center Short Text",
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
  ["client_mandt", "controlling_area_kokrs", "cost_center_kostl", "valid_to_datbi", "language_spras"]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  csks.mandt AS client_mandt,
  csks.kokrs AS controlling_area_kokrs,
  csks.kostl AS cost_center_kostl,
  csks.datbi AS valid_to_datbi,
  cskt.spras AS language_spras,
  csks.datab AS valid_from_datab,
  csks.bkzkp AS lock_indicator_for_actual_primary_postings_bkzkp,
  csks.pkzkp AS lock_indicator_for_plan_primary_costs_pkzkp,
  csks.bukrs AS company_code_bukrs,
  csks.gsber AS business_area_gsber,
  csks.kosar AS cost_center_category_kosar,
  csks.verak AS person_responsible_verak,
  csks.verak_user AS user_responsible_verak_user,
  csks.waers AS currency_key_waers,
  csks.kalsm AS costing_sheet_kalsm,
  csks.txjcd AS tax_jurisdiction_txjcd,
  csks.prctr AS profit_center_prctr,
  csks.werks AS plant_werks,
  csks.logsystem AS logical_system_logsystem,
  csks.ersda AS created_on_ersda,
  csks.usnam AS entered_by_usnam,
  csks.bkzks AS lock_indicator_for_actual_secondary_costs_bkzks,
  csks.bkzer AS lock_indicator_for_actual_revenue_postings_bkzer,
  csks.bkzob AS lock_indicator_for_commitment_update_bkzob,
  csks.pkzks AS lock_indicator_for_plan_secondary_costs_pkzks,
  csks.pkzer AS lock_indicator_for_planning_revenues_pkzer,
  csks.vmeth AS indicator_for_allowed_allocation_methods_vmeth,
  csks.mgefl AS indicator_for_recording_consumption_quantities_mgefl,
  csks.abtei AS department_abtei,
  csks.nkost AS subsequent_cost_center_nkost,
  csks.kvewe AS usage_of_the_condition_table_kvewe,
  csks.kappl AS application_kappl,
  csks.koszschl AS co_cca_overhead_key_koszschl,
  csks.land1 AS country_key_land1,
  csks.anred AS title_anred,
  csks.name1 AS name1_name1,
  csks.name2 AS name2_name2,
  csks.name3 AS name3_name3,
  csks.name4 AS name4_name4,
  csks.ort01 AS city_ort01,
  csks.ort02 AS district_ort02,
  csks.stras AS street_and_house_number_stras,
  csks.pfach AS po_box_pfach,
  csks.pstlz AS postal_code_pstlz,
  csks.pstl2 AS po_box_postal_code_pstl2,
  csks.regio AS region_regio,
  csks.spras AS language_key_spras,
  csks.telbx AS telebox_number_telbx,
  csks.telf1 AS first_telephone_number_telf1,
  csks.telf2 AS second_telephone_number_telf2,
  csks.telfx AS fax_number_telfx,
  csks.teltx AS teletex_number_teltx,
  csks.telx1 AS telex_number_telx1,
  csks.datlt AS data_communication_line_no_datlt,
  csks.drnam AS printer_destination_for_cctr_report_drnam,
  csks.khinr AS standard_hierarchy_area_khinr,
  csks.cckey AS cost_collector_key_cckey,
  csks.kompl AS completion_flag_for_the_cost_center_master_record_kompl,
  csks.stakz AS indicator_object_is_statistical_stakz,
  csks.objnr AS object_number_objnr,
  csks.funkt AS function_of_cost_center_funkt,
  csks.afunk AS alternative_function_of_cost_center_afunk,
  csks.cpi_templ AS template_for_activity_independent_formula_planning_cpi_templ,
  csks.cpd_templ AS template_for_activity_dependent_formula_planning_cpd_templ,
  csks.func_area AS functional_area_func_area,
  csks.sci_templ AS template_activity_independent_allocation_to_cost_center_sci_templ,
  csks.scd_templ AS template_activity_dependent_allocation_to_cost_center_scd_templ,
  csks.ski_templ AS template_actual_statistical_key_figure_on_cost_center_ski_templ,
  csks.skd_templ AS template_act_stat_key_figure_cost_centeractivity_type_skd_templ,
  csks.vname AS joint_venture_vname,
  csks.recid AS recovery_indicator_recid,
  csks.etype AS equity_type_etype,
  csks.jv_otype AS joint_venture_object_type_jv_otype,
  csks.jv_jibcl AS jibjibe_class_jv_jibcl,
  csks.jv_jibsa AS jibjibe_subclass_a_jv_jibsa,
  csks.budget_carrying_cost_ctr AS budget_carrying_cost_center_budget_carrying_cost_ctr,
  csks.avc_profile AS budget_availability_ctrl_prfl_avc_profile,
  csks.avc_active AS budget_availability_control_is_active_avc_active,
  csks.fund AS fund_fund,
  csks.grant_id AS grant_grant_id,
  csks.fund_fix_assigned AS fund_fixed_assignment_fund_fix_assigned,
  csks.grant_fix_assigned AS grant_fixed_assignment_grant_fix_assigned,
  csks.func_area_fix_assigned AS functional_area_fixed_assignment_func_area_fix_assigned,
  csks.ferc_ind AS regulatory_indicator_ferc_ind,
  cskt.ktext AS general_name_ktext,
  cskt.ltext AS description_ltext,
  cskt.mctxt AS search_term_for_matchcode_use_mctxt,
  GREATEST(
    IFNULL(csks.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(cskt.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "csks")} AS csks
LEFT JOIN ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "cskt")} AS cskt
  ON csks.mandt = cskt.mandt
    AND csks.kokrs = cskt.kokrs
    AND csks.kostl = cskt.kostl
    AND csks.datbi = cskt.datbi
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["csks", "cskt"])
])}
`
);
