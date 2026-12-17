# Live Resource Reference — captured 2026-09-18, before Terraform adoption

Captured during Agent Gateway Terraform codification baseline.
Used by Task 3 (module field names) and Task 5 (import IDs). Do not hand-edit
after Task 5 completes — re-run the capture commands instead if drift is
suspected.

## Gateway

```json
{
  "agentGatewayCard": {
    "mtlsEndpoint": "projects/l5ff4c4595d269ae8p-tp/regions/europe-west1/serviceAttachments/unitkind1-swp-mtls-psc-sa",
    "rootCertificates": [
      "-----BEGIN CERTIFICATE-----\nMIIDxjCCAq6gAwIBAgIUAJMtZ4feoAHKoFXBDR8NRqhwVGAwDQYJKoZIhvcNAQEL\nBQAwYDElMCMGA1UEChMcR29vZ2xlIENsb3VkIE1hbmFnZWQgU2VydmljZTE3MDUG\nA1UEAxMuQWdlbnQgR2F0ZXdheSBUTFMgSW5zcGVjdGlvbiBDQSAoZXVyb3BlLXdl\nc3QxKTAeFw0yNjA5MTQxMTE1MDNaFw0zNjA5MTExMTE1MDJaMGAxJTAjBgNVBAoT\nHEdvb2dsZSBDbG91ZCBNYW5hZ2VkIFNlcnZpY2UxNzA1BgNVBAMTLkFnZW50IEdh\ndGV3YXkgVExTIEluc3BlY3Rpb24gQ0EgKGV1cm9wZS13ZXN0MSkwggEiMA0GCSqG\nSIb3DQEBAQUAA4IBDwAwggEKAoIBAQCQmE4QPp8eZBcjXYA4bRTJIqYQVg5lvBkV\n8MMGil6CK9zXwPfesh5/ejRGH0eazAjRMdZyptN2rkYgGgRw94v7DUsIe5DRQcNa\nk3JaJpR/vlV21Xioh5zGj01TdZhCv3WCtzxazDrNSMMJRwWIu/9+xsZdlY+Gxfcz\nfHjxeXFr4pAUFNCl8Xmf7Z0t6+ycBR/KT6OZktCgjwReXKf8jyeZX3kNfGJKnk3w\nm4Pwvui7qdKpcVPZZhIK4XeBXosQuo6gyGuiXLIUi7cMgsA66zztALhEsCzNlGE0\n4xgobTNEe+oE7EfAkF4+Sz2VPWNwDY5/PVmQMC0SasWvDF5LZ181AgMBAAGjeDB2\nMA4GA1UdDwEB/wQEAwIBJjATBgNVHSUEDDAKBggrBgEFBQcDATAPBgNVHRMBAf8E\nBTADAQH/MB0GA1UdDgQWBBQO8NQTcKm4i/k6EaMHUtNDo1sD7TAfBgNVHSMEGDAW\ngBQO8NQTcKm4i/k6EaMHUtNDo1sD7TANBgkqhkiG9w0BAQsFAAOCAQEAal422I81\nl9yZ18Wq9hYZWDnNwwFMeSv5UJCxDADkfPFMUmvCFBFEJfepAmkFXxINeljpXVo2\nC1o6LhyjpTclnMiwZIw3iS9DC4cbwb8LypWy0zKRIWhnQHFXf1uWOgKlGQsPqetD\naBQvMzqf+I40SqbQi2TZ8SaS0XjW0yGR6Bc8DhFlDGAiskk2EtWbCcLbh8BZxZcA\nfGr+/FZs0UVxQdPUaUZ00SyAXIOytEhx8IxLhY1fOLjwhioc6JjfJiR653ooRioM\n6UtlOmxJALuHVnAWNVeOU/hR3D8V5lOBh88FeinIl7EWR/ZVoqy4dWgYNZMQuwcs\n+5WFtVMmumXXuw==\n-----END CERTIFICATE-----\n"
    ],
    "serviceExtensionsServiceAccount": "service-79032387783@gcp-sa-dep.iam.gserviceaccount.com"
  },
  "createTime": "2026-09-17T21:09:53.404582593Z",
  "description": "Agent Gateway for SGB Contract Agent",
  "etag": "534CQAwXeJeTGqt1FMmBxZIivlS06tPh4bt12mjraDY",
  "googleManaged": {
    "governedAccessPath": "AGENT_TO_ANYWHERE"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/agentGateways/sgb-contract-agent-gateway",
  "protocols": [
    "MCP"
  ],
  "registries": [
    "//agentregistry.googleapis.com/projects/203848094741/locations/global",
    "//agentregistry.googleapis.com/projects/203848094741/locations/europe-west1"
  ],
  "updateTime": "2026-09-17T21:26:56.896332216Z"
}
```

