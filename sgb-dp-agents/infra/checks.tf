check "prod_engines_must_be_gateway_attached" {
  assert {
    condition     = alltrue([for e in var.prod_engines : e.gateway_attached])
    error_message = "One or more production engines have gateway_attached = false. Per ADR-009, every production Reasoning Engine must be attached to the central Agent Gateway. Detached posture is permitted only in dev during the Phase 0 ADR-008 workaround window."
  }
}

check "prod_feedback_salt_must_not_be_dev_default" {
  assert {
    condition     = var.environment != "prod" || trimspace(nonsensitive(var.feedback_identity_salt)) != "sgb-dev-default-salt-change-me"
    error_message = "Production feedback salt (sgb-agent-feedback-salt) must not equal the development default 'sgb-dev-default-salt-change-me' (#55648)."
  }
}
