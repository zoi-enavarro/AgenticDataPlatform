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
  "moduleId": "sap_sales_organizational_structure"
};
const tableConfig = {
  "tableName": "sales_organizations",
  "tags": [
    "sap",
    "sales",
    "sap_sd",
    "source_aligned_product",
    "masterdata",
    "monthly"
  ],
  "materializationType": "incremental",
  "bigquery": {
    "labels": {
      "module_category": "source_aligned_product",
      "module_type": "sales_organizational_structure",
      "namespaced_module_type": "cortex_sap_products_sales_organizational_structure",
      "module_id": "sap_sales_organizational_structure",
      "line_of_business": "sales",
      "sap_module": "sap_sd",
      "data_class": "masterdata"
    }
  },
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides sales organization details and configurations from SAP TVKO, enriched with multi-lingual description texts from TVKOT to support sales territory structure analysis. The data is captured at the granularity of Client (System), Sales Organization, and Language Key, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "sales_organization_vkorg": "Sales Organization, PK",
    "language_key_spras": "Language Key, PK",
    "name_vtext": "Name",
    "statistics_currency_waers": "Statistics Currency",
    "company_code_bukrs": "Company Code",
    "address_adrnr": "Address",
    "address_text_name_txnam_adr": "Address Text Name",
    "letter_header_text_txnam_kop": "Letter Header Text",
    "footer_lines_text_txnam_fus": "Footer Lines Text",
    "greeting_text_name_txnam_gru": "Greeting Text Name",
    "refsorg_salesdoctype_vkoau": "Refsorg.Salesdoctype",
    "cust_inter_co_bill_kunnr": "Cust.Inter-Controlling.Bill",
    "rebate_proc_active_boavo": "Rebate Procedure.Active",
    "sales_org_calendar_vkokl": "Sales Organizational.Calendar",
    "purch_organization_ekorg": "Purchasing Organization",
    "purchasing_group_ekgrp": "Purchasing Group",
    "vendor_lifnr": "Vendor",
    "plant_werks": "Plant",
    "order_type_bsart": "Order Type",
    "purch_doc_category_bstyp": "Purchasing Document Category",
    "movement_type_bwart": "Movement Type",
    "storage_location_lgort": "Storage Location",
    "text_sds_sender_txnam_sdb": "Text Sds Sender",
    "tax_code_for_sd_doc_mwskz": "Tax Code for SD Document",
    "tax_number_xstceg": "Tax Number",
    "numbering_time_j_1anutime": "Numbering Time",
    "max_no_bill_items_maxbi": "Max Number Bill Items",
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
    "sales_organization_vkorg",
    "language_key_spras"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  tvko.mandt as client_mandt,
  tvko.vkorg as sales_organization_vkorg,
  tvkot.spras as language_key_spras,
  tvkot.vtext as name_vtext,
  tvko.waers as statistics_currency_waers,
  tvko.bukrs as company_code_bukrs,
  tvko.adrnr as address_adrnr,
  tvko.txnam_adr as address_text_name_txnam_adr,
  tvko.txnam_kop as letter_header_text_txnam_kop,
  tvko.txnam_fus as footer_lines_text_txnam_fus,
  tvko.txnam_gru as greeting_text_name_txnam_gru,
  tvko.vkoau as refsorg_salesdoctype_vkoau,
  tvko.kunnr as cust_inter_co_bill_kunnr,
  tvko.boavo as rebate_proc_active_boavo,
  tvko.vkokl as sales_org_calendar_vkokl,
  tvko.ekorg as purch_organization_ekorg,
  tvko.ekgrp as purchasing_group_ekgrp,
  tvko.lifnr as vendor_lifnr,
  tvko.werks as plant_werks,
  tvko.bsart as order_type_bsart,
  tvko.bstyp as purch_doc_category_bstyp,
  tvko.bwart as movement_type_bwart,
  tvko.lgort as storage_location_lgort,
  tvko.txnam_sdb as text_sds_sender_txnam_sdb,
  tvko.mwskz as tax_code_for_sd_doc_mwskz,
  tvko.xstceg as tax_number_xstceg,
  tvko.j_1anutime as numbering_time_j_1anutime,
  tvko.maxbi as max_no_bill_items_maxbi,
  GREATEST(
    IFNULL(tvko.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00')),
    IFNULL(tvkot.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tvko')} AS tvko
LEFT JOIN
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, 'tvkot')} AS tvkot
  ON tvko.mandt = tvkot.mandt
  AND tvko.vkorg = tvkot.vkorg
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["tvko", "tvkot"])
])}
`,
);
