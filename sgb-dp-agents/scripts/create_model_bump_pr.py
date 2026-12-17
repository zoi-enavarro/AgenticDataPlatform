"""Azure DevOps Pull Request creation utility for automated model bump workflows.

Standard library only.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Optional


def create_azure_pr(
    title: str,
    description: str,
    source_branch: str,
    target_branch: str = "main",
    is_draft: bool = False,
) -> int:
    """Create an Azure DevOps Git Pull Request using the Azure DevOps REST API (v7.1).

    Environment variables expected:
      - SYSTEM_COLLECTIONURI (e.g. 'https://dev.azure.com/my-org/')
      - SYSTEM_TEAMPROJECT (e.g. 'my-project')
      - BUILD_REPOSITORY_ID (e.g. repo GUID or repo name)
      - SYSTEM_ACCESSTOKEN (OAuth / PAT bearer token)

    If required credentials or repository ID are not set (e.g. running locally
    outside an Azure DevOps pipeline), prints an informative message and exits 0 cleanly.
    """
    collection_uri = os.environ.get("SYSTEM_COLLECTIONURI", "").strip()
    project = os.environ.get("SYSTEM_TEAMPROJECT", "").strip()
    repo_id = os.environ.get("BUILD_REPOSITORY_ID", "").strip()
    access_token = os.environ.get("SYSTEM_ACCESSTOKEN", "").strip()

    if not collection_uri or not repo_id or not access_token:
        missing = []
        if not collection_uri:
            missing.append("SYSTEM_COLLECTIONURI")
        if not repo_id:
            missing.append("BUILD_REPOSITORY_ID")
        if not access_token:
            missing.append("SYSTEM_ACCESSTOKEN")
        print(
            f"[INFO] Azure DevOps environment variables missing ({', '.join(missing)}). "
            "Skipping PR creation (local / dry-run execution)."
        )
        return 0

    # Ensure collection_uri ends with trailing slash
    if not collection_uri.endswith("/"):
        collection_uri += "/"

    # Normalize branch ref formats: refs/heads/<branch>
    source_ref = (
        source_branch
        if source_branch.startswith("refs/")
        else f"refs/heads/{source_branch}"
    )
    target_ref = (
        target_branch
        if target_branch.startswith("refs/")
        else f"refs/heads/{target_branch}"
    )

    url_project_part = f"{project}/" if project else ""
    url = f"{collection_uri}{url_project_part}_apis/git/repositories/{repo_id}/pullrequests?api-version=7.1"

    payload = {
        "sourceRefName": source_ref,
        "targetRefName": target_ref,
        "title": title,
        "description": description,
        "isDraft": is_draft,
    }

    data = json.dumps(payload).encode("utf-8")

    # Azure DevOps supports Bearer or Basic token auth for OAuth tokens / PAT
    # Using Bearer authentication with SYSTEM_ACCESSTOKEN
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}",
        },
    )

    print(f"Creating Azure DevOps PR: '{title}' ({source_ref} -> {target_ref})...")
    try:
        with urllib.request.urlopen(req) as resp:
            resp_body = resp.read().decode("utf-8")
            pr_data = json.loads(resp_body)
            pr_id = pr_data.get("pullRequestId")
            pr_url = (
                pr_data.get("url")
                or pr_data.get("_links", {}).get("web", {}).get("href")
            )
            print(f"Successfully created Pull Request #{pr_id}: {pr_url}")
            return 0
    except urllib.error.HTTPError as err:
        err_msg = err.read().decode("utf-8", errors="replace")
        print(
            f"Error creating Azure DevOps PR (HTTP {err.code}): {err_msg}",
            file=sys.stderr,
        )
        return 1
    except Exception as err:
        print(f"Unexpected error creating PR: {err}", file=sys.stderr)
        return 1


def main(argv: Optional[list[str]] = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) < 3:
        print(
            'Usage: python3 scripts/create_model_bump_pr.py "<title>" "<description>" "<source_branch>" ["<is_draft>"]',
            file=sys.stderr,
        )
        return 1

    title = args[0]
    description = args[1]
    source_branch = args[2]
    is_draft = False
    if len(args) >= 4:
        is_draft = args[3].lower() in ("true", "1", "yes")

    return create_azure_pr(
        title=title,
        description=description,
        source_branch=source_branch,
        target_branch="main",
        is_draft=is_draft,
    )


if __name__ == "__main__":
    sys.exit(main())
