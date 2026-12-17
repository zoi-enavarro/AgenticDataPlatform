const vars = (dataform.projectConfig && dataform.projectConfig.vars) ? dataform.projectConfig.vars : {};
module.exports = {
"foundation": {
"erp": {
"targetProjectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"targetDatasetId": (vars["cortex_datasets_sap_foundation_datasetId"]),
"sourceProjectId": (vars["cortex_datasets_sap_raw_projectId"]),
"sourceDatasetId": (vars["cortex_datasets_sap_raw_datasetId"])
}
},
"product": {
"sap_accounting_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_accounts_payable": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_accounts_receivable": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_addresses": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_agency_settlement_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_asset_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_bill_of_materials": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_billing_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_budget_allocations": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_business_partners": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_cash_and_liquidity_management": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_condition_contracts": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_controlling_areas_and_cost_elements": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_controlling_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_cost_and_profit_centers": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_currency_conversion": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_customers": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_delivery_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_financial_hierarchies": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_financial_statement_structure_versions": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_fiscal_year_variants": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_fixed_assets": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_general_ledger_accounts": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_global_settings": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_ledger_master": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_material_batches": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_material_ledger": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_materials": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_materials_movement": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_object_statuses": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_order_master_data": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_plants_and_storage": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_product_hierarchies": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_production_orders": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_project_structure": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_purchasing_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_purchasing_organizational_structure": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_sales_documents": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_sales_organizational_structure": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_sales_pricing_conditions": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_treasury_market_data": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_treasury_positions": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_units_of_measurement": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_universal_journal": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_vendor_invoices": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_vendors": {
"targetProjectId": (vars["cortex_datasets_product_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_product_target_datasetId"]),
"sources": {
"sapModule": {
"projectId": (vars["cortex_datasets_sap_foundation_projectId"]),
"datasetId": (vars["cortex_datasets_sap_foundation_datasetId"])
}
}
},
"sap_sales_performance": {
"targetProjectId": (vars["cortex_datasets_samples_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_samples_target_datasetId"]),
"sources": {
"sapCustomers": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapSalesDocuments": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapDeliveryDocuments": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapSalesOrganizationalStructure": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapMaterials": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
}
}
},
"sap_supplier_spend_analysis": {
"targetProjectId": (vars["cortex_datasets_samples_target_projectId"]),
"targetDatasetId": (vars["cortex_datasets_samples_target_datasetId"]),
"sources": {
"sapMaterials": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapPurchasingDocuments": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapPurchasingOrganizationalStructure": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
},
"sapVendors": {
"projectId": (vars["cortex_datasets_product_target_projectId"]),
"datasetId": (vars["cortex_datasets_product_target_datasetId"])
}
}
}
}
};
