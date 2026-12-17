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
  "tableName": "business_partners",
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
  "description": "This view is based on SAP S/4HANA or SAP ECC Financial Accounting (FI), Sales and Distribution (SD), Materials Management (MM) module in the Cross-Functional domain and provides central master profile details for SAP Business Partners (individuals, organizations, or groups) from BUT000, including profile categories, roles, and status details to support central partner auditing. The data is captured at the granularity of Client Client and Business Partner Partner, ensuring a unique audit trail for every record.",
  "columns": {
    "client_client": "Client (Mandant), PK",
    "business_partner_partner": "Business Partner Number, PK",
    "bp_category_type": "Business Partner Category",
    "bp_type_bpkind": "Business Partner Type",
    "grouping_bu_group": "Business Partner Grouping",
    "phonetic_sort_field_bp_sort": "Phonetic Sort Field",
    "title_title": "Form of Address",
    "name_1_name_org1": "Name 1 of Organization",
    "name_2_name_org2": "Name 2 of Organization",
    "name_3_name_org3": "Name 3 of Organization",
    "name_4_name_org4": "Name 4 of Organization",
    "legal_form_legal_enty": "Bp: Legal Form of Organization",
    "industry_sector_ind_sector": "Bp: Industry Sector",
    "date_founded_found_dat": "Date Organization Founded",
    "liquidation_date_liquid_dat": "Liquidation Date of Organization",
    "legal_entity_legal_org": "Bp: Legal Entity of Organization",
    "last_name_name_last": "Last Name of Person",
    "first_name_name_first": "First Name of Person",
    "other_last_name_name_lst2": "Other Last Name of Person",
    "name_at_birth_name_last2": "Name At Birth of Person",
    "middle_name_namemiddle": "Middle Name Or Second Name of Person",
    "academic_title_1_title_aca1": "Academic Title 1",
    "academic_title_2_title_aca2": "Academic Title 2",
    "name_supplement_title_royl": "Name Supplement",
    "prefix_1_prefix1": "Prefix 1",
    "prefix_2_prefix2": "2Nd Name Prefix",
    "initials_initials": "Initials",
    "known_as_nickname": "Known As / Nickname",
    "sex_gender": "Sex of Person",
    "marital_status_marst": "Marital Status of Person",
    "employer_emplo": "Employer of Person",
    "occupation_jobgr": "Occupation",
    "date_of_birth_birthdt": "Date of Birth",
    "birthplace_birthpl": "Birthplace",
    "birth_date_status_birthdt_status": "Birth Date Status",
    "death_date_deathdt": "Death Date",
    "male_xsexm": "Indicator: Male",
    "female_xsexf": "Indicator: Female",
    "unknown_xsexu": "Indicator: Sex Unknown",
    "central_block_xblck": "Central Block for Business Partner",
    "archiving_flag_xdele": "Archiving Flag",
    "purpose_completed_flag_xpcpt": "Purpose Completed Flag",
    "language_bu_langu": "Business Partner Language",
    "correspondence_lang_langu_corr": "Correspondence Language",
    "valid_from_valid_from": "Valid From Date",
    "valid_to_valid_to": "Valid to Date",
    "natural_person_natpers": "Natural Person Indicator",
    "search_term_1_bu_sort1": "Search Term 1",
    "search_term_2_bu_sort2": "Search Term 2",
    "data_origin_source": "Data Origin",
    "authorization_group_augrp": "Authorization Group",
    "personnel_number_perno": "Personnel Number",
    "person_number_persnumber": "Person Number",
    "address_number_addrcomm": "Address Number",
    "partner_converted_td_switch": "Partner Converted",
    "is_org_center_is_org_centre": "Indicator: Is Organizational Center",
    "external_bp_number_bpext": "External Bp Number",
    "logical_system_bu_logsys": "Logical System",
    "business_partner_guid_partner_guid": "Business Partner Guid",
    "changed_by_chusr": "User Who Made the Last Change",
    "changed_on_chdat": "Date of Last Change",
    "changed_at_chtim": "Time of Last Change",
    "created_by_crusr": "User Who Created the Object",
    "created_on_crdat": "Date on Which the Record Was Created",
    "created_at_crtim": "Time At Which the Record Was Created",
    "not_released_not_released": "Indicator: Not Released",
    "not_legally_competent_not_lg_competent": "Indicator: Not Legally Competent",
    "salutation_title_let": "Salutation",
    "contact_contact": "Contact Permission",
    "print_format_print_mode": "Business Partner Print Format",
    "int_location_no_1_location_1": "International Location Number Part 1",
    "int_location_no_2_location_2": "International Location Number Part 2",
    "check_digit_location_3": "Check Digit for the International Location Number",
    "nationality_natio": "Nationality",
    "cntax": "Tax Split",
    "country_of_origin_cndsc": "Country of Origin for Non-Resident Companies",
    "user_name_xubname": "Internet User Name",
    "children_children": "Number of Children",
    "mem_house": "Household Member",
    "partner_group_type_partgrptyp": "Group Type",
    "name_1_name_grp1": "Name 1 of Group",
    "name_2_name_grp2": "Name 2 of Group",
    "name_1_last_name_mc_name1": "Search Help Field 1 (Name 1/Last Name) in Uppercase",
    "name_2_first_name_mc_name2": "Search Help Field 2 (Name 2/First Name) in Uppercase",
    "db_key": "Uuid in X Form",
    "release_necessary_par_rel": "Business Partner Released",
    "bank_country_kbanks": "Bank Country Key",
    "bank_key_kbankl": "Bank Keys",
    "but000_recordstamp": "Recordstamp of But000 Raw Table",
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
    "business_partner_partner"
  ]
);

