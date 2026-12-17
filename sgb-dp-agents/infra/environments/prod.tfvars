project_id  = "ssg-prj-agents-prod"
environment = "prod"

# The prod report bucket for sgb_contract_agent does not exist yet; add it here once created.
agent_output_buckets = {}

# Agent Registry catalog entries are owned by each agent's own infra (agents/<name>/infra/), not here.
agent_services = []

project_number          = "630363036273"
completions_bucket_name = "ssg-prj-agents-prod-completions"
prod_engines            = []
# The shared sink has created agent_feedback.sgb_agent_feedback in prod (first rows 2026-11-10), so the views and the row
# access policies from feedback_readers are created now (AB#55903: the agent health agent reads prod feedback).
feedback_table_ready = true

# Google Chat alerts route via sgb-dp-agents-probe webhook; leave native google_chat space empty until Corporate IT enables the Cloud Monitoring Chat app (AB#56677, AB#57302).
platform_alerts_google_chat_space_id = ""
