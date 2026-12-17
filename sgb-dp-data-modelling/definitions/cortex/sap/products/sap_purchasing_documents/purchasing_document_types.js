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
  "tableName": "purchasing_document_types",
  "tags": [
    "sap",
    "supply_chain",
    "sap_mm",
    "source_aligned_product",
    "masterdata",
    "monthly"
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
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Materials Management (MM) module in the Supply Chain domain and provides the configuration of purchasing document types and their descriptions from T161 and T161T. The data is captured at the granularity of Client (System), Purchasing Document Category, Purchasing Document Type, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "purch_document_category_bstyp": "Purchasing Document Category, PK",
    "purchasing_document_type_bsart": "Purchasing Document Type, PK",
    "language_key_spras": "Language Key, PK",
    "purchasing_document_type_description_batxt": "Document Type Description",
    "control_indicator_bsakz": "Control Indicator",
    "item_number_interval_pincr": "Item Number Interval",
    "number_range_int_asst_numki": "Number Range Internal Assignment",
    "number_range_ext_asst_numke": "Number Range External Assignment",
    "field_selection_key_brefn": "Field Selection Key",
    "reference_document_type_refba": "Reference Document Type",
    "stdrd_rel_order_quantity_abvor": "Standard Release Order Quantity",
    "update_group_stats_stafo": "Update Group (Statistics)",
    "subitem_interval_upinc": "Subitem Interval",
    "time_dep_conditions_stako": "Time-Dependent Conditions",
    "partnerdetermproced_pargr": "Partner Determination Procedure",
    "number_range_ale_numka": "Number Range ALE",
    "supplier_hierarchy_cat_hityp": "Supplier Hierarchy Category",
    "rel_documentation_lphis": "Release Documentation",
    "overall_release_of_requisitions_gsfrg": "Overall Release of Requisitions",
    "layout_variante": "Layout",
    "shared_lock_only_shenq": "Shared Lock Only",
    "ale_distr_contract_kzale": "Ale-Distr Contract",
    "global_perc_bid_abgebot": "Global Percentage Bid",
    "corr_misc_provis_kornr": "Correction Misc Provisions",
    "supplier_data_umlif": "Supplier Data",
    "contract_with_delivery_schedule_koett": "Contract with Delivery Schedule",
    "document_type_ar_object": "Document Type",
    "contract_allowed_as_release_order_against_contract_koako": "Contract Allowed As Release Order Against Contract",
    "quantity_sched_permitted_oicsegi": "Quantity.Schedule.Permitted",
    "precedence_f_rfq_req_oirfqreq": "Precedence F.Rfq/Req",
    "further_processing_summar_docs_wvvkz": "Further Processing Summar Docs",
    "cross_system_transit_xlokz": "Cross-System Transit",
    "activation_of_comm_plan_cp_aktive": "Activation of Comm Plan",
    "comm_plan_category_cptype": "Comm Plan Category",
    "enh_store_return_fls_rsto": "Enhanced Store Return",
    "adv_returns_active_msr_active": "Advanced Returns Active",
    "rdp_profile": "Rdp Profile",
    "srm_contract_number_range_numkc": "Srm Contract Number Range",
    "indicator_for_follow_on_docs_of_quot_qtn_fol_document_draft_autom": "Indicator for Follow on Docs of Quotation",
    "indicator_for_follow_on_docs_of_quot_qtn_fol_document_active_autom": "Indicator for Follow on Docs of Quotation",
    "indicator_for_follow_on_docs_of_quot_qtn_fol_document_manually": "Indicator for Follow on Docs of Quotation",
    "rfq_external_processing_rfq_process_type": "Rfq External Processing",
    "flexible_workflow_scnr_based_wfl": "Flexible Workflow",
    "rfq_awarding_type_rfx_processing_cd": "Rfq Awarding Type",
    "trade_compliance_itmac": "Trade Compliance",
    "fastdataentry_of_chars_is_active_sapmp_ceact": "Fastdataentry of Characteristics Is Active",
    "inheritance_is_activated_sapmp_pdact": "Inheritance Is Activated",
    "inheritance_log_sapmp_pprot": "Inheritance Log",
    "inheritance_overwrite_user_values_sapmp_puser": "Inheritance: Overwrite User Values",
    "inheritance_of_char_selection_list_sapmp_pausw": "Inheritance of Characteristic Selection List",
    "characteristic_name_sapmp_atnam": "Characteristic Name",
    "global_local_group_may_be_undone_sapmp_gauf": "Global/Local Group May Be Undone",
    "tolerance_key_tolsl": "Tolerance Key",
    "vas_active_flag_fsh_vas_act": "Value-Added Service Active Flag",
    "determination_procedure_fsh_vas_kalsm": "Determination Procedure",
    "vas_deletion_criteria_fsh_vas_del": "Value-Added Service Deletion Criteria",
    "vas_determination_date_fsh_vas_detdt": "Value-Added Service Determination Date",
    "excl_return_items_fsh_excl_return": "Exclude Return Items",
    "determination_procedure_fsh_var_kalsm": "Determination Procedure",
    "determination_procedure_fsh_dpr_detpro": "Determination Procedure",
    "generic_material_creation_fsh_po_idoc": "Generic Material Creation",
    "vas_quantity_correlation_fsh_vas_corr": "Value-Added Service Quantity Correlation",
    "auto_distribution_fsh_auto_dc": "Auto Distribution",
    "variants_optional_fsh_vm_act": "Variants Optional",
    "contract_consumption_by_po_items_rfm_contract_cons": "Contract Consumption by PO Items",
    "contract_determination_for_po_items_rfm_contract_detr": "Contract Determination for PO Items",
    "use_reference_characteristics_mill_omkz": "Use Reference Characteristics",
    "allow_blank_segment_in_purchase_contract_sgt_cont_seg_ignore": "Allow Blank Segment in Purchase Contract",
    "enable_dateline_wrf_enable_dateline": "Enable Dateline",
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
    "purch_document_category_bstyp",
    "purchasing_document_type_bsart",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t161.mandt AS client_mandt,
  t161.bstyp AS purch_document_category_bstyp,
  t161.bsart AS purchasing_document_type_bsart,
  t161t.spras AS language_key_spras,
  t161t.batxt AS purchasing_document_type_description_batxt,
  t161.bsakz AS control_indicator_bsakz,
  t161.pincr AS item_number_interval_pincr,
  t161.numki AS number_range_int_asst_numki,
  t161.numke AS number_range_ext_asst_numke,
  t161.brefn AS field_selection_key_brefn,
  t161.refba AS reference_document_type_refba,
  t161.abvor AS stdrd_rel_order_quantity_abvor,
  t161.stafo AS update_group_stats_stafo,
  t161.upinc AS subitem_interval_upinc,
  t161.stako AS time_dep_conditions_stako,
  t161.pargr AS partnerdetermproced_pargr,
  t161.numka AS number_range_ale_numka,
  t161.hityp AS supplier_hierarchy_cat_hityp,
  t161.lphis AS rel_documentation_lphis,
  t161.gsfrg AS overall_release_of_requisitions_gsfrg,
  t161.variante AS layout_variante,
  t161.shenq AS shared_lock_only_shenq,
  t161.kzale AS ale_distr_contract_kzale,
  t161.abgebot AS global_perc_bid_abgebot,
  t161.kornr AS corr_misc_provis_kornr,
  t161.umlif AS supplier_data_umlif,
  t161.koett AS contract_with_delivery_schedule_koett,
  t161.ar_object AS document_type_ar_object,
  t161.koako AS contract_allowed_as_release_order_against_contract_koako,
  t161.oicsegi AS quantity_sched_permitted_oicsegi,
  t161.oirfqreq AS precedence_f_rfq_req_oirfqreq,
  t161.wvvkz AS further_processing_summar_docs_wvvkz,
  t161.xlokz AS cross_system_transit_xlokz,
  t161.cp_aktive AS activation_of_comm_plan_cp_aktive,
  t161.cptype AS comm_plan_category_cptype,
  t161.fls_rsto AS enh_store_return_fls_rsto,
  t161.msr_active AS adv_returns_active_msr_active,
  t161.rdp_profile AS rdp_profile,
  t161.numkc AS srm_contract_number_range_numkc,
  t161.qtn_fol_doc_draft_autom AS indicator_for_follow_on_docs_of_quot_qtn_fol_document_draft_autom,
  t161.qtn_fol_doc_active_autom AS indicator_for_follow_on_docs_of_quot_qtn_fol_document_active_autom,
  t161.qtn_fol_doc_manually AS indicator_for_follow_on_docs_of_quot_qtn_fol_document_manually,
  t161.rfq_process_type AS rfq_external_processing_rfq_process_type,
  t161.scnr_based_wfl AS flexible_workflow_scnr_based_wfl,
  t161.rfx_processing_cd AS rfq_awarding_type_rfx_processing_cd,
  t161.itmac AS trade_compliance_itmac,
  t161.sapmp_ceact AS fastdataentry_of_chars_is_active_sapmp_ceact,
  t161.sapmp_pdact AS inheritance_is_activated_sapmp_pdact,
  t161.sapmp_pprot AS inheritance_log_sapmp_pprot,
  t161.sapmp_puser AS inheritance_overwrite_user_values_sapmp_puser,
  t161.sapmp_pausw AS inheritance_of_char_selection_list_sapmp_pausw,
  t161.sapmp_atnam AS characteristic_name_sapmp_atnam,
  t161.sapmp_gauf AS global_local_group_may_be_undone_sapmp_gauf,
  t161.tolsl AS tolerance_key_tolsl,
  t161.fsh_vas_act AS vas_active_flag_fsh_vas_act,
  t161.fsh_vas_kalsm AS determination_procedure_fsh_vas_kalsm,
  t161.fsh_vas_del AS vas_deletion_criteria_fsh_vas_del,
  t161.fsh_vas_detdt AS vas_determination_date_fsh_vas_detdt,
  t161.fsh_excl_return AS excl_return_items_fsh_excl_return,
  t161.fsh_var_kalsm AS determination_procedure_fsh_var_kalsm,
  t161.fsh_dpr_detpro AS determination_procedure_fsh_dpr_detpro,
  t161.fsh_po_idoc AS generic_material_creation_fsh_po_idoc,
  t161.fsh_vas_corr AS vas_quantity_correlation_fsh_vas_corr,
  t161.fsh_auto_dc AS auto_distribution_fsh_auto_dc,
  t161.fsh_vm_act AS variants_optional_fsh_vm_act,
  t161.rfm_contract_cons AS contract_consumption_by_po_items_rfm_contract_cons,
  t161.rfm_contract_detr AS contract_determination_for_po_items_rfm_contract_detr,
  t161.mill_omkz AS use_reference_characteristics_mill_omkz,
  t161.sgt_cont_seg_ignore AS allow_blank_segment_in_purchase_contract_sgt_cont_seg_ignore,
  t161.wrf_enable_dateline AS enable_dateline_wrf_enable_dateline,
  GREATEST(
    IFNULL(t161.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t161t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t161")} AS t161
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t161t")} AS t161t
  ON
    t161.mandt = t161t.mandt
    AND t161.bstyp = t161t.bstyp
    AND t161.bsart = t161t.bsart
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t161", "t161t"])
])}
`
);
