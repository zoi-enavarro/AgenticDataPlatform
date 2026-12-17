---
type: ArchitecturePattern
title: "Agent Gateway Configuration and Direct VPC Egress"
status: stable
---

# Agent Gateway Configuration and Direct VPC Egress

## 1. Overview & Platform Decision Reference

Under current operational standards, all Reasoning Engine agent deployments in SGB-SMIT operate in a **Detached Gateway Posture** (`gateway_attached: false`) as an active operational workaround.

The authoritative rationale, network failure analysis, and Google Cloud Support Case `#75737669` findings are centralized in the platform repository:
- **Workaround Reference**: ADR-013 (Detached Gateway Workaround)
- **Target Architecture**: ADR-009 specifies `gateway_attached: true` in prod as the long-term strategic target.
- **Status**: Temporary Workaround / Enforced across all development and production agent deployments until GCP payload limits are resolved.

This document describes how agent engineers configure, verify, and operate agents under this temporary posture in `sgb-dp-agents`.


> [!NOTE]
> **Operational Exception vs. Target Architecture**
> While `gateway_attached: false` in prod is the current documented operational exception to ADR-009 (pending Gemini Enterprise Gateway federation readiness), the platform tooling (`infra/checks.tf`) and verification skills reflect the target ADR-009 architecture. These tools may flag the detached state in prod as a warning or temporary violation until the federation issue is resolved.

## 2. Developer Configuration (`agent.yaml`)

Every agent manifest currently explicitly sets `gateway_attached: false` in each environment deployment block:

```yaml
# agents/<agent_name>/agent.yaml
environments:
  dev:
    live:
      engine: "6302809668737564672"
      region: europe-west1
      protected: false
      gateway_attached: false
      listing_users:
        - bernhard.kuehn@sgb-smit.group
  prod:
    live:
      region: europe-west1
      protected: true
      gateway_attached: false
      listing_users:
        - bernhard.kuehn@sgb-smit.group
```

When `agent_deploy.py` processes the deployment in Azure DevOps CI/CD:
- It provisions the Vertex AI Reasoning Engine with an empty gateway configuration (`agentGatewayConfig: {}`).
- The runtime connects directly to internal VPC networking (`ssg-vpc-agents`) via Private Google Access (PGA).

## 3. Runtime Characteristics for Agent Developers

Operating under the detached posture provides three direct benefits during development and execution:

1. **Uncapped Tool Payloads**: Multi-megabyte document payloads (e.g. 50-page legal PDFs and contract Word documents) stream between FastMCP microservices and Google Cloud Storage without HTTP 413 proxy rejection.
2. **Direct VPC Egress**: Reasoning Engine containers route directly into `ssg-vpc-agents` with sub-millisecond network latency to Cloud Run internal services (`sgb-dp-mcp`).
3. **Fail-Closed IAM Defense**: Security is enforced at the identity boundary via per-agent service accounts (`sa-sgb-<agent>`), VPC Service Controls (VPC-SC), and Dataplex policy tags rather than brittle IP/domain proxy filters.

## 4. Verification & Static Checks

The delivery gate statically validates gateway configuration:

```bash
# Run static validation check for an agent
python3 tasks.py check <agent_name>
```

The check verifies that:
- `gateway_attached` is boolean and explicitly configured.
- No invalid proxy parameters or unmapped hostnames are passed to the deployment script.

## 5. Cross-References

- [Architecture Overview](overview.md)
- [Declarative Lifecycle](declarative-lifecycle.md)
- [FastMCP Incident Playbook](../04-playbooks/fastmcp-circuit-breaker-incident.md)
- [Platform Detached Gateway Standard in `sgb-dp-platform`](https://dev.azure.com/SGB-SMIT/SGBSMIT%20Agentic%20Data%20and%20AI%20Platform/_git/sgb-dp-platform)
