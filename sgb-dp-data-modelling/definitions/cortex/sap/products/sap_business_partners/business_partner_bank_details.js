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
  "moduleId": "sap_business_partners"
};
const tableConfig = {
  "tableName": "business_partner_bank_details",
  "tags": [
    "sap",
    "cross_domain",
    "sap_fi",
    "sap_sd",
    "sap_mm",
    "source_aligned_product",
    "masterdata",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "business_partners",
      "namespaced_module_type": "cortex_sap_products_business_partners",
      "module_id": "sap_business_partners",
      "line_of_business": "cross_domain",
      "sap_module": "sap_fi",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM) module in the Cross-Functional domain and provides financial bank account credentials, IBANs, and validity periods for SAP Business Partners from BUT0BK to support payment routing, financial operations, and security validation. The data is captured at the granularity of Client Client, Business Partner Partner, Bank Details Id, and Valid, ensuring a unique audit trail for every record.",
  "columns": {
    "client_client": "Client (Mandant), PK",
    "business_partner_partner": "Business Partner Number, PK",
    "bank_details_id_bkvid": "Bank Details Id, PK",
    "valid_from": "Valid From Timestamp, PK",
    "valid_to": "Valid to Timestamp",
    "bank_country_banks": "Bank Country Key",
    "bank_key_bankl": "Bank Key",
    "bank_acct_bankn": "Bank Account Number",
    "bank_control_key_bkont": "Bank Control Key",
    "reference_details_bkref": "Reference Details for Bank Details",
    "account_holder_koinh": "Account Holder Name",
    "extern_bank_dtls_id_bkext": "External Bank Details Id",
    "collection_authorization_xezer": "Indicator: Collection Authorization",
    "account_name_accname": "Bank Account Name",
    "target_bank_details_move_bkvid": "Target Bank Details Id (For Move)",
    "sensitivity_protect": "Sensitivity of Bank Details",
    "date_of_change_bk_move_date": "Date of Change / Move",
    "iban_iban": "Iban (International Bank Account Number)",
    "bank_guid_bank_guid": "Bank Guid",
    "bank_account_number_account_id": "Bank Account Number",
    "bank_account_check_digit_check_digit": "Bank Account Check Digit",
    "bank_account_type_account_type": "Bank Account Type",
    "dummy_function_in_length_1_bp_eew_but0bk": "Dummy Function in Length 1",
    "but0bk_recordstamp": "Recordstamp of But0Bk Raw Table",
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
    "client_client",
    "business_partner_partner",
    "bank_details_id_bkvid",
    "valid_from"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  but0bk.mandt AS client_client,
  but0bk.partner AS business_partner_partner,
  but0bk.bkvid AS bank_details_id_bkvid,
  ${sql_helper.parseValidityFromTimestamp("but0bk.bk_valid_from")} AS valid_from,
  ${sql_helper.parseValidityToTimestamp("but0bk.bk_valid_to")} AS valid_to,
  but0bk.banks AS bank_country_banks,
  but0bk.bankl AS bank_key_bankl,
  but0bk.bankn AS bank_acct_bankn,
  but0bk.bkont AS bank_control_key_bkont,
  but0bk.bkref AS reference_details_bkref,
  but0bk.koinh AS account_holder_koinh,
  but0bk.bkext AS extern_bank_dtls_id_bkext,
  but0bk.xezer AS collection_authorization_xezer,
  but0bk.accname AS account_name_accname,
  but0bk.move_bkvid AS target_bank_details_move_bkvid,
  but0bk.protect AS sensitivity_protect,
  but0bk.bk_move_date AS date_of_change_bk_move_date,
  but0bk.iban AS iban_iban,
  but0bk.bank_guid AS bank_guid_bank_guid,
  but0bk.account_id AS bank_account_number_account_id,
  but0bk.check_digit AS bank_account_check_digit_check_digit,
  but0bk.account_type AS bank_account_type_account_type,
  but0bk.bp_eew_but0bk AS dummy_function_in_length_1_bp_eew_but0bk,
  but0bk.recordstamp AS but0bk_recordstamp,
  GREATEST(
    IFNULL(but0bk.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "but0bk")} AS but0bk
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["but0bk"])
])}
`
);
