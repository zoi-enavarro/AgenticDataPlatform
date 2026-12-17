# mcp/sgb-docx-templater-mcp/Makefile
# Deploys this MCP server to Cloud Run, IAM-authenticated (no public access).
# Usage:
#   make deploy
#   make grant-invoker MEMBER=serviceAccount:<sa-email>
#   make url

SERVICE_NAME ?= sgb-docx-templater-mcp
PROJECT_ID ?= ssg-prj-agents-dev
REGION ?= europe-west1
RUNTIME_SA ?= sa-mcp-$(SERVICE_NAME)@$(PROJECT_ID).iam.gserviceaccount.com
GCS_BUCKET ?= agents-legal_agent-output
IMAGE := $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(SERVICE_NAME)/$(SERVICE_NAME):latest

.PHONY: deploy grant-invoker url test

deploy:
	gcloud artifacts repositories create $(SERVICE_NAME) \
		--project=$(PROJECT_ID) --location=$(REGION) --repository-format=docker \
		--quiet 2>/dev/null || true
	gcloud builds submit --project=$(PROJECT_ID) --region=$(REGION) --tag=$(IMAGE) .
	gcloud run deploy $(SERVICE_NAME) \
		--project=$(PROJECT_ID) --region=$(REGION) --image=$(IMAGE) \
		--service-account=$(RUNTIME_SA) \
		--set-env-vars=GCS_BUCKET=$(GCS_BUCKET),USE_AUTHENTICATED_URLS=true \
		--no-allow-unauthenticated --quiet
	@$(MAKE) --no-print-directory url

grant-invoker:
	@if [ -z "$(MEMBER)" ]; then echo "MEMBER is required, e.g. MEMBER=serviceAccount:sa@project.iam.gserviceaccount.com" >&2; exit 1; fi
	gcloud run services add-iam-policy-binding $(SERVICE_NAME) \
		--project=$(PROJECT_ID) --region=$(REGION) \
		--member="$(MEMBER)" --role="roles/run.invoker" --quiet

url:
	@echo "MCP_URL=$$(gcloud run services describe $(SERVICE_NAME) --project=$(PROJECT_ID) --region=$(REGION) --format='value(status.url)')"

test:
	uv run pytest -q
