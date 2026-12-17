#!/usr/bin/env python3
"""
Antigravity SDLC Harness Runner for SGB Agentic Data and AI Platform.
Provides environment checks, workstream status, and ticket validation according to SGB-DP standards.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config.json"

def load_config():
    if not CONFIG_PATH.exists():
        print(f"Error: Config file not found at {CONFIG_PATH}")
        sys.exit(1)
    with open(CONFIG_PATH, "r") as f:
        return json.load(f)

def run_command(cmd, check=True):
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"Command failed with exit code {res.returncode}")
    return res.stdout.strip()

def check_prerequisites():
    print("Checking SGB Agentic Platform prerequisites...")
    all_ok = True

    # 1. Node.js (for Azure DevOps MCP)
    try:
        node_ver = run_command(["node", "--version"])
        print(f"  [✓] Node.js: {node_ver}")
    except Exception:
        print("  [!] Node.js not found in PATH (required for azure-devops MCP).")
        all_ok = False

    # 2. Azure CLI or Azure DevOps credentials
    try:
        az_account = run_command(["az", "account", "show", "--query", "name", "-o", "tsv"])
        print(f"  [✓] Azure CLI authenticated: {az_account}")
    except Exception:
        print("  [!] Azure CLI (az) not authenticated. Run 'az login --allow-no-subscriptions' to enable azure-devops MCP.")

    # 3. Terraform CLI
    try:
        tf_ver = run_command(["terraform", "-version"]).split("\n")[0]
        print(f"  [✓] Terraform: {tf_ver}")
    except Exception as e:
        print(f"  [!] Terraform CLI check: {e}")

    # 4. Google ADC
    try:
        res = subprocess.run(
            ["gcloud", "auth", "application-default", "print-access-token"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        if res.returncode == 0:
            print("  [✓] GCP Application Default Credentials active.")
        else:
            print("  [!] GCP ADC not active. Run 'gcloud auth application-default login' for BigQuery/GCP access.")
    except Exception:
        print("  [!] gcloud CLI not found.")

    return all_ok

def show_workstreams(config, sprint=None):
    print("\n================================================================================")
    print(f"  SGB-SMIT Agentic Platform Workstreams: {config['project']['name']}")
    print("================================================================================\n")
    
    ws_data = config.get("workstreams", {})
    for ws_id, ws_info in ws_data.items():
        active = ws_info.get("active_sprints", [])
        if sprint and sprint not in active:
            continue
        print(f"[{ws_id}] {ws_info['name']}")
        print(f"  Owner:          {ws_info['owner']}")
        print(f"  Primary Agent:  {ws_info['primary_agent']}")
        print(f"  Active Sprints: {', '.join(active)}")
        print()

def validate_title(config, title):
    prefix = config["project"]["prefix"]
    areas = config.get("areas", [])
    area_pattern = "|".join([re.escape(a) for a in areas])
    pattern = rf"^{re.escape(prefix)}\[(?:{area_pattern})\]\s+.+$"

    if re.match(pattern, title):
        print(f"[✓] Title complies with standard: '{title}'")
        return True
    else:
        print(f"[✗] Title does NOT comply with standard: '{title}'")
        print(f"    Expected format: '{prefix}[<Area>] <Title>'")
        print(f"    Allowed areas: {', '.join(areas)}")
        return False

def validate_task_file(file_path):
    path = Path(file_path)
    if not path.exists():
        print(f"Error: File not found: {file_path}")
        return False

    content = path.read_text(encoding="utf-8")
    required_sections = ["Business Need", "To Do", "Definition of Done"]
    missing = [sec for sec in required_sections if sec.lower() not in content.lower()]

    if not missing:
        print(f"[✓] Task file '{file_path}' contains all required sections.")
        return True
    else:
        print(f"[✗] Task file '{file_path}' is missing sections: {', '.join(missing)}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Antigravity SDLC Harness Loop for SGB Platform")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("check", help="Check prerequisites (Node.js, Terraform, gcloud, Azure)")
    
    ws_parser = subparsers.add_parser("workstreams", help="List workstreams and agent assignments")
    ws_parser.add_argument("--sprint", help="Filter by sprint (e.g. 'Sprint 1')")

    title_parser = subparsers.add_parser("validate-title", help="Validate a work item title")
    title_parser.add_argument("title", help="Title to validate, e.g. '[SGB-DP][BigQuery] Create Datasets'")

    task_parser = subparsers.add_parser("validate-task", help="Validate task description markdown file")
    task_parser.add_argument("file", help="Path to markdown file containing task description")

    args = parser.parse_args()
    config = load_config()

    if args.command == "check":
        check_prerequisites()
    elif args.command == "workstreams":
        show_workstreams(config, args.sprint)
    elif args.command == "validate-title":
        valid = validate_title(config, args.title)
        sys.exit(0 if valid else 1)
    elif args.command == "validate-task":
        valid = validate_task_file(args.file)
        sys.exit(0 if valid else 1)
    else:
        show_workstreams(config)

if __name__ == "__main__":
    main()
