project_id    = "ssg-prj-agents-dev"
region        = "europe-west1"
environment   = "dev"
agent_name    = "sgb_deal_desk_agent"
cost_center   = "sgb-agent-engineering"
output_bucket = "agents-sgb_deal_desk_agent-output"

# Created by hand for the pilot in europe-west1 (checked with gcloud storage buckets describe): the first apply imports
# it. Terraform then also turns on versioning, uniform bucket-level access and public access prevention.
data_location          = "EUROPE-WEST1"
import_existing_bucket = true
