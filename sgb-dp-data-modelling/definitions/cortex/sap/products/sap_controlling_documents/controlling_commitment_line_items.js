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
  "moduleId": "sap_controlling_documents"
};
const tableConfig = {
  "tableName": "controlling_commitment_line_items",
  "tags": [
    "sap",
    "finance",
    "sap_co",
    "source_aligned_product",
    "transactional",
    "daily"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "controlling_documents",
      "namespaced_module_type": "cortex_sap_products_controlling_documents",
      "module_id": "sap_controlling_documents",
      "line_of_business": "finance",
      "sap_module": "sap_co",
      "data_class": "transactional"
    }
  },
  "description": "Commitments Management: Line Items",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "reference_document_category_refbt": "Reference Document Category, PK",
    "reference_document_number_refbn": "Reference Document Number, PK",
    "reference_item_rfpos": "Reference Item, PK",
    "account_assignment_number_rfknt": "Account Assignment Number, PK",
    "deadline_item_rftrm": "Deadline Item, PK",
    "reference_document_type_rfart": "Reference Document Type, PK",
    "vendor_lifnr": "Vendor, PK",
    "ledger_lednr": "Ledger, PK",
    "object_number_objnr": "Object Number, PK",
    "controlling_subkey_hrkft": "Controlling Subkey, PK",
    "reference_organizational_unit_rforg": "Reference Organizational Unit, PK",
    "reference_procedure_rftyp": "Reference Procedure, PK",
    "logical_system_rfsys": "Logical System, PK",
    "business_transaction_vrgng": "Business Transaction",
    "fiscal_year_gjahr": "Fiscal Year",
    "value_type_wrttp": "Value Type",
    "version_versn": "Version",
    "cost_element_sakto": "Cost Element",
    "trading_partner_number_vbund": "Trading Partner Number",
    "trading_partner_business_area_pargb": "Trading Partner Business Area",
    "debit_credit_indicator_beknz": "Debit/Credit Indicator",
    "transaction_currency_twaer": "Transaction Currency",
    "user_name_uname": "User Name",
    "document_date_bldat": "Document Date",
    "debit_date_budat": "Debit Date",
    "period_perio": "Period",
    "company_code_bukrs": "Company Code",
    "controlling_area_kokrs": "Controlling Area",
    "material_matnr": "Material",
    "material_group_matkl": "Material Group",
    "name_sgtxt": "Name",
    "planned_quantity_gesmng": "Quantity Plan",
    "unit_of_measure_meinh": "Unit of Measure",
    "total_quantity_megbtr": "Total Quantity",
    "total_quantity_mbgbtr": "Total Quantity",
    "posted_unit_of_measure_meinb": "Posted Unit of Measure",
    "exchange_rate_wkurs": "Exchange Rate",
    "planned_local_currency_orgwth": "Plan in Local Currency",
    "value_local_currency_whgbtr": "Value in Local Currency",
    "planned_controlling_area_currency_orgwtk": "Plan/Cocurrency",
    "value_controlling_area_currency_wkgbtr": "Value in Controlling Area Currency",
    "planned_transaction_currency_orgwtt": "Plan in Transaction Currency",
    "value_transaction_currency_wtgbtr": "Value in Transaction Currency",
    "planned_object_currency_orgwto": "Plan in Object Currency",
    "value_in_object_currency_wogbtr": "Value in Object Currency",
    "planned_ledger_currency_orgwtl": "Plan/Ledger Currency",
    "value_ledger_currency_wlgbtr": "Value in Ledger Currency",
    "deletion_indicator_loekz": "Deletion Indicator",
    "reference_date_dabrz": "Reference Date",
    "timestamp_gmt_timestmp": "Time (GMT)",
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
    "reference_document_category_refbt",
    "reference_document_number_refbn",
    "reference_item_rfpos",
    "account_assignment_number_rfknt",
    "deadline_item_rftrm",
    "reference_document_type_rfart",
    "vendor_lifnr",
    "ledger_lednr",
    "object_number_objnr",
    "controlling_subkey_hrkft",
    "reference_organizational_unit_rforg",
    "reference_procedure_rftyp",
    "logical_system_rfsys",
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  cooi.mandt AS client_mandt,
  cooi.refbt AS reference_document_category_refbt,
  cooi.refbn AS reference_document_number_refbn,
  cooi.rfpos AS reference_item_rfpos,
  cooi.rfknt AS account_assignment_number_rfknt,
  cooi.rftrm AS deadline_item_rftrm,
  cooi.rfart AS reference_document_type_rfart,
  cooi.lifnr AS vendor_lifnr,
  cooi.lednr AS ledger_lednr,
  cooi.objnr AS object_number_objnr,
  cooi.hrkft AS controlling_subkey_hrkft,
  cooi.rforg AS reference_organizational_unit_rforg,
  cooi.rftyp AS reference_procedure_rftyp,
  cooi.rfsys AS logical_system_rfsys,
  cooi.vrgng AS business_transaction_vrgng,
  cooi.gjahr AS fiscal_year_gjahr,
  cooi.wrttp AS value_type_wrttp,
  cooi.versn AS version_versn,
  cooi.sakto AS cost_element_sakto,
  cooi.vbund AS trading_partner_number_vbund,
  cooi.pargb AS trading_partner_business_area_pargb,
  cooi.beknz AS debit_credit_indicator_beknz,
  cooi.twaer AS transaction_currency_twaer,
  cooi.uname AS user_name_uname,
  cooi.bldat AS document_date_bldat,
  cooi.budat AS debit_date_budat,
  cooi.perio AS period_perio,
  cooi.bukrs AS company_code_bukrs,
  cooi.kokrs AS controlling_area_kokrs,
  cooi.matnr AS material_matnr,
  cooi.matkl AS material_group_matkl,
  cooi.sgtxt AS name_sgtxt,
  cooi.gesmng AS planned_quantity_gesmng,
  cooi.meinh AS unit_of_measure_meinh,
  cooi.megbtr AS total_quantity_megbtr,
  cooi.mbgbtr AS total_quantity_mbgbtr,
  cooi.meinb AS posted_unit_of_measure_meinb,
  cooi.wkurs AS exchange_rate_wkurs,
  cooi.orgwth AS planned_local_currency_orgwth,
  cooi.whgbtr AS value_local_currency_whgbtr,
  cooi.orgwtk AS planned_controlling_area_currency_orgwtk,
  cooi.wkgbtr AS value_controlling_area_currency_wkgbtr,
  cooi.orgwtt AS planned_transaction_currency_orgwtt,
  cooi.wtgbtr AS value_transaction_currency_wtgbtr,
  cooi.orgwto AS planned_object_currency_orgwto,
  cooi.wogbtr AS value_in_object_currency_wogbtr,
  cooi.orgwtl AS planned_ledger_currency_orgwtl,
  cooi.wlgbtr AS value_ledger_currency_wlgbtr,
  cooi.loekz AS deletion_indicator_loekz,
  cooi.dabrz AS reference_date_dabrz,
  cooi.timestmp AS timestamp_gmt_timestmp,
  IFNULL(cooi.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "cooi")} AS cooi
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["cooi"])
])}
`
);