## Registry services

```
=== sgb-contract-agent-aiplatform ===
{
  "createTime": "2026-09-18T10:27:41.442387361Z",
  "description": "Baseline platform allowlist entry — sgb_contract_agent's own model calls, required before Agent Gateway attachment",
  "displayName": "Vertex AI model calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://aiplatform.mtls.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-aiplatform",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-ad36-32feb6f445bc",
  "updateTime": "2026-09-18T10:27:41.674796893Z"
}

=== sgb-contract-agent-aiplatform-eu ===
{
  "createTime": "2026-09-18T10:27:45.403837881Z",
  "description": "Baseline platform allowlist entry — regional Vertex AI calls in europe-west1, required before Agent Gateway attachment",
  "displayName": "Vertex AI regional model calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://europe-west1-aiplatform.mtls.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-aiplatform-eu",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-1015-7b219b006f98",
  "updateTime": "2026-09-18T10:27:45.561536611Z"
}

=== sgb-contract-agent-cloudtrace ===
{
  "createTime": "2026-09-18T10:27:53.558591211Z",
  "description": "Baseline platform allowlist entry — Cloud Trace API egress, required before Agent Gateway attachment",
  "displayName": "Cloud Trace calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://cloudtrace.mtls.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-cloudtrace",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-fc25-3551d644c093",
  "updateTime": "2026-09-18T10:27:53.795029833Z"
}

=== sgb-contract-agent-logging ===
{
  "createTime": "2026-09-18T10:27:58.433259159Z",
  "description": "Baseline platform allowlist entry — Cloud Logging API egress, required before Agent Gateway attachment",
  "displayName": "Cloud Logging calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://logging.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-logging",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-61ca-addd30ac34b7",
  "updateTime": "2026-09-18T10:27:58.706072395Z"
}

=== sgb-contract-agent-telemetry ===
{
  "createTime": "2026-09-18T10:28:01.758810131Z",
  "description": "Baseline platform allowlist entry — Cloud Telemetry API egress, required before Agent Gateway attachment",
  "displayName": "Cloud Telemetry calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://telemetry.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-telemetry",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-8b28-92a256e22923",
  "updateTime": "2026-09-18T10:28:01.898618446Z"
}

=== sgb-contract-agent-monitoring ===
{
  "createTime": "2026-09-18T10:28:05.133465540Z",
  "description": "Baseline platform allowlist entry — Cloud Monitoring API egress, required before Agent Gateway attachment",
  "displayName": "Cloud Monitoring calls (baseline egress)",
  "interfaces": [
    {
      "protocolBinding": "JSONRPC",
      "url": "https://monitoring.googleapis.com"
    }
  ],
  "mcpServerSpec": {
    "type": "NO_SPEC"
  },
  "name": "projects/ssg-prj-agents-dev/locations/europe-west1/services/sgb-contract-agent-monitoring",
  "registryResource": "projects/203848094741/locations/europe-west1/mcpServers/agentregistry-00000000-0000-0000-8407-17558c6b7f38",
  "updateTime": "2026-09-18T10:28:05.331522550Z"
}
```

## IAM binding scope: PROJECT-LEVEL

Resource-scoped commands (`gcloud iap web get-iam-policy --resource-type=agent-registry`) failed with `unrecognized arguments: --location=europe-west1`.
Project-level IAM policy query confirmed `roles/iap.egressor` is bound at the project level (`ssg-prj-agents-dev`):

```json
[
  {
    "members": [
      "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/projects/203848094741/locations/europe-west1/reasoningEngines/9007894146089746432",
      "serviceAccount:sa-sgb-contract-agent@ssg-prj-agents-dev.iam.gserviceaccount.com"
    ],
    "role": "roles/iap.egressor"
  }
]
```

**Decision for Plan:**
Since `roles/iap.egressor` is bound at the project level, it should be managed as `google_project_iam_member` resources in the Terraform module (Task 3), and writing `grant_egress_iam.sh` in Task 6 can be skipped.