publish(tableConfig.tableName, publishConfig).query(
  (ctx) => `
SELECT
  but000.client AS client_client,
  but000.partner AS business_partner_partner,
  but000.type AS bp_category_type,
  but000.bpkind AS bp_type_bpkind,
  but000.bu_group AS grouping_bu_group,
  but000.bp_sort AS phonetic_sort_field_bp_sort,
  but000.title AS title_title,
  but000.name_org1 AS name_1_name_org1,
  but000.name_org2 AS name_2_name_org2,
  but000.name_org3 AS name_3_name_org3,
  but000.name_org4 AS name_4_name_org4,
  but000.legal_enty AS legal_form_legal_enty,
  but000.ind_sector AS industry_sector_ind_sector,
  but000.found_dat AS date_founded_found_dat,
  but000.liquid_dat AS liquidation_date_liquid_dat,
  but000.legal_org AS legal_entity_legal_org,
  but000.name_last AS last_name_name_last,
  but000.name_first AS first_name_name_first,
  but000.name_lst2 AS other_last_name_name_lst2,
  but000.name_last2 AS name_at_birth_name_last2,
  but000.namemiddle AS middle_name_namemiddle,
  but000.title_aca1 AS academic_title_1_title_aca1,
  but000.title_aca2 AS academic_title_2_title_aca2,
  but000.title_royl AS name_supplement_title_royl,
  but000.prefix1 AS prefix_1_prefix1,
  but000.prefix2 AS prefix_2_prefix2,
  but000.initials AS initials_initials,
  but000.nickname AS known_as_nickname,
  but000.gender AS sex_gender,
  but000.marst AS marital_status_marst,
  but000.emplo AS employer_emplo,
  but000.jobgr AS occupation_jobgr,
  but000.birthdt AS date_of_birth_birthdt,
  but000.birthpl AS birthplace_birthpl,
  but000.birthdt_status AS birth_date_status_birthdt_status,
  but000.deathdt AS death_date_deathdt,
  but000.xsexm AS male_xsexm,
  but000.xsexf AS female_xsexf,
  but000.xsexu AS unknown_xsexu,
  but000.xblck AS central_block_xblck,
  but000.xdele AS archiving_flag_xdele,
  but000.xpcpt AS purpose_completed_flag_xpcpt,
  but000.bu_langu AS language_bu_langu,
  but000.langu_corr AS correspondence_lang_langu_corr,
  but000.valid_from AS valid_from_valid_from,
  but000.valid_to AS valid_to_valid_to,
  but000.natpers AS natural_person_natpers,
  but000.bu_sort1 AS search_term_1_bu_sort1,
  but000.bu_sort2 AS search_term_2_bu_sort2,
  but000.source AS data_origin_source,
  but000.augrp AS authorization_group_augrp,
  but000.perno AS personnel_number_perno,
  but000.persnumber AS person_number_persnumber,
  but000.addrcomm AS address_number_addrcomm,
  but000.td_switch AS partner_converted_td_switch,
  but000.is_org_centre AS is_org_center_is_org_centre,
  but000.bpext AS external_bp_number_bpext,
  but000.bu_logsys AS logical_system_bu_logsys,
  but000.partner_guid AS business_partner_guid_partner_guid,
  but000.chusr AS changed_by_chusr,
  but000.chdat AS changed_on_chdat,
  but000.chtim AS changed_at_chtim,
  but000.crusr AS created_by_crusr,
  but000.crdat AS created_on_crdat,
  but000.crtim AS created_at_crtim,
  but000.not_released AS not_released_not_released,
  but000.not_lg_competent AS not_legally_competent_not_lg_competent,
  but000.title_let AS salutation_title_let,
  but000.contact AS contact_contact,
  but000.print_mode AS print_format_print_mode,
  but000.location_1 AS int_location_no_1_location_1,
  but000.location_2 AS int_location_no_2_location_2,
  but000.location_3 AS check_digit_location_3,
  but000.natio AS nationality_natio,
  but000.cntax AS cntax,
  but000.cndsc AS country_of_origin_cndsc,
  but000.xubname AS user_name_xubname,
  but000.children AS children_children,
  but000.mem_house AS mem_house,
  but000.partgrptyp AS partner_group_type_partgrptyp,
  but000.name_grp1 AS name_1_name_grp1,
  but000.name_grp2 AS name_2_name_grp2,
  but000.mc_name1 AS name_1_last_name_mc_name1,
  but000.mc_name2 AS name_2_first_name_mc_name2,
  but000.db_key AS db_key,
  but000.par_rel AS release_necessary_par_rel,
  but000.kbanks AS bank_country_kbanks,
  but000.kbankl AS bank_key_kbankl,
  but000.recordstamp AS but000_recordstamp,
  GREATEST(
    IFNULL(but000.recordstamp, TIMESTAMP('1900-01-01 00:00:00+00'))
  ) AS source_last_updated_at,
  CURRENT_TIMESTAMP() AS bq_loaded_at
FROM
  ${ctx.ref(moduleConfig.sources.sapModule.datasetId, "but000")} AS but000
${sql_helper.buildDynamicWhere([
  incremental.getFilter(ctx, ["but000"])
])}
`
);
