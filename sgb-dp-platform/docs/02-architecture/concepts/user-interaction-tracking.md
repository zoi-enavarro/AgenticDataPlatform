---
type: GovernancePolicy
title: User Interaction Tracking and Adoption Metrics
description: GDPR-compliant, pseudonymized telemetry and performance evaluation architecture for tracking agent interactions, measuring platform adoption, and driving license expansion.
resource: https://docs.google.com/document/d/1ynvOO-qzmwRFCOW5wX8WKnM3i-93aO-uIZXM635ajoY
tags:
  - telemetry
  - gdpr
  - user-tracking
  - adoption
  - gemini-enterprise
  - governance
timestamp: 2026-09-23T14:05:00Z
---

# User Interaction Tracking and Adoption Metrics

To quantify agent efficacy, track enterprise platform adoption, and validate Gemini Enterprise license allocation, the platform captures operational telemetry across all user sessions while strictly complying with the European Union General Data Protection Regulation (GDPR).

---

## 1. Compliance and Pseudonymization Guarantees

All interaction logging conforms to core GDPR principles (data minimization, purpose limitation, and pseudonymization):

```text
User Request (@sgb-smit.group)
       │
       ▼
┌──────────────────────────────────────────┐
│ Ingestion & Redaction Filter             │
│ - Hash User ID: HMAC-SHA256(salt, user_id) - see ADR-011 section 3 and libs/sgb_agent_monitoring/src/sgb_agent_monitoring/rules.py │
│ - PII Scrubbing (names, phone numbers)   │
│ - Strip Session Auth Tokens              │
└──────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────┐
│ BigQuery Telemetry Dataset               │
│ - Pseudonymized User Session Hash        │
│ - Timestamp (UTC)                         │
│ - Tool Invocation Success / Failure      │
│ - Latency & Token Usage                  │
│ - User Rating (Thumbs Up / Down; /feedback supports /cancel + GDPR notice) │
└──────────────────────────────────────────┘
```

- **Zero Plaintext PII**: User email addresses, personal names, and individual IP addresses are never persisted in analytics tables.
- **Pseudonymized, Not Anonymized**: User identities are transformed into a keyed HMAC-SHA256 hash using a salt rotated via Google Cloud Secret Manager. This protects the data from a third party who has the BigQuery table but not the salt - it does not protect against the platform operator, who holds both the salt and the real user directory and therefore retains the technical means to re-identify any hash. Under GDPR (Article 4(5), Recital 26) this is pseudonymization, not anonymization: the data remains personal data and stays fully in GDPR's scope. Legal basis and the data-protection sign-off this implies are tracked as an open item - see ADR-011's "Neutral consequences" section.
- **Retention Limit**: Raw interaction logs automatically expire via BigQuery table partitioning TTL after 90 days.

---

## 2. Key Performance and Adoption Metrics

Telemetry data powers internal adoption dashboards in Google Data Studio:

| Metric Category | Telemetry Field | Strategic Value |
| :--- | :--- | :--- |
| **Adoption Velocity** | `active_users_daily`, `active_departments` | Identifies business units actively adopting Gemini Enterprise vs. those needing onboarding support. |
| **Interaction Efficacy** | `feedback_score` (thumbs up/down), `task_completion_rate` | Direct measure of prompt quality and tool resolution accuracy. |
| **Platform Latency** | `end_to_end_latency_ms`, `mcp_tool_duration_ms` | Detects bottlenecks in Vertex AI Reasoning Engine runtimes, Cloud Run MCP tools, or BigQuery query execution. |
| **FinOps Consumption** | `input_tokens`, `output_tokens`, `model_tier` | Allocates AI generation costs across workstreams and cost centers accurately. |

---

## 3. Driving Enterprise License Growth

Capturing transparent adoption telemetry provides factual evidence for license expansion:
1. **Onboarding Funnels**: Tracks active progression through initial citizen training sessions.
2. **Value Demonstration**: Shows concrete query volumes handled across Controlling, Supply Chain Management (SCM), and Transformer Manufacturing.
3. **Capacity Planning**: Identifies when department utilization approaches quota ceilings, triggering proactive Gemini Enterprise seat provisioning.

---

## Related Concepts

- **Collaboration Model**: [Pro-Code and Citizen Collaboration Model](pro-code-collaboration.md)
- **Data Upload**: [Conversational CSV Data Ingestion](agent-csv-ingestion.md)
- **FinOps Standards**: [Central FinOps Dashboard (ADR-005)](../../03-decisions/ADR-005-central-finops-dashboard-via-bigquery-billing-export.md)
