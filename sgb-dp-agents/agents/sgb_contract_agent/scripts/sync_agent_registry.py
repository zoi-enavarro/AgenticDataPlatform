#!/usr/bin/env python3
"""Sync Agent Registry services in the gateway project (ssg-prj-agent-apps-prod).

Registers all required egress destinations (Vertex AI, Cloud Logging, IAM, GCS, MCP)
in europe-west1 so that Agent Gateway egress authorization succeeds.
"""

import json
import subprocess
import sys
import urllib.request
import urllib.error

GATEWAY_PROJECT = "111908506219"  # ssg-prj-agent-apps-prod
LOCATION = "europe-west1"
BASE_URL = f"https://agentregistry.googleapis.com/v1alpha/projects/{GATEWAY_PROJECT}/locations/{LOCATION}/services"

DESTINATIONS = [
    {
        "id": "sgb-contract-agent-aiplatform",
        "url": "https://aiplatform.mtls.googleapis.com",
        "displayName": "Vertex AI model calls (baseline egress)",
        "description": "Baseline platform allowlist entry — sgb_contract_agent's own model calls",
    },
    {
        "id": "sgb-contract-agent-aiplatform-eu",
        "url": "https://europe-west1-aiplatform.mtls.googleapis.com",
        "displayName": "Vertex AI regional model calls (baseline egress)",
        "description": "Baseline platform allowlist entry — regional Vertex AI calls in europe-west1",
    },
    {
        "id": "sgb-contract-agent-aiplatform-std",
        "url": "https://aiplatform.googleapis.com",
        "displayName": "Vertex AI standard model calls",
        "description": "Vertex AI standard API endpoint (aiplatform.googleapis.com)",
    },
    {
        "id": "sgb-contract-agent-aiplatform-eu-std",
        "url": "https://europe-west1-aiplatform.googleapis.com",
        "displayName": "Vertex AI regional standard model calls",
        "description": "Vertex AI regional standard API endpoint (europe-west1-aiplatform.googleapis.com)",
    },
    {
        "id": "sgb-contract-agent-aiplatform-eurep-mtls",
        "url": "https://aiplatform.eu.rep.mtls.googleapis.com",
        "displayName": "Vertex AI EU REP mTLS model calls",
        "description": "Vertex AI EU REP mTLS API endpoint (aiplatform.eu.rep.mtls.googleapis.com)",
    },
    {
        "id": "sgb-contract-agent-aiplatform-eurep-std",
        "url": "https://aiplatform.eu.rep.googleapis.com",
        "displayName": "Vertex AI EU REP standard model calls",
        "description": "Vertex AI EU REP standard API endpoint (aiplatform.eu.rep.googleapis.com)",
    },
    {
        "id": "sgb-contract-agent-europe-west2-aiplatform",
        "url": "https://europe-west2-aiplatform.googleapis.com",
        "displayName": "Vertex AI europe-west2 standard model calls",
        "description": "Vertex AI europe-west2 standard API endpoint",
    },
    {
        "id": "sgb-contract-agent-europe-west2-aiplatform-mtls",
        "url": "https://europe-west2-aiplatform.mtls.googleapis.com",
        "displayName": "Vertex AI europe-west2 mTLS model calls",
        "description": "Vertex AI europe-west2 mTLS API endpoint",
    },
    {
        "id": "sgb-contract-agent-cloudresourcemanager",
        "url": "https://cloudresourcemanager.googleapis.com",
        "displayName": "Cloud Resource Manager API",
        "description": "Cloud Resource Manager API egress for ADK project resolution",
    },
    {
        "id": "sgb-contract-agent-cloudresourcemanager-mtls",
        "url": "https://cloudresourcemanager.mtls.googleapis.com",
        "displayName": "Cloud Resource Manager mTLS API",
        "description": "Cloud Resource Manager mTLS API egress",
    },
    {
        "id": "sgb-contract-agent-cloudtrace",
        "url": "https://cloudtrace.mtls.googleapis.com",
        "displayName": "Cloud Trace calls (baseline egress)",
        "description": "Baseline platform allowlist entry — Cloud Trace API egress",
    },
    {
        "id": "sgb-contract-agent-cloudtrace-std",
        "url": "https://cloudtrace.googleapis.com",
        "displayName": "Cloud Trace standard API",
        "description": "Cloud Trace standard API egress",
    },
    {
        "id": "sgb-contract-agent-logging",
        "url": "https://logging.googleapis.com",
        "displayName": "Cloud Logging calls (baseline egress)",
        "description": "Baseline platform allowlist entry — Cloud Logging API egress",
    },
    {
        "id": "sgb-contract-agent-telemetry",
        "url": "https://telemetry.googleapis.com",
        "displayName": "Cloud Telemetry calls (baseline egress)",
        "description": "Baseline platform allowlist entry — Cloud Telemetry API egress",
    },
    {
        "id": "sgb-contract-agent-monitoring",
        "url": "https://monitoring.googleapis.com",
        "displayName": "Cloud Monitoring calls (baseline egress)",
        "description": "Baseline platform allowlist entry — Cloud Monitoring API egress",
    },
    {
        "id": "sgb-contract-agent-storage",
        "url": "https://storage.googleapis.com",
        "displayName": "Cloud Storage API",
        "description": "Google Cloud Storage API egress for report uploads",
    },
    {
        "id": "sgb-contract-agent-iamcredentials",
        "url": "https://iamcredentials.googleapis.com",
        "displayName": "IAM Credentials Service",
        "description": "IAM Credentials API egress for signed URL generation",
    },
    {
        "id": "sgb-contract-agent-oauth2",
        "url": "https://oauth2.googleapis.com",
        "displayName": "Google OAuth2 Token Service",
        "description": "Google OAuth2 Token API egress",
    },
    {
        "id": "sgb-contract-agent-sts",
        "url": "https://sts.googleapis.com",
        "displayName": "Security Token Service",
        "description": "Google Security Token Service egress",
    },
    {
        "id": "sgb-contract-agent-googleapis",
        "url": "https://www.googleapis.com",
        "displayName": "Google APIs Root",
        "description": "Google APIs Root domain egress",
    },
    {
        "id": "sgb-contract-agent-240-0-0-2",
        "url": "https://240.0.0.2",
        "displayName": "PSC Gateway VIP",
        "description": "Private Service Connect Gateway internal VIP egress",
    },
    {
        "id": "sgb-contract-agent-mcp",
        "url": "https://legal-agent-docx-templater-mcp-wwivbulcca-ew.a.run.app",
        "displayName": "SGB Contract Agent MCP Server (Legal Agent)",
        "description": "legal-agent-docx-templater-mcp Cloud Run service",
    },
    {
        "id": "sgb-contract-agent-docx-mcp",
        "url": "https://sgb-docx-templater-mcp-wwivbulcca-ew.a.run.app",
        "displayName": "SGB Contract Agent MCP Server (Platform MCP)",
        "description": "sgb-docx-templater-mcp Cloud Run service",
    },
]


