---
type: TechnicalConcept
title: "Agent Developer Getting Started Guide"
status: stable
---

# Agent Developer Getting Started Guide

## 1. Prerequisites & Tooling

To develop, evaluate, and test AI agents in the `sgb-dp-agents` repository, developers require:

| Tool | Minimum Version | Installation Guidance |
| :--- | :--- | :--- |
| **Python** | `3.12+` | Managed automatically via `uv`. |
| **uv** | `0.4+` | Fast Python package manager: `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **Google Cloud CLI** | Latest | `gcloud`: Used for Application Default Credentials (ADC) sign-in. |
| **Git** | `2.40+` | Version control with clean CRLF/LF handling. |
| **Azure DevOps Access** | - | Membership in `SGBSMIT Agentic Data and AI Platform`. |
| **GCP Access** | - | Developer IAM role on project `ssg-prj-agents-dev`. |

## 2. Environment Setup Steps

### Step 1: Clone Repository
```bash
git clone https://dev.azure.com/SGB-SMIT-Group/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-agents
cd sgb-dp-agents
```

### Step 2: Authenticate with Google Cloud
Authenticate your corporate `@sgb-smit.group` identity for local Application Default Credentials:
```bash
gcloud auth login --update-adc
gcloud config set project ssg-prj-agents-dev
```

### Step 3: Run Diagnostic Doctor Check
`tasks.py` provides an automated environment diagnostic tool that verifies tooling, dependencies, credentials, and skills in a single command:
```bash
uv run python tasks.py doctor
```

Expected diagnostic output:
```text
[OK] Python version 3.12 detected
[OK] uv installed and accessible
[OK] gcloud authenticated: user.name@sgb-smit.group
[OK] GCP project set: ssg-prj-agents-dev
[OK] Application Default Credentials (ADC) valid
[OK] .claude/skills links to a valid .agents/skills
```

## 3. Developer Workflow Commands

All repository actions are driven through `tasks.py`:

```bash
# Verify all agents
uv run python tasks.py check --all

# Create a new agent from the official template
uv run python tasks.py new-agent <agent_name>

# Run quality evaluation gate
uv run python tasks.py eval <agent_name>

# Validate the skills (.claude/skills is a symlink to .agents/skills, nothing to sync)
uv run python tasks.py check-skills
```

## 4. Cross-References
- [Creating a New Agent](creating-new-agent.md)
- [Scaffold Runbook](../03-runbooks/scaffold-new-adk-agent.md)
- [Local Testing Runbook](../03-runbooks/test-agent-locally-in-playground.md)
