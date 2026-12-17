#!/usr/bin/env python3
"""Acceptance test script for the deployed SGB Contract Review Agent Reasoning Engine instance.

Queries the reasoning engine on Vertex AI Agent Runtime to verify live agent responses.
"""

import json
import os
import subprocess
import sys
import vertexai
from vertexai.preview import reasoning_engines

PROJECT_ID = "ssg-prj-agents-dev"
_METADATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deployment_metadata.json")


def _resource_name() -> str:
    return os.environ.get("REASONING_ENGINE") or json.load(open(_METADATA))["remote_agent_runtime_id"]


def main():
    RESOURCE_NAME = _resource_name()
    LOCATION = RESOURCE_NAME.split("/locations/")[1].split("/")[0]
    print(f"Initializing Vertex AI SDK for project {PROJECT_ID} ({LOCATION})...")

    # Set authentication token if obtainable via gcloud
    credentials = None
    try:
        token = subprocess.check_output(
            ["gcloud", "auth", "print-access-token"],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        if token:
            os.environ["CLOUDSDK_AUTH_ACCESS_TOKEN"] = token
            from google.oauth2.credentials import Credentials
            credentials = Credentials(token)
            print("Successfully refreshed access token and created Credentials object.")
    except Exception as e:
        print(f"Note: Could not run 'gcloud auth print-access-token' directly ({e}). Using existing environment credentials.")

    vertexai.init(project=PROJECT_ID, location=LOCATION, credentials=credentials)

    print(f"Connecting to Reasoning Engine: {RESOURCE_NAME}")
    agent = reasoning_engines.ReasoningEngine(RESOURCE_NAME)

    query_text = "Hello! Please identify yourself, describe your primary role, and list your key contract review capabilities."
    print(f"\nSending query: '{query_text}'")
    print("-" * 60)

    try:
        response = agent.query(input=query_text)
        print("Received response from Agent Reasoning Engine:\n")
        if isinstance(response, dict) and "output" in response:
            print(response["output"])
        else:
            print(response)
        print("-" * 60)
        print("\nSUCCESS: Agent Runtime instance responded cleanly and verified active.")
    except Exception as err:
        print(f"\nERROR: Failed to query Agent Reasoning Engine: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
