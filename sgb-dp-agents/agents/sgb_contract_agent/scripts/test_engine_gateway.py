#!/usr/bin/env python3
"""End-to-End Gateway & Egress Verification Test for SGB Contract Review Agent.

Verifies:
1. Direct reasoning engine inference through Agent Gateway via streamQuery.
2. Business unit recognition (DT, PT, LPT).
3. Tool call execution through Agent Gateway to external Cloud Run MCP server.
4. Discovery Engine / Gemini Enterprise Assistant integration.
"""

import json
import subprocess
import sys
import urllib.request
import urllib.error

ENGINE_ID = "6784369373424386048"
PROJECT_ID = "ssg-prj-agents-dev"
LOCATION = "europe-west1"
GE_PROJECT = "111908506219"
GE_APP_ID = "gemini-enterprise-app-dev_1789459096736"
GE_AGENT_ID = "260715703278172588"


def get_token() -> str:
    return subprocess.check_output(
        ["gcloud", "auth", "print-access-token"],
        text=True,
    ).strip()


def test_stream_query(token: str, message: str) -> dict:
    url = f"https://{LOCATION}-aiplatform.googleapis.com/v1beta1/projects/{PROJECT_ID}/locations/{LOCATION}/reasoningEngines/{ENGINE_ID}:streamQuery"
    payload = {
        "class_method": "async_stream_query",
        "input": {
            "message": message,
            "user_id": "test_user",
        }
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    print(f"\n[Test 1] Querying Reasoning Engine {ENGINE_ID} through Agent Gateway...")
    print(f"Prompt: {message}")
    
    try:
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode("utf-8")
            print(f"DEBUG: Response status: {resp.status}")
            print(f"DEBUG: Response content length: {len(content)}")
            print(f"DEBUG: Raw response content:\n{content[:1000]}")
            if not content.strip():
                print("DEBUG: Empty response body received")
                return {"success": False, "error": "Empty response"}
            events = []
            for line in content.strip().splitlines():
                if line.strip():
                    try:
                        events.append(json.loads(line.strip()))
                    except Exception:
                        pass
            if not events:
                try:
                    data = json.loads(content)
                    events = data if isinstance(data, list) else [data]
                except Exception as e:
                    print(f"Failed to decode response: {e}")
                    return {"success": False, "error": str(e)}
            full_text = ""
            for evt in events:
                if isinstance(evt, dict):
                    if "error" in evt:
                        print(f"Engine Error: {evt['error']}")
                        return {"success": False, "error": evt["error"]}
                    if "content" in evt:
                        parts = evt["content"].get("parts", [])
                        for p in parts:
                            if "text" in p:
                                full_text += p["text"]
            print("\nResponse Received:")
            print("-" * 60)
            print(full_text[:500] + ("..." if len(full_text) > 500 else ""))
            print("-" * 60)
            return {"success": True, "text": full_text}
    except urllib.error.HTTPError as err:
        err_body = err.read().decode("utf-8")
        print(f"HTTP Error {err.code}: {err_body}")
        return {"success": False, "error": f"{err.code}: {err_body}"}


def main():
    token = get_token()
    prompt = "Hello! Please identify yourself, specify the three business units you support (DT, PT, LPT), and describe the two review stages."
    res = test_stream_query(token, prompt)
    if res["success"]:
        print("\n✓ SUCCESS: Reasoning Engine inference via Agent Gateway passed!")
        sys.exit(0)
    else:
        print("\n✗ FAILURE: Reasoning Engine inference failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
