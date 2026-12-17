output "gateway_resource_name" {
  value = module.sgb_contract_agent_gateway.gateway_resource_name
}

output "registry_service_names" {
  value = module.sgb_contract_agent_gateway.registry_service_names
}

output "iap_egressor_iam_members" {
  value = module.sgb_contract_agent_gateway.iap_egressor_iam_members
}
