// Declare raw Cortex v7 SAP CDC tables in landing_sap
const rawProjectId = dataform.projectConfig.vars.cortex_datasets_sap_raw_projectId || dataform.projectConfig.defaultDatabase;
const rawDatasetId = dataform.projectConfig.vars.cortex_datasets_sap_raw_datasetId || "landing_sap";

const tables = ['acdoca', 'acdocu', 'adr6', 'adrc', 'adrct', 'afko', 'afpo', 'ankt', 'anla', 'anlb', 'anlh', 'anlz', 'atras', 'aufk', 'bkpf', 'bpge', 'bpja', 'bpvg', 'bseg', 'but000', 'but020', 'but0bk', 'cepc', 'cepct', 'ckmlcr', 'ckmlhd', 'cobk', 'coep', 'cooi', 'cosp', 'coss', 'cskb', 'csks', 'cskt', 'csku', 'dd01l', 'dd03l', 'dd04t', 'dd07l', 'dd07t', 'dd08l', 'ekbe', 'ekes', 'eket', 'ekkn', 'ekko', 'ekpo', 'faat_doc_it', 'faat_plan_values', 'faat_ydda', 'fagl_011pc', 'fagl_011qt', 'fagl_011zc', 'fincs_ref_vers_r', 'finsc_ledger', 'finsc_ledger_t', 'fqm_flow', 'hrrp_directory', 'hrrp_node', 'hrrp_nodet', 'jest', 'kna1', 'lfa1', 'likp', 'lips', 'makt', 'mara', 'marc', 'mard', 'mast', 'matdoc', 'mbew', 'mbewh', 'mch1', 'mcha', 'mchb', 'prcd_elements', 'prhi', 'proj', 'prps', 'prte', 'rbco', 'rbkp', 'rpsco', 'rseg', 'sethanahier0101', 'sethanahier0106', 'setheader', 'setheadert', 'setleaf', 'setnode', 'ska1', 'skat', 'stas', 'stko', 'stpo', 't001', 't001k', 't001l', 't001w', 't002', 't002t', 't005', 't005k', 't005s', 't005t', 't005u', 't006', 't006a', 't006t', 't009', 't009b', 't023', 't023t', 't024', 't024e', 't090nat', 't093b', 't093c', 't093t', 't095t', 't098t', 't134', 't134t', 't156', 't156t', 't161', 't161t', 't179', 't179t', 't881', 't881t', 'tabw', 'tabwh', 'tabwt', 'tcurc', 'tcurf', 'tcurr', 'tcurt', 'tcurx', 'tf200', 'tf201', 'tj02t', 'tka01', 'tka02', 'tspa', 'tspat', 'tvfst', 'tvko', 'tvkot', 'tvlst', 'tvtw', 'tvtwt', 'vbak', 'vbap', 'vbep', 'vbfa', 'vbpa', 'vbrk', 'vbrp', 'vtbfha', 'vtbfhapo', 'vtbfhazu', 'vtvbar', 'vwpanla', 'wb2_d_bvdetail', 'wb2_d_settl_cal', 'wbrk', 'wbrp', 'wcocoh', 'wcocoi'];

tables.forEach((table) => {
  declare({
    database: rawProjectId,
    schema: rawDatasetId,
    name: table
  });
});
