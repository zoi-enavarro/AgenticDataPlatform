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
  "moduleId": "sap_sales_documents"
};
const tableConfig = {
  "tableName": "sales_document_header_statuses",
  "tags": [
    "sap",
    "sales",
    "sap_sd",
    "source_aligned_product",
    "transactional",
    "hourly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "sales_documents",
      "namespaced_module_type": "cortex_sap_products_sales_documents",
      "module_id": "sap_sales_documents",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides processing, delivery, and billing statuses of sales document headers from SAP VBUK (ECC) or VBAK (S4). The data is captured at the granularity of Client (System) and Sales Document, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "sales_document_vbeln": "Sales Document Number, PK, PK",
    "reference_document_header_status_rfstk": "Reference Document Header Status",
    "overall_reference_status_all_items_rfgsk": "Overall Reference Status of All Items",
    "confirmation_status_bestk": "Confirmation Status",
    "delivery_status_lfstk": "Delivery Status",
    "overall_delivery_status_lfgsk": "Overall Delivery Status of All Items",
    "total_goods_movement_status_wbstk": "Total Goods Movement Status",
    "order_related_billing_status_all_items_fksak": "Order-Related Billing Status of All Items",
    "rejections_status_abstk": "Rejection Status",
    "overall_processing_status_gbstk": "Overall Processing Status",
    "incompletion_status_all_items_uvals": "Incompletion Status of All Items",
    "delivery_incompletion_status_all_items_uvvls": "Delivery Incompletion Status of All Items",
    "billing_incompletion_status_all_items_uvfas": "Billing Incompletion Status of All Items",
    "incompletion_status_header_uvall": "Incompletion Status of Header",
    "delivery_incompletion_status_header_uvvlk": "Delivery Incompletion Status of Header",
    "billing_incompletion_status_header_uvfak": "Billing Incompletion Status of Header",
    "pricing_incompletion_status_all_items_uvprs": "Pricing Incompletion Status of All Items",
    "document_category_vbtyp": "Document Category",
    "changed_on_aedat": "Changed on",
    "customer_reserves1_header_status_uvk01": "Customer Reserves 1 Header Status",
    "customer_reserves2_header_status_uvk02": "Customer Reserves 2 Header Status",
    "customer_reserves3_header_status_uvk03": "Customer Reserves 3 Header Status",
    "customer_reserves4_header_status_uvk04": "Customer Reserves 4 Header Status",
    "customer_reserves5_header_status_uvk05": "Customer Reserves 5 Header Status",
    "customer_reserves1_sum_of_all_items_uvs01": "Customer Reserves 1 Sum of All Items",
    "customer_reserves2_sum_of_all_items_uvs02": "Customer Reserves 2 Sum of All Items",
    "customer_reserves3_sum_of_all_items_uvs03": "Customer Reserves 3 Sum of All Items",
    "customer_reserves4_sum_of_all_items_uvs04": "Customer Reserves 4 Sum of All Items",
    "customer_reserves5_sum_of_all_items_uvs05": "Customer Reserves 5 Sum of All Items",
    "status_of_credit_check_against_maximum_document_value_cmpsc": "Status of Credit Check Against Maximum Document Value",
    "status_of_credit_check_against_terms_of_payment_cmpsd": "Status of Credit Check Against Terms of Payment",
    "status_of_credit_check_against_financial_document_cmpsi": "Status of Credit Check Against Financial Document",
    "status_of_credit_check_against_export_credit_insurance_cmpsj": "Status of Credit Check Against Export Credit Insurance",
    "status_of_credit_check_against_payment_card_authorization_cmpsk": "Status of Credit Check Against Payment Card Authorization",
    "overall_status_of_credit_checks_cmgst": "Overall Status of Credit Checks",
    "transportation_planning_status_header_trsta": "Transportation Planning Status Header",
    "confirmation_status_for_ale_costa": "Confirmation Status for ALE",
    "delay_status_dcstk": "Delay Status",
    "billing_block_status_fsstk": "Billing Block Status",
    "overall_delivery_block_status_all_items_lsstk": "Overall Delivery Block Status for All Items",
    "overall_block_status_header_spstg": "Overall Block Status Header",
    "status_funds_management_fmstk": "Status Funds Management",
    "manual_completion_of_contract_manek": "Manual Completion of Contract",
    "status_of_credit_check_sap_credit_management_cmps_cm": "Status of Credit Check Sap Credit Management",
    "status_of_technical_error_sap_credit_management_cmps_te": "Status of Technical Error Sap Credit Management",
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
    "sales_document_vbeln"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  vbak.mandt AS client_mandt,
  vbak.vbeln AS sales_document_vbeln,
  vbak.rfstk AS reference_document_header_status_rfstk,
  vbak.rfgsk AS overall_reference_status_all_items_rfgsk,
  vbak.bestk AS confirmation_status_bestk,
  vbak.lfstk AS delivery_status_lfstk,
  vbak.lfgsk AS overall_delivery_status_lfgsk,
  vbak.wbstk AS total_goods_movement_status_wbstk,
  vbak.fksak AS order_related_billing_status_all_items_fksak,
  vbak.abstk AS rejections_status_abstk,
  vbak.gbstk AS overall_processing_status_gbstk,
  vbak.uvals AS incompletion_status_all_items_uvals,
  vbak.uvvls AS delivery_incompletion_status_all_items_uvvls,
  vbak.uvfas AS billing_incompletion_status_all_items_uvfas,
  vbak.uvall AS incompletion_status_header_uvall,
  vbak.uvvlk AS delivery_incompletion_status_header_uvvlk,
  vbak.uvfak AS billing_incompletion_status_header_uvfak,
  vbak.uvprs AS pricing_incompletion_status_all_items_uvprs,
  vbak.vbtyp AS document_category_vbtyp,
  vbak.aedat AS changed_on_aedat,
  vbak.uvk01 AS customer_reserves1_header_status_uvk01,
  vbak.uvk02 AS customer_reserves2_header_status_uvk02,
  vbak.uvk03 AS customer_reserves3_header_status_uvk03,
  vbak.uvk04 AS customer_reserves4_header_status_uvk04,
  vbak.uvk05 AS customer_reserves5_header_status_uvk05,
  vbak.uvs01 AS customer_reserves1_sum_of_all_items_uvs01,
  vbak.uvs02 AS customer_reserves2_sum_of_all_items_uvs02,
  vbak.uvs03 AS customer_reserves3_sum_of_all_items_uvs03,
  vbak.uvs04 AS customer_reserves4_sum_of_all_items_uvs04,
  vbak.uvs05 AS customer_reserves5_sum_of_all_items_uvs05,
  vbak.cmpsc AS status_of_credit_check_against_maximum_document_value_cmpsc,
  vbak.cmpsd AS status_of_credit_check_against_terms_of_payment_cmpsd,
  vbak.cmpsi AS status_of_credit_check_against_financial_document_cmpsi,
  vbak.cmpsj AS status_of_credit_check_against_export_credit_insurance_cmpsj,
  vbak.cmpsk AS status_of_credit_check_against_payment_card_authorization_cmpsk,
  vbak.cmgst AS overall_status_of_credit_checks_cmgst,
  vbak.trsta AS transportation_planning_status_header_trsta,
  vbak.costa AS confirmation_status_for_ale_costa,
  vbak.dcstk AS delay_status_dcstk,
  vbak.fsstk AS billing_block_status_fsstk,
  vbak.lsstk AS overall_delivery_block_status_all_items_lsstk,
  vbak.spstg AS overall_block_status_header_spstg,
  vbak.fmstk AS status_funds_management_fmstk,
  vbak.manek AS manual_completion_of_contract_manek,
  vbak.cmps_cm AS status_of_credit_check_sap_credit_management_cmps_cm,
  vbak.cmps_te AS status_of_technical_error_sap_credit_management_cmps_te,
  IFNULL(
    vbak.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "vbak")} AS vbak
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["vbak"])
])}
`,
);
