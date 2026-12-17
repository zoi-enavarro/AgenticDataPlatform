#!/usr/bin/env python3
"""Reads agents/*/agent.yaml and emits agent_registry.auto.tfvars.json for the
agent-registry Terraform module (AB#53557 / Task #55568). Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
AGENTS_DIR = ROOT / "agents"
OUT_PATH = ROOT / "infra" / "terraform" / "environments" / "agent-runtime" / "agent_registry.auto.tfvars.json"
IAM_OUT_PATH = ROOT / "infra" / "terraform" / "environments" / "agent-runtime" / "agent_iam.auto.tfvars.json"


_MCP_ENTRY = re.compile(
    r"-\s*name:\s*(?P<name>\S+)\s*\n"
    r"\s*version:.*\n"
    r"\s*env_var:\s*(?P<env_var>\S+)"
    r"(?:\s*\n\s*fqdn:\s*(?P<fqdn>\S+))?"
)
_API_ENTRY = re.compile(
    r"-\s*name:\s*(?P<name>\S+)\s*\n"
    r"\s*spec:\s*(?P<spec>\S+)"
    r"(?:\s*\n\s*fqdn:\s*(?P<fqdn>\S+))?"
)


def _read_tools_block(text: str, key: str) -> str:
    match = re.search(rf"^  {key}:\n((?:    .*\n?)*)", text, re.M)
    return match.group(1) if match else ""


def extract_agent_egress_hostnames(agents_dir: Path) -> list[str]:
    """Extract deduplicated egress_hostnames across all agents/*/agent.yaml manifests."""
    seen: set[str] = set()
    ordered: list[str] = []
    for agent_dir in sorted(p for p in agents_dir.iterdir() if p.is_dir()):
        manifest = agent_dir / "agent.yaml"
        if not manifest.is_file():
            continue
        text = manifest.read_text(encoding="utf-8")
        match = re.search(r"^egress_hostnames:\n((?:  -\s*\S+.*\n?)*)", text, re.M)
        if not match:
            continue
        for item_match in re.finditer(r"^\s*-\s*(\S+)", match.group(1), re.M):
            host = item_match.group(1).strip("\"'")
            if host and host not in seen:
                seen.add(host)
                ordered.append(host)
    return ordered


def _resolve_env_fqdn(agent_dir: Path, env: str | None, env_var: str) -> str:
    """Resolve bare hostname from agents/<name>/deploy/<env>.env for env_var when present."""
    if not env or not env_var:
        return ""
    env_file = agent_dir / "deploy" / f"{env}.env"
    if not env_file.is_file():
        return ""
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == env_var:
            val = v.strip().strip("\"'")
            parsed = urlparse(val if "://" in val else f"https://{val}")
            if parsed.hostname:
                return parsed.hostname
    return ""


def extract_agent_services(agents_dir: Path, env: str | None = None) -> list[dict[str, str]]:
    services: list[dict[str, str]] = []
    for agent_dir in sorted(p for p in agents_dir.iterdir() if p.is_dir()):
        manifest = agent_dir / "agent.yaml"
        if not manifest.is_file():
            continue
        text = manifest.read_text(encoding="utf-8")
        name_match = re.search(r"^name:\s*(\S+)", text, re.M)
        agent_name = name_match.group(1) if name_match else agent_dir.name
        display_match = re.search(r"^display_name:\s*(\S+)", text, re.M)
        service_prefix = display_match.group(1) if display_match else agent_name

        mcp_block = _read_tools_block(text, "mcp")
        for m in _MCP_ENTRY.finditer(mcp_block):
            mcp_name = m.group("name")
            env_var = m.group("env_var")
            manifest_fqdn = (m.group("fqdn") or "").strip("\"'")
            env_fqdn = _resolve_env_fqdn(agent_dir, env, env_var)
            fqdn = env_fqdn or manifest_fqdn
            entry: dict[str, str] = {
                "agent_name": agent_name,
                "service_name": f"catalog-{service_prefix}-{mcp_name}" if display_match else f"catalog-{agent_name}-{mcp_name}",
                "protocol": "JSONRPC",
                "env_var": env_var,
            }
            if fqdn:
                entry["fqdn"] = fqdn
            services.append(entry)

        api_block = _read_tools_block(text, "apis")
        for m in _API_ENTRY.finditer(api_block):
            api_name = m.group("name")
            fqdn = (m.group("fqdn") or "").strip("\"'")
            entry = {
                "agent_name": agent_name,
                "service_name": f"catalog-{service_prefix}-{api_name}" if display_match else f"catalog-{agent_name}-{api_name}",
                "protocol": "HTTP_JSON",
                "env_var": "",
            }
            if fqdn:
                entry["fqdn"] = fqdn
            services.append(entry)
    return services


def extract_agent_iam_bindings(agents_dir: Path) -> list[dict[str, str]]:
    bindings: list[dict[str, str]] = []
    for agent_dir in sorted(p for p in agents_dir.iterdir() if p.is_dir()):
        manifest = agent_dir / "agent.yaml"
        if not manifest.is_file():
            continue
        text = manifest.read_text(encoding="utf-8")
        name_match = re.search(r"^name:\s*(\S+)", text, re.M)
        owner_match = re.search(r"^owner:\s*(\S+)", text, re.M)
        user_group_match = re.search(r"^user_group:\s*(\S+)", text, re.M)
        if not (name_match and owner_match and user_group_match):
            continue
        bindings.append(
            {
                "agent_name": name_match.group(1),
                "owner_group": owner_match.group(1),
                "user_group": user_group_match.group(1),
            }
        )
    return bindings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Agent Registry tfvars from agents/*/agent.yaml")
    parser.add_argument(
        "--env",
        choices=("dev", "prod"),
        default=None,
        help="Optional target environment (dev or prod) to resolve MCP FQDNs from agents/*/deploy/<env>.env",
    )
    args = parser.parse_args(argv)

    services = extract_agent_services(AGENTS_DIR, env=args.env)
    egress_hostnames = extract_agent_egress_hostnames(AGENTS_DIR)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps(
            {
                "agent_services": services,
                "egress_hostnames": egress_hostnames,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"Wrote {len(services)} agent service entries and {len(egress_hostnames)} egress hostnames to {OUT_PATH}"
    )

    bindings = extract_agent_iam_bindings(AGENTS_DIR)
    IAM_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    IAM_OUT_PATH.write_text(json.dumps({"agent_iam_bindings": bindings}, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(bindings)} agent IAM bindings to {IAM_OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
