# SGB-DP Identity and Access Standards

## 1. Corporate Domain Boundaries
Under NO circumstances should `@zoi.tech` email addresses be used anywhere within the SGB Agentic Data and AI Platform (`SGBSMIT`). Corporate identities are strictly partitioned across cloud providers:
- **Google Cloud Platform (GCP)**: All GCP Cloud IAM member definitions (`user:...`), `gcloud` local authentication, and Google Cloud services must exclusively use `@sgb-smit.group` identities (e.g., `user:extern.nithinkumara.narayanaswamyteekaramanaa@sgb-smit.group`, `user:extern.mario.navarrogallardo@sgb-smit.group`) or platform Service Accounts (`<sa-name>@<project-id>.iam.gserviceaccount.com`).
- **Azure DevOps & Microsoft Entra ID**: Azure DevOps logins, PR reviewers, work item assignees, and git commit authorship must exclusively use `@sgb-trafo.de` identities (e.g., `EXT-Naraya@sgb-trafo.de`, `EXT-Navarr@sgb-trafo.de`).
- **Configuration & Documentation**: No repository configuration files, environment variables, documentation, or architecture records may contain `@zoi.tech` addresses.

## 2. Authentication & Workstation Guidelines
- **Google Cloud (`gcloud`)**: Developers authenticating locally with `gcloud` must authenticate with their `@sgb-smit.group` Google identity:
  ```bash
  gcloud auth login <user>@sgb-smit.group --update-adc
  ```
- **Azure DevOps (Git & MCP)**:
  - Local git repositories must be configured with `user.email "<user>@sgb-trafo.de"`:
    ```bash
    git config user.email "EXT-Naraya@sgb-trafo.de"
    ```
  - For Azure DevOps MCP server integration via Azure CLI (`azcli`), authenticate with `--allow-no-subscriptions` (required because SGB accounts have Entra ID and DevOps access without Azure cloud subscriptions):
    ```bash
    az login --allow-no-subscriptions
    ```
