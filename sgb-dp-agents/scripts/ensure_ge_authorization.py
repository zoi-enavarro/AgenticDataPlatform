#!/usr/bin/env python3
"""Synchronizes the Discovery Engine OAuth authorization resource with the
canonical offline-consent parameters (AB#53841/#53845). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
from urllib.parse import quote, urlencode
import urllib.request
from typing import Any

DEFAULT_AUTH_ID = "sgb-ge-user-auth"
DEFAULT_OAUTH_SECRET = "ge-oauth-client"
DEFAULT_REDIRECT_URI = "https://vertexaisearch.cloud.google.com/oauth-redirect"

# What the connected user's token may be used for. Access itself is still decided by IAM
# on each resource (e.g. the agent's output bucket grants its grp-sgb-* user group).
GE_USER_SCOPES = (
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/devstorage.read_write",
)


def build_authorization_url(
    *, project: str, location: str, auth_id: str | None = None
) -> str:
    base = (
        f"https://{location}-discoveryengine.googleapis.com/v1alpha/projects/{project}"
        f"/locations/{location}/authorizations"
    )
    if auth_id:
        return f"{base}/{auth_id}"
    return base


def flat_oauth_client(raw: dict[str, Any]) -> dict[str, Any]:
    """Flatten Google OAuth client JSON (`web` / `installed`) or flat dict."""
    if isinstance(raw.get("web"), dict):
        return raw["web"]
    if isinstance(raw.get("installed"), dict):
        return raw["installed"]
    return raw


def build_oauth_payload(
    *,
    client_id: str,
    client_secret: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    auth_uri_base: str = "https://accounts.google.com/o/oauth2/v2/auth",
    token_uri: str = "https://oauth2.googleapis.com/token",
) -> dict[str, Any]:
    auth_uri = (
        f"{auth_uri_base}"
        f"?client_id={quote(client_id, safe='')}"
        f"&redirect_uri={quote(redirect_uri, safe='')}"
        f"&access_type=offline&prompt=consent&response_type=code"
        f"&scope={quote(' '.join(GE_USER_SCOPES), safe='')}"
    )
    return {
        "serverSideOauth2": {
            "clientId": client_id,
            "clientSecret": client_secret,
            "authorizationUri": auth_uri,
            "tokenUri": token_uri,
        }
    }


def _gcloud_access_token() -> str:
    for cmd in (
        ["gcloud", "auth", "print-access-token"],
        ["gcloud", "auth", "application-default", "print-access-token"],
    ):
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    raise RuntimeError("Failed to obtain access token via gcloud auth")


def _fetch_secret(secret_name: str, project: str) -> str:
    result = subprocess.run(
        [
            "gcloud", "secrets", "versions", "access", "latest",
            f"--secret={secret_name}", f"--project={project}",
        ],
        capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def _http_request(
    method: str,
    url: str,
    token: str,
    body: dict[str, Any] | None = None,
    quota_project: str | None = None,
) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Content-Type", "application/json")
    if quota_project:
        request.add_header("X-Goog-User-Project", quota_project)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def _http_patch(url: str, token: str, body: dict[str, Any]) -> tuple[int, str]:
    return _http_request("PATCH", url, token, body)


def ensure_authorization(
    *,
    project: str,
    location: str,
    auth_id: str,
    token: str,
    payload: dict[str, Any],
) -> tuple[int, str]:
    """Create (POST on 404) or update (PATCH on 200) the Discovery Engine authorization resource."""
    collection_url = build_authorization_url(project=project, location=location)
    resource_url = build_authorization_url(project=project, location=location, auth_id=auth_id)

    status, body = _http_request("GET", resource_url, token, quota_project=project)
    if status == 404:
        create_url = f"{collection_url}?{urlencode({'authorizationId': auth_id})}"
        return _http_request("POST", create_url, token, payload, quota_project=project)
    if status >= 400:
        return status, body

    patch_url = f"{resource_url}?{urlencode({'updateMask': 'serverSideOauth2'})}"
    return _http_request("PATCH", patch_url, token, payload, quota_project=project)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--location", default="eu")
    parser.add_argument("--auth-id", default=DEFAULT_AUTH_ID)
    parser.add_argument("--oauth-secret", default=DEFAULT_OAUTH_SECRET)
    parser.add_argument("--client-id-secret", default=None)
    parser.add_argument("--client-secret-name", default=None)
    args = parser.parse_args(argv)

    token = _gcloud_access_token()

    if args.client_id_secret and args.client_secret_name:
        client_id = _fetch_secret(args.client_id_secret, args.project)
        client_secret = _fetch_secret(args.client_secret_name, args.project)
        payload = build_oauth_payload(client_id=client_id, client_secret=client_secret)
        url = build_authorization_url(project=args.project, location=args.location)
        status, body = _http_patch(url, token, payload)
    else:
        raw_secret = _fetch_secret(args.oauth_secret, args.project)
        client_cfg = flat_oauth_client(json.loads(raw_secret))
        client_id = str(client_cfg.get("client_id") or "").strip()
        client_secret = str(client_cfg.get("client_secret") or "").strip()
        if not client_id or not client_secret:
            print(
                f"ensure_ge_authorization: secret '{args.oauth_secret}' missing client_id or client_secret",
                file=sys.stderr,
            )
            return 1
        token_uri = str(client_cfg.get("token_uri") or "https://oauth2.googleapis.com/token").strip()
        payload = build_oauth_payload(
            client_id=client_id,
            client_secret=client_secret,
            token_uri=token_uri,
        )
        status, body = ensure_authorization(
            project=args.project,
            location=args.location,
            auth_id=args.auth_id,
            token=token,
            payload=payload,
        )

    if status >= 400:
        print(f"ensure_ge_authorization: sync failed ({status}): {body}", file=sys.stderr)
        return 1
    print(f"ensure_ge_authorization: authorization '{args.auth_id}' synced for {args.project}/{args.location}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
