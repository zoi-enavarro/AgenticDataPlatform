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
  "tableName": "sales_document_partners",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Sales and Distribution (SD) module in the Sales domain and provides partner details for sales documents at both header and item levels from SAP VBPA, mapping roles like Sold-to Party and Ship-to Party. The data is captured at the granularity of Client (System), Sales Document, Sales Document Item, and Partner Function, ensuring a unique audit trail for every record.",
  "columns": {
    "client_mandt": "Client (Mandant), PK",
    "sales_document_vbeln": "Sales Document Number, PK, PK",
    "sales_document_item_posnr": "Sales Document Item Number, PK, PK",
    "partner_function_parvw": "Partner Function (E.G Sold-To, Ship-To), PK, PK",
    "customer_number_kunnr": "Customer Number",
    "vendor_number_lifnr": "Vendor Number",
    "personnel_number_pernr": "Personnel Number",
    "contact_person_number_parnr": "Contact Person Number",
    "address_number_adrnr": "Address Number",
    "unloading_point_ablad": "Unloading Point",
    "country_key_land1": "Country Key",
    "address_indicator_adrda": "Address Indicator",
    "one_time_account_indicator_xcpdk": "One-Time Account Indicator",
    "customer_hierarchy_type_hityp": "Customer Hierarchy Type",
    "price_determination_indicator_prfre": "Price Determination Indicator",
    "rebate_indicator_bokre": "Rebate Indicator",
    "hierarchy_level_histunr": "Hierarchy Level",
    "partner_description_knref": "Partner Description/Reference",
    "transportation_zone_lzone": "Transportation Zone",
    "hierarchy_assignment_hzuor": "Hierarchy Assignment",
    "vat_registration_number_stceg": "VAT Registration Number",
    "further_partners_parvw_ff": "Further Partners Indicator",
    "person_number_adrnp": "Person Number",
    "maintain_appointments_indicator_kale": "Maintain Appointments Indicator",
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
    "sales_document_vbeln",
    "sales_document_item_posnr",
    "partner_function_parvw"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  vbpa.mandt AS client_mandt,
  vbpa.vbeln AS sales_document_vbeln,
  vbpa.posnr AS sales_document_item_posnr,
  vbpa.parvw AS partner_function_parvw,
  vbpa.kunnr AS customer_number_kunnr,
  vbpa.lifnr AS vendor_number_lifnr,
  vbpa.pernr AS personnel_number_pernr,
  vbpa.parnr AS contact_person_number_parnr,
  vbpa.adrnr AS address_number_adrnr,
  vbpa.ablad AS unloading_point_ablad,
  vbpa.land1 AS country_key_land1,
  vbpa.adrda AS address_indicator_adrda,
  vbpa.xcpdk AS one_time_account_indicator_xcpdk,
  vbpa.hityp AS customer_hierarchy_type_hityp,
  vbpa.prfre AS price_determination_indicator_prfre,
  vbpa.bokre AS rebate_indicator_bokre,
  vbpa.histunr AS hierarchy_level_histunr,
  vbpa.knref AS partner_description_knref,
  vbpa.lzone AS transportation_zone_lzone,
  vbpa.hzuor AS hierarchy_assignment_hzuor,
  vbpa.stceg AS vat_registration_number_stceg,
  vbpa.parvw_ff AS further_partners_parvw_ff,
  vbpa.adrnp AS person_number_adrnp,
  vbpa.kale AS maintain_appointments_indicator_kale,
  IFNULL(
    vbpa.recordstamp,
    TIMESTAMP('1900-01-01 00:00:00+00')
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "vbpa")} AS vbpa
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["vbpa"])
])}
`,
);
