project_id  = "ssg-prj-agents-dev"
environment = "dev"

agent_output_buckets = {
  sgb_contract_agent = {
    bucket     = "agents-legal_agent-output"
    user_group = "grp-sgb-agent-contract-review-users@sgb-smit.group"
  }
}

# Agent Registry catalog entries are owned by each agent's own infra (agents/<name>/infra/), not here.
agent_services = []

project_number          = "203848094741"
completions_bucket_name = "ssg-prj-agents-dev-completions"
# The shared sink created agent_feedback.sgb_agent_feedback on the first event (2026-10-29).
feedback_table_ready = true
# Google Chat alerts route via sgb-dp-agents-probe-dev webhook; leave native google_chat space empty until Corporate IT enables the Cloud Monitoring Chat app (AB#56677, AB#57302).
platform_alerts_google_chat_space_id = ""
