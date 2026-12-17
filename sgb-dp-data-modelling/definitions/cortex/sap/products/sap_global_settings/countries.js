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
  "moduleId": "sap_global_settings"
};
const tableConfig = {
  "tableName": "countries",
  "tags": [
    "sap",
    "cross_domain",
    "sap_fi",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "consumption_product",
      "module_type": "global_settings",
      "namespaced_module_type": "cortex_sap_products_global_settings",
      "module_id": "sap_global_settings",
      "line_of_business": "cross_domain",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM), Controlling (CO), Production Planning (PP), Project System (PS) module in the Cross-Functional domain and provides country-specific master records from SAP T005 and T005T containing localized names, formatting standards, regional settings, and international code mappings to enable international trading analytics. The data is captured at the granularity of Client (System), Country Key, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant)",
    "country_key_land1": "Country Key, PK",
    "country_name_landx": "Country Name",
    "language_spras": "Language, PK",
    "nationality_natio": "Nationality",
    "country_name_max50_landx50": "Country Name (Long)",
    "nationality_max50_natio50": "Nationality (Long)",
    "super_region_text_prq_spregt": "Super Region Text",
    "vehicle_country_key_landk": "Vehicle Country Key",
    "postal_code_length_lnplz": "Postal Code Length",
    "postal_code_check_rule_prplz": "Postal Code Check Rule",
    "address_routine_addrs": "Address Routine",
    "street_postal_code_required_xplzs": "Street Postal Code Required",
    "po_box_postal_code_required_xplpf": "PO Box Postal Code Required",
    "country_language_spras": "Country Language",
    "country_version_flag_xland": "Country Version Flag",
    "print_country_name_flag_xaddr": "Print Country Name Flag",
    "name_format_nmfmt": "Name Format",
    "city_file_check_xregs": "City File Check",
    "street_specific_postal_code_xplst": "Street Specific Postal Code",
    "country_iso_code_intca": "Country Iso Code",
    "iso_country_code_3char_intca3": "Iso Country Code 3 Characteristic",
    "iso_country_code_num3_intcn3": "Iso Country Code Numeric 3 Characteristic",
    "eu_member_xegld": "Eu Member",
    "discount_base_net_xskfn": "Discount Base Net",
    "tax_base_net_xmwsn": "Tax Base Net",
    "bank_account_length_lnbkn": "Bank Account Length",
    "bank_account_check_rule_prbkn": "Bank Account Check Rule",
    "bank_number_length_lnblz": "Bank Number Length",
    "bank_number_check_rule_prblz": "Bank Number Check Rule",
    "post_office_bank_account_length_lnpsk": "Post Office Bank Account Length",
    "post_office_bank_check_rule_prpsk": "Post Office Bank Check Rule",
    "use_bank_check_module_xprbk": "Use Bank Check Module",
    "bank_key_bnkey": "Bank Key",
    "bank_key_length_lnbks": "Bank Key Length",
    "bank_key_check_rule_prbks": "Bank Key Check Rule",
    "use_tax_check_module_xprso": "Use Tax Check Module",
    "vat_registration_check_rule_pruin": "VAT Registration Check Rule",
    "vat_registration_length_uinln": "VAT Registration Length",
    "tax_number_1_length_lnst1": "Tax Number 1 Length",
    "tax_number_1_check_rule_prst1": "Tax Number 1 Check Rule",
    "tax_number_2_length_lnst2": "Tax Number 2 Length",
    "tax_number_2_check_rule_prst2": "Tax Number 2 Check Rule",
    "tax_number_3_length_lnst3": "Tax Number 3 Length",
    "tax_number_3_check_rule_prst3": "Tax Number 3 Check Rule",
    "tax_number_4_length_lnst4": "Tax Number 4 Length",
    "tax_number_4_check_rule_prst4": "Tax Number 4 Check Rule",
    "tax_number_5_length_lnst5": "Tax Number 5 Length",
    "tax_number_5_check_rule_prst5": "Tax Number 5 Check Rule",
    "duevo_nationality_landd": "Duevo Nationality",
    "procedure_pricing_kalsm": "Procedure (Pricing)",
    "alternative_country_key_landa": "Alternative Country Key",
    "bill_of_exchange_period_wechf": "Bill of Exchange Period",
    "short_name_foreign_trade_lkvrz": "Short Name for Foreign Trade",
    "intrastat_code_intcn": "Intrastat Code",
    "decimal_point_format_xdezp": "Decimal Point Format",
    "date_format_datfm": "Date Format",
    "index_based_currency_curin": "Index Based Currency",
    "hard_currency_curha": "Hard Currency",
    "country_currency_waers": "Country Currency",
    "exchange_rate_type_kurst": "Exchange Rate Type",
    "chart_of_depreciation_afapl": "Chart of Depreciation",
    "max_low_value_asset_amount_gwgwrt": "Max Low Value Asset Amount",
    "net_book_value_changeover_umrwrt": "Net Book Value for Changeover",
    "post_net_book_value_flag_kzrbwb": "Post Net Book Value Flag",
    "transfer_down_payments_flag_xanzum": "Transfer Down Payments Flag",
    "withholding_tax_concepts_ctnconcept": "Withholding Tax Concepts",
    "taxes_individual_service_level_kzsrv": "Taxes At Individual Service Level",
    "display_capital_goods_flag_xxinve": "Display Capital Goods Flag",
    "super_region_per_country_sureg": "Super Region Per Country",
    "source_last_updated_at": "Source Last Updated At",
    "bq_loaded_at": "Bigquery Loaded At"
  }
};

