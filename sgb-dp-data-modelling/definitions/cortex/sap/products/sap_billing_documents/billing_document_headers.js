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
  "moduleId": "sap_billing_documents"
};
const tableConfig = {
  "tableName": "billing_document_headers",
  "tags": [
    "sap",
    "sales",
    "sap_sd",
    "source_aligned_product",
    "transactional",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "billing_documents",
      "namespaced_module_type": "cortex_sap_products_billing_documents",
      "module_id": "sap_billing_documents",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "transactional"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides billing document header-level transaction metadata from SAP VBRK (e.g., company code, billing type, net value, tax amount, and billing dates), enriched with calendar date dimensions to support revenue recognition forecasting and margin analysis. The data is captured at the granularity of Client (System) and Billing Document, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "billing_document_vbeln": "Billing Document, PK",
    "billing_type_fkart": "Billing Type",
    "billing_category_fktyp": "Billing Category",
    "sd_document_categ_vbtyp": "SD Document Categ",
    "document_currency_waerk": "Document Currency",
    "sales_organization_vkorg": "Sales Organization",
    "distribution_channel_vtweg": "Distribution Channel",
    "pricing_procedure_kalsm": "Pricing Procedure",
    "doc_condition_no_knumv": "Document Condition Number",
    "shipping_conditions_vsbed": "Shipping Conditions",
    "billing_date_fkdat": "Billing Date",
    "document_number_belnr": "Document Number",
    "fiscal_year_gjahr": "Fiscal Year",
    "posting_period_poper": "Posting Period",
    "price_group_konda": "Price Group",
    "customer_group_kdgrp": "Customer Group",
    "sales_district_bzirk": "Sales District",
    "price_list_pltyp": "Price List",
    "incoterms_inco1": "Incoterms",
    "incoterms_part_2_inco2": "Incoterms (Part 2)",
    "export_expkz": "Export",
    "posting_status_rfbsk": "Posting Status",
    "man_invoice_mainten_mrnkz": "Man.Invoice Mainten",
    "exchange_rate_accntg_kurrf": "Exchange Rate-Accntg",
    "set_exchange_rate_cpkur": "Set Exchange Rate",
    "addit_value_days_valtg": "Addit.Value Days",
    "fixed_value_date_valdt": "Fixed Value Date",
    "terms_of_payment_zterm": "Terms of Payment",
    "payment_method_zlsch": "Payment Method",
    "acct_assmt_grp_cust_ktgrd": "Account Assmt Grp Cust",
    "destination_country_land1": "Destination Country",
    "region_regio": "Region",
    "county_code_counc": "County Code",
    "city_code_cityc": "City Code",
    "company_code_bukrs": "Company Code",
    "taxclass1_cust_taxk1": "Taxclass1-Cust",
    "taxclass2_cust_taxk2": "Taxclass2-Cust",
    "taxclass3_cust_taxk3": "Taxclass3-Cust",
    "taxclass4_cust_taxk4": "Taxclass4-Cust",
    "taxclass5_cust_taxk5": "Taxclass5-Cust",
    "taxclass6_cust_taxk6": "Taxclass6-Cust",
    "taxclass7_cust_taxk7": "Taxclass7-Cust",
    "taxclass8_cust_taxk8": "Taxclass8-Cust",
    "taxclass9_cust_taxk9": "Taxclass9-Cust",
    "net_value_netwr": "Net Value",
    "combination_criteria_zukri": "Combination Criteria",
    "created_by_ernam": "Created by",
    "time_erzet": "Time",
    "created_on_erdat": "Created on",
    "update_group_stats_stafo": "Update Group (Statistics)",
    "payer_kunrg": "Payer",
    "sold_to_party_kunag": "Sold-To Party",
    "dunning_area_maber": "Dunning Area",
    "statistics_currency_stwae": "Statistics Currency",
    "number_of_foreign_trade_data_exnum": "Number of Foreign Trade Data",
    "vat_registration_no_stceg": "VAT Registration Number",
    "changed_on_aedat": "Changed on",
    "cancelled_bill_doc_sfakn": "Cancelled/Reversed Reference Billing Document Number",
    "agreement_knuma": "Agreement",
    "invoice_list_type_fkart_rl": "Invoice List Type",
    "billing_date_fkdat_rl": "Billing Date",
    "exchange_rate_type_kurst": "Exchange Rate Type",
    "dunning_key_mschl": "Dunning Key",
    "dunning_block_mansp": "Dunning Block",
    "division_spart": "Division",
    "credit_control_area_kkber": "Credit Control Area",
    "credit_account_knkli": "Credit Account",
    "currency_cmwae": "Currency",
    "cred_data_exch_rate_cmkuf": "Cred.Data Exchange.Rate",
    "hierarchytypepricing_hityp_pr": "Hierarchytypepricing",
    "po_number_bstnk_vf": "PO Number",
    "trading_partner_vbund": "Trading Partner",
    "accrual_billing_type_fkart_ab": "Accrual Billing Type",
    "application_kappl": "Application",
    "tax_depart_country_landtx": "Tax Depart Country",
    "origin_sls_tax_no_stceg_h": "Origin Sls.Tax Number",
    "country_sls_tax_no_stceg_l": "Country Sls.Tax Number",
    "reference_xblnr": "Reference",
    "assignment_zuonr": "Assignment",
    "tax_amount_mwsbk": "Tax Amount",
    "logical_system_logsys": "Logical System",
    "cancelled_fksto": "Cancelled/Reversed Billing Document Indicator",
    "eu_triangular_deal_xegdr": "Eu Triangular Deal",
    "paym_card_plan_no_rplnr": "Paym.Card Plan Number",
    "financial_doc_no_lcnum": "Financial Document Number",
    "tax_type_j_1afitp": "Tax Type",
    "translation_date_kurrf_dat": "Translation Date",
    "lett_of_credit_crcy_akwae": "Lett.-Of-Credit Currency",
    "ex_rate_lettofcredit_akkur": "Ex.Rate-Lettofcredit",
    "payment_reference_kidno": "Payment Reference",
    "part_bank_type_bvtyp": "Partner Business Areank Type",
    "number_of_pages_numpg": "Number of Pages",
    "business_place_bupla": "Business Place",
    "contract_account_vkont": "Contract Account",
    "add_fin_acc_status_fkk_docstat": "Add Fin Accountstatus",
    "nrzas_nrzas": "Secondary Legal Document Number Or Country-Specific Tax Identifier (12 Characteristics Max)",
    "ewm_billing_indicator_spe_billing_ind": "Ewm Billing Indicator",
    "contract_vtref": "Contract",
    "source_system_fk_source_sys": "Source System",
    "crm_billing_categ_fktyp_crm": "Crm Billing Categ",
    "reversal_reason_stgrd": "Reversal Reason",
    "branch_code_j_1tpbupl": "Branch Code",
    "incoterms_version_incov": "Incoterms Version",
    "incoterms_location_1_inco2_l": "Incoterms Location 1",
    "incoterms_location_2_inco3_l": "Incoterms Location 2",
    "country_specific_reference_1_glo_log_ref1_hd": "Country Specific Reference 1",
    "dpc_relevant_dpc_rel": "Dpc Relevant",
    "mandate_reference_mndid": "Mandate Reference",
    "payment_type_pay_type": "Payment Type",
    "sepa_relevant_sepon": "Sepa-Relevant",
    "sepa_relevant_mndvg": "Sepa-Relevant",
    "payment_method_sppaym": "Payment Method",
    "sales_order_sppord": "Sales Order",
    "year_of_creation_date_erdat": "Year of Creation Date",
    "month_of_creation_date_erdat": "Month of Creation Date",
    "quarter_of_creation_date_erdat": "Quarter of Creation Date",
    "week_of_creation_date_erdat": "Week of Creation Date",
    "year_of_billing_date_fkdat": "Year of Billing Date",
    "month_of_billing_date_fkdat": "Month of Billing Date",
    "quarter_of_billing_date_fkdat": "Quarter of Billing Date",
    "week_of_billing_date_fkdat": "Week of Billing Date",
    "year_of_changed_on_aedat": "Year of Last Change Date",
    "month_of_changed_on_aedat": "Month of Last Change Date",
    "quarter_of_changed_on_aedat": "Quarter of Last Change Date",
    "week_of_changed_on_aedat": "Week of Last Change Date",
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
    "billing_document_vbeln"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
WITH 
  date_dimension AS (
    ${date.getDateDimension()}
  ),
  currency_decimal AS (
    ${currency.currencyDecimalShift(ctx.ref(moduleConfig.sources.sapModule.datasetId, "tcurx"))}
  )
SELECT
  vbrk.mandt AS client_mandt,
  vbrk.vbeln AS billing_document_vbeln,
  vbrk.fkart AS billing_type_fkart,
  vbrk.fktyp AS billing_category_fktyp,
  vbrk.vbtyp AS sd_document_categ_vbtyp,
  vbrk.waerk AS document_currency_waerk,
  vbrk.vkorg AS sales_organization_vkorg,
  vbrk.vtweg AS distribution_channel_vtweg,
  vbrk.kalsm AS pricing_procedure_kalsm,
  vbrk.knumv AS doc_condition_no_knumv,
  vbrk.vsbed AS shipping_conditions_vsbed,
  vbrk.fkdat AS billing_date_fkdat,
  vbrk.belnr AS document_number_belnr,
  vbrk.gjahr AS fiscal_year_gjahr,
  vbrk.poper AS posting_period_poper,
  vbrk.konda AS price_group_konda,
  vbrk.kdgrp AS customer_group_kdgrp,
  vbrk.bzirk AS sales_district_bzirk,
  vbrk.pltyp AS price_list_pltyp,
  vbrk.inco1 AS incoterms_inco1,
  vbrk.inco2 AS incoterms_part_2_inco2,
  vbrk.expkz AS export_expkz,
  vbrk.rfbsk AS posting_status_rfbsk,
  vbrk.mrnkz AS man_invoice_mainten_mrnkz,
  vbrk.kurrf AS exchange_rate_accntg_kurrf,
  vbrk.cpkur AS set_exchange_rate_cpkur,
  vbrk.valtg AS addit_value_days_valtg,
  vbrk.valdt AS fixed_value_date_valdt,
  vbrk.zterm AS terms_of_payment_zterm,
  vbrk.zlsch AS payment_method_zlsch,
  vbrk.ktgrd AS acct_assmt_grp_cust_ktgrd,
  vbrk.land1 AS destination_country_land1,
  vbrk.regio AS region_regio,
  vbrk.counc AS county_code_counc,
  vbrk.cityc AS city_code_cityc,
  vbrk.bukrs AS company_code_bukrs,
  vbrk.taxk1 AS taxclass1_cust_taxk1,
  vbrk.taxk2 AS taxclass2_cust_taxk2,
  vbrk.taxk3 AS taxclass3_cust_taxk3,
  vbrk.taxk4 AS taxclass4_cust_taxk4,
  vbrk.taxk5 AS taxclass5_cust_taxk5,
  vbrk.taxk6 AS taxclass6_cust_taxk6,
  vbrk.taxk7 AS taxclass7_cust_taxk7,
  vbrk.taxk8 AS taxclass8_cust_taxk8,
  vbrk.taxk9 AS taxclass9_cust_taxk9,
  ${currency.amountWithDecimalShift("vbrk.netwr", "currency_decimal")} AS net_value_netwr,
  vbrk.zukri AS combination_criteria_zukri,
  vbrk.ernam AS created_by_ernam,
  vbrk.erzet AS time_erzet,
  vbrk.erdat AS created_on_erdat,
  vbrk.stafo AS update_group_stats_stafo,
  vbrk.kunrg AS payer_kunrg,
  vbrk.kunag AS sold_to_party_kunag,
  vbrk.maber AS dunning_area_maber,
  vbrk.stwae AS statistics_currency_stwae,
  vbrk.exnum AS number_of_foreign_trade_data_exnum,
  vbrk.stceg AS vat_registration_no_stceg,
  vbrk.aedat AS changed_on_aedat,
  vbrk.sfakn AS cancelled_bill_doc_sfakn,
  vbrk.knuma AS agreement_knuma,
  vbrk.fkart_rl AS invoice_list_type_fkart_rl,
  vbrk.fkdat_rl AS billing_date_fkdat_rl,
  vbrk.kurst AS exchange_rate_type_kurst,
  vbrk.mschl AS dunning_key_mschl,
  vbrk.mansp AS dunning_block_mansp,
  vbrk.spart AS division_spart,
  vbrk.kkber AS credit_control_area_kkber,
  vbrk.knkli AS credit_account_knkli,
  vbrk.cmwae AS currency_cmwae,
  vbrk.cmkuf AS cred_data_exch_rate_cmkuf,
  vbrk.hityp_pr AS hierarchytypepricing_hityp_pr,
  vbrk.bstnk_vf AS po_number_bstnk_vf,
  vbrk.vbund AS trading_partner_vbund,
  vbrk.fkart_ab AS accrual_billing_type_fkart_ab,
  vbrk.kappl AS application_kappl,
  vbrk.landtx AS tax_depart_country_landtx,
  vbrk.stceg_h AS origin_sls_tax_no_stceg_h,
  vbrk.stceg_l AS country_sls_tax_no_stceg_l,
  vbrk.xblnr AS reference_xblnr,
  vbrk.zuonr AS assignment_zuonr,
  ${currency.amountWithDecimalShift("vbrk.mwsbk", "currency_decimal")} AS tax_amount_mwsbk,
  vbrk.logsys AS logical_system_logsys,
  vbrk.fksto AS cancelled_fksto,
  vbrk.xegdr AS eu_triangular_deal_xegdr,
  vbrk.rplnr AS paym_card_plan_no_rplnr,
  vbrk.lcnum AS financial_doc_no_lcnum,
  vbrk.j_1afitp AS tax_type_j_1afitp,
  vbrk.kurrf_dat AS translation_date_kurrf_dat,
  vbrk.akwae AS lett_of_credit_crcy_akwae,
  vbrk.akkur AS ex_rate_lettofcredit_akkur,
  vbrk.kidno AS payment_reference_kidno,
  vbrk.bvtyp AS part_bank_type_bvtyp,
  vbrk.numpg AS number_of_pages_numpg,
  vbrk.bupla AS business_place_bupla,
  vbrk.vkont AS contract_account_vkont,
  vbrk.fkk_docstat AS add_fin_acc_status_fkk_docstat,
  vbrk.nrzas AS nrzas_nrzas,
  vbrk.spe_billing_ind AS ewm_billing_indicator_spe_billing_ind,
  vbrk.vtref AS contract_vtref,
  vbrk.fk_source_sys AS source_system_fk_source_sys,
  vbrk.fktyp_crm AS crm_billing_categ_fktyp_crm,
  vbrk.stgrd AS reversal_reason_stgrd,
  vbrk.j_1tpbupl AS branch_code_j_1tpbupl,
  vbrk.incov AS incoterms_version_incov,
  vbrk.inco2_l AS incoterms_location_1_inco2_l,
  vbrk.inco3_l AS incoterms_location_2_inco3_l,
  vbrk.glo_log_ref1_hd AS country_specific_reference_1_glo_log_ref1_hd,
  vbrk.dpc_rel AS dpc_relevant_dpc_rel,
  vbrk.mndid AS mandate_reference_mndid,
  vbrk.pay_type AS payment_type_pay_type,
  vbrk.sepon AS sepa_relevant_sepon,
  vbrk.mndvg AS sepa_relevant_mndvg,
  vbrk.sppaym AS payment_method_sppaym,
  vbrk.sppord AS sales_order_sppord,
  dimensional_date_erdat.cal_year AS year_of_creation_date_erdat,
  dimensional_date_erdat.cal_month AS month_of_creation_date_erdat,
  dimensional_date_erdat.cal_quarter AS quarter_of_creation_date_erdat,
  dimensional_date_erdat.cal_week AS week_of_creation_date_erdat,
  dimensional_date_fkdat.cal_year AS year_of_billing_date_fkdat,
  dimensional_date_fkdat.cal_month AS month_of_billing_date_fkdat,
  dimensional_date_fkdat.cal_quarter AS quarter_of_billing_date_fkdat,
  dimensional_date_fkdat.cal_week AS week_of_billing_date_fkdat,
  dimensional_date_aedat.cal_year AS year_of_changed_on_aedat,
  dimensional_date_aedat.cal_month AS month_of_changed_on_aedat,
  dimensional_date_aedat.cal_quarter AS quarter_of_changed_on_aedat,
  dimensional_date_aedat.cal_week AS week_of_changed_on_aedat,
  IFNULL(
    vbrk.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "vbrk")} AS vbrk
LEFT JOIN currency_decimal
  ON vbrk.waerk = currency_decimal.currkey
LEFT JOIN date_dimension AS dimensional_date_erdat
  ON vbrk.erdat = dimensional_date_erdat.date
LEFT JOIN date_dimension AS dimensional_date_fkdat
  ON vbrk.fkdat = dimensional_date_fkdat.date
LEFT JOIN date_dimension AS dimensional_date_aedat
  ON vbrk.aedat = dimensional_date_aedat.date
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["vbrk"])
])}
`,
);
