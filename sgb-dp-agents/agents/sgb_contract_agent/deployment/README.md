# SGB Contract Review Agent — Deployment Infrastructure

This directory contains deployment scripts and Terraform module root configurations for the SGB Contract Review Agent infrastructure.

## Directory Overview

- `terraform/agents-project/`: Root Terraform module for `ssg-prj-agents-dev`. Provisions the Agent Gateway, Agent Registry services, and IAP egress IAM members.
- `terraform/apps-project/`: Root Terraform module for `ssg-prj-agent-apps-prod`. Enables `agentregistry.googleapis.com` API for Gemini Enterprise.
- `scripts/`: Helper scripts for IAM and deployment smoke testing.

## Full Deployment Procedure

1. **Apply Terraform Infrastructure:**
   ```bash
   cd terraform/agents-project
   terraform init
   terraform apply

   cd ../apps-project
   terraform init
   terraform apply
   ```

2. **Deploy Application Code (MCP Server & Reasoning Engine):**
   ```bash
   cd ../.. # back to agents/sgb_contract_agent/
   make deploy PROJECT_ID=ssg-prj-agents-dev REGION=europe-west1
   ```

3. **Bind Gateway & Publish to Gemini Enterprise:**
   ```bash
   GATEWAY_NAME=$(cd deployment/terraform/agents-project && terraform output -raw gateway_resource_name)
   ./scripts/bind_gateway_to_ge_engine.sh 111908506219 eu gemini-enterprise-app-dev_1789459096736 "$GATEWAY_NAME"
   ./scripts/publish_gemini_enterprise.sh
   ```

For detailed acceptance testing instructions, see [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md).