def get_token() -> str:
    return subprocess.check_output(
        ["gcloud", "auth", "print-access-token"],
        text=True,
    ).strip()


def service_exists(service_id: str, token: str) -> bool:
    url = f"{BASE_URL}/{service_id}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Goog-User-Project": "ssg-prj-agent-apps-prod",
            "Content-Type": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status == 200
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return False
        print(f"Warning checking {service_id}: {err}")
        return False


def create_service(dest: dict, token: str) -> bool:
    url = f"{BASE_URL}?serviceId={dest['id']}"
    payload = {
        "displayName": dest["displayName"],
        "description": dest["description"],
        "mcpServerSpec": {"type": "NO_SPEC"},
        "interfaces": [
            {
                "protocolBinding": "JSONRPC",
                "url": dest["url"],
            }
        ],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "X-Goog-User-Project": "ssg-prj-agent-apps-prod",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            print(f"  + Created {dest['id']} -> {dest['url']} (op: {body.get('name', 'ok')})")
            return True
    except urllib.error.HTTPError as err:
        err_msg = err.read().decode("utf-8")
        print(f"  ! Failed to create {dest['id']}: {err.code} {err_msg}")
        return False


def main():
    print(f"Syncing {len(DESTINATIONS)} services to Agent Registry in {GATEWAY_PROJECT} ({LOCATION})...")
    token = get_token()
    created = 0
    already_present = 0

    for dest in DESTINATIONS:
        if service_exists(dest["id"], token):
            print(f"  ✓ {dest['id']} already exists")
            already_present += 1
        else:
            if create_service(dest, token):
                created += 1

    print(f"\nDone: {created} created, {already_present} already present, total {len(DESTINATIONS)}.")


if __name__ == "__main__":
    main()
