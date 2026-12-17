import datetime
import sys
import yaml
from pathlib import Path

def main():
    root_dir = Path(__file__).resolve().parent.parent
    agents_dir = root_dir / "agents"
    docs_dir = root_dir / "docs"
    docs_dir.mkdir(exist_ok=True)
    catalog_path = docs_dir / "agent-catalog.md"

    agents = []
    if agents_dir.is_dir():
        for agent_dir in sorted(agents_dir.iterdir()):
            if agent_dir.is_dir():
                manifest_path = agent_dir / "agent.yaml"
                if manifest_path.is_file():
                    with open(manifest_path, "r", encoding="utf-8") as f:
                        data = yaml.safe_load(f)
                        if data:
                            agents.append(data)

    lines = []
    lines.append("---")
    lines.append("title: \"Agent Fleet Catalog\"")
    lines.append("type: catalog")
    lines.append("status: active")
    lines.append("generated: true")
    lines.append(f"stale_after: \"{(datetime.date.today() + datetime.timedelta(days=90)).isoformat()}\"")
    lines.append("---")
    lines.append("")
    lines.append("# Agent Fleet Catalog")
    lines.append("")
    lines.append("## Executive Overview")
    lines.append("This document provides a consolidated view of all active agents in the SGB platform fleet. It includes routing IDs, assigned business units, component tool registries, and predefined system interaction prompts.")
    lines.append("")
    lines.append("## Fleet Summary")
    lines.append("| Agent Name | Display ID | Department | BUs | Owner | Cloud Run Engine | Gateway Posture |")
    lines.append("|---|---|---|---|---|---|---|")
    
    for a in agents:
        name = a.get("name", "")
        display_id = a.get("agent_id", "")
        dept = a.get("department", "")
        bus = ", ".join(a.get("business_units", []))
        owner = a.get("owner", "")
        
        # Engine from prod live if available, else dev live
        engine = "N/A"
        posture = "N/A"
        envs = a.get("environments") or {}
        prod = (envs.get("prod") or {}).get("live") or {}
        if prod and prod.get("engine"):
            engine = prod.get("engine")
            posture = str(prod.get("gateway_attached", "N/A"))
        else:
            dev = (envs.get("dev") or {}).get("live") or {}
            if dev and dev.get("engine"):
                engine = dev.get("engine") + " (dev)"
                posture = str(dev.get("gateway_attached", "N/A")) + " (dev)"
        
        lines.append(f"| {name} | {display_id} | {dept} | {bus} | {owner} | {engine} | {posture} |")
        
    lines.append("")
    lines.append("## Tool Inventories")
    for a in agents:
        name = a.get("name", "")
        tools = a.get("tools") or {}
        own = tools.get("own") or []
        mcp = [t.get("name") for t in tools.get("mcp") or []]
        
        lines.append(f"### {name}")
        if own:
            lines.append("- **Native Tools**: " + ", ".join(own))
        if mcp:
            lines.append("- **MCP Servers**: " + ", ".join(mcp))
        if not own and not mcp:
            lines.append("- *No tools configured.*")
        lines.append("")
        
    lines.append("## Starter Prompts & Placeholder Text")
    for a in agents:
        name = a.get("name", "")
        placeholder = a.get("placeholder_text", "N/A")
        prompts = a.get("starter_prompts", [])
        lines.append(f"### {name}")
        lines.append(f"**Placeholder Text**: `{placeholder}`")
        if prompts:
            lines.append("**Starter Prompts**:")
            for p in prompts:
                lines.append(f"- {p}")
        lines.append("")
        
    with open(catalog_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        
    print(f"Generated {catalog_path}")

if __name__ == "__main__":
    main()