const moduleConfig = config.product[moduleContext.moduleId];
const materializationType = tableConfig.materializationType || "view";
const incremental = require("includes/incremental.js");
const publish_config = require("includes/publish_config.js");
const sql_helper = require("includes/sql_helper.js");

const publishConfig = publish_config.getPublishConfig(
  materializationType,
  tableConfig,
  moduleConfig,
  [
    "country_key_land1",
    "language_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  t005.mandt AS client_mandt,
  t005.land1 AS country_key_land1,
  t005t.landx AS country_name_landx,
  t005t.spras AS language_spras,
  t005t.natio AS nationality_natio,
  t005t.landx50 AS country_name_max50_landx50,
  t005t.natio50 AS nationality_max50_natio50,
  t005t.prq_spregt AS super_region_text_prq_spregt,
  t005.landk AS vehicle_country_key_landk,
  t005.lnplz AS postal_code_length_lnplz,
  t005.prplz AS postal_code_check_rule_prplz,
  t005.addrs AS address_routine_addrs,
  t005.xplzs AS street_postal_code_required_xplzs,
  t005.xplpf AS po_box_postal_code_required_xplpf,
  t005.spras AS country_language_spras,
  t005.xland AS country_version_flag_xland,
  t005.xaddr AS print_country_name_flag_xaddr,
  t005.nmfmt AS name_format_nmfmt,
  t005.xregs AS city_file_check_xregs,
  t005.xplst AS street_specific_postal_code_xplst,
  t005.intca AS country_iso_code_intca,
  t005.intca3 AS iso_country_code_3char_intca3,
  t005.intcn3 AS iso_country_code_num3_intcn3,
  t005.xegld AS eu_member_xegld,
  t005.xskfn AS discount_base_net_xskfn,
  t005.xmwsn AS tax_base_net_xmwsn,
  t005.lnbkn AS bank_account_length_lnbkn,
  t005.prbkn AS bank_account_check_rule_prbkn,
  t005.lnblz AS bank_number_length_lnblz,
  t005.prblz AS bank_number_check_rule_prblz,
  t005.lnpsk AS post_office_bank_account_length_lnpsk,
  t005.prpsk AS post_office_bank_check_rule_prpsk,
  t005.xprbk AS use_bank_check_module_xprbk,
  t005.bnkey AS bank_key_bnkey,
  t005.lnbks AS bank_key_length_lnbks,
  t005.prbks AS bank_key_check_rule_prbks,
  t005.xprso AS use_tax_check_module_xprso,
  t005.pruin AS vat_registration_check_rule_pruin,
  t005.uinln AS vat_registration_length_uinln,
  t005.lnst1 AS tax_number_1_length_lnst1,
  t005.prst1 AS tax_number_1_check_rule_prst1,
  t005.lnst2 AS tax_number_2_length_lnst2,
  t005.prst2 AS tax_number_2_check_rule_prst2,
  t005.lnst3 AS tax_number_3_length_lnst3,
  t005.prst3 AS tax_number_3_check_rule_prst3,
  t005.lnst4 AS tax_number_4_length_lnst4,
  t005.prst4 AS tax_number_4_check_rule_prst4,
  t005.lnst5 AS tax_number_5_length_lnst5,
  t005.prst5 AS tax_number_5_check_rule_prst5,
  t005.landd AS duevo_nationality_landd,
  t005.kalsm AS procedure_pricing_kalsm,
  t005.landa AS alternative_country_key_landa,
  t005.wechf AS bill_of_exchange_period_wechf,
  t005.lkvrz AS short_name_foreign_trade_lkvrz,
  t005.intcn AS intrastat_code_intcn,
  t005.xdezp AS decimal_point_format_xdezp,
  t005.datfm AS date_format_datfm,
  t005.curin AS index_based_currency_curin,
  t005.curha AS hard_currency_curha,
  t005.waers AS country_currency_waers,
  t005.kurst AS exchange_rate_type_kurst,
  t005.afapl AS chart_of_depreciation_afapl,
  t005.gwgwrt AS max_low_value_asset_amount_gwgwrt,
  t005.umrwrt AS net_book_value_changeover_umrwrt,
  t005.kzrbwb AS post_net_book_value_flag_kzrbwb,
  t005.xanzum AS transfer_down_payments_flag_xanzum,
  t005.ctnconcept AS withholding_tax_concepts_ctnconcept,
  t005.kzsrv AS taxes_individual_service_level_kzsrv,
  t005.xxinve AS display_capital_goods_flag_xxinve,
  t005.sureg AS super_region_per_country_sureg,
  GREATEST(
    IFNULL(t005.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(t005t.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM 
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t005")} AS t005
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "t005t")} AS t005t
  ON t005.mandt = t005t.mandt
  AND t005.land1 = t005t.land1
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["t005", "t005t"])
])}
`
);
