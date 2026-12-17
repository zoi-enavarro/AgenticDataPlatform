#!/usr/bin/env python3
"""Batch renders Zoi C4 and ERD Mermaid diagrams for SGB Handover Documentation.

Supports rendering all diagrams or specific packages / diagram names.
Dynamically resolves Mermaid CLI (mmdc / npx), theme files, puppeteer config, and workspace root.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

DIAGRAM_NAMES = [
    "c4_00_platform_system_context",
    "c4_01_gcp_topology_container",
    "c4_02_cicd_pipeline_container",
    "c4_02_ado_cicd_pipeline_sequence",
    "c4_03_bq_governance_container",
    "c4_04_agent_mcp_platform_container",
    "c4_04_agent_runtime_component",
    "c4_05_data_platform_container",
    "c4_05_data_platform_component",
    "c4_05_data_platform_erd",
]

PACKAGE_TO_DIAGRAMS = {
    "00": ["c4_00_platform_system_context"],
    "01": ["c4_01_gcp_topology_container"],
    "02": ["c4_02_cicd_pipeline_container", "c4_02_ado_cicd_pipeline_sequence"],
    "03": ["c4_03_bq_governance_container"],
    "04": ["c4_04_agent_mcp_platform_container", "c4_04_agent_runtime_component"],
    "05": ["c4_05_data_platform_container", "c4_05_data_platform_component", "c4_05_data_platform_erd"],
}


def find_workspace_root() -> Path:
    """Dynamically locate the workspace root containing docs/handover or sgb-dp-* repos."""
    cwd = Path.cwd().resolve()
    for candidate in [cwd, *cwd.parents]:
        if (candidate / "docs" / "handover").is_dir() or (
            (candidate / "sgb-dp-platform").is_dir() and (candidate / "sgb-dp-agents").is_dir()
        ):
            return candidate
    return cwd


def find_mmdc() -> List[str]:
    """Find the Mermaid CLI binary or fallback to npx runner."""
    custom_bin = os.environ.get("MMDC_BIN")
    if custom_bin and os.path.isfile(custom_bin) and os.access(custom_bin, os.X_OK):
        return [custom_bin]

    which_mmdc = shutil.which("mmdc")
    if which_mmdc:
        return [which_mmdc]

    # Search common npm/npx cache directories in user home
    home = Path.home()
    for candidate in sorted(home.glob(".npm/_npx/*/node_modules/.bin/mmdc"), reverse=True):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return [str(candidate)]

    which_npx = shutil.which("npx")
    if which_npx:
        return [which_npx, "-y", "@mermaid-js/mermaid-cli"]

    raise FileNotFoundError("Could not locate mmdc or npx in PATH or home directory.")


def find_theme_json() -> Optional[Path]:
    """Locate the Zoi Mermaid theme configuration."""
    custom_theme = os.environ.get("MERMAID_THEME_JSON")
    if custom_theme and Path(custom_theme).is_file():
        return Path(custom_theme)

    candidates = [
        Path(__file__).resolve().parent.parent / "assets" / "mermaid-zoi-theme.json",
        Path.home() / ".gemini" / "config" / "skills" / "zoi-docx" / "assets" / "mermaid-zoi-theme.json",
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def find_puppeteer_config() -> Optional[Path]:
    """Locate the headless Puppeteer config ensuring pipe mode & sandboxing support."""
    custom_config = os.environ.get("PUPPETEER_CONFIG")
    if custom_config and Path(custom_config).is_file():
        return Path(custom_config)

    skill_config = Path(__file__).resolve().parent.parent / "assets" / "puppeteer-config.json"
    if skill_config.is_file():
        return skill_config

    return None


def render_diagram(
    diag_name: str,
    diag_dir: Path,
    mmdc_cmd: List[str],
    theme_path: Optional[Path],
    puppeteer_cfg: Optional[Path],
) -> bool:
    mmd_path = diag_dir / f"{diag_name}.mmd"
    png_path = diag_dir / f"{diag_name}.png"

    if not mmd_path.exists():
        print(f"Error: {mmd_path} does not exist.")
        return False

    cmd = list(mmdc_cmd) + [
        "-i", str(mmd_path),
        "-o", str(png_path),
        "-s", "2",
        "-b", "white",
    ]
    if puppeteer_cfg and puppeteer_cfg.is_file():
        cmd += ["-p", str(puppeteer_cfg)]
    if theme_path and theme_path.is_file():
        cmd += ["-c", str(theme_path)]

    print(f"Rendering {diag_name}.mmd -> {diag_name}.png ...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not png_path.exists() or png_path.stat().st_size == 0:
        print(f"Failed to render {diag_name}: exit code {res.returncode}")
        if res.stderr:
            print(res.stderr)
        elif res.stdout:
            print(res.stdout)
        return False

    print(f"Rendered {diag_name}.png ({png_path.stat().st_size:,} bytes)")
    return True


def resolve_diagram_targets(targets: List[str]) -> List[str]:
    """Resolve package numbers (e.g. '01') or diagram names to full diagram list."""
    if not targets or "all" in [t.lower() for t in targets]:
        return DIAGRAM_NAMES

    resolved: List[str] = []
    for t in targets:
        clean = t.strip().lower()
        if clean in PACKAGE_TO_DIAGRAMS:
            resolved.extend(PACKAGE_TO_DIAGRAMS[clean])
        else:
            base = t.replace(".mmd", "").replace(".png", "").strip()
            if base in DIAGRAM_NAMES:
                resolved.append(base)
            else:
                matched = [d for d in DIAGRAM_NAMES if base in d]
                if matched:
                    resolved.extend(matched)
                else:
                    print(f"Warning: Unknown diagram target '{t}'")
    return list(dict.fromkeys(resolved))


def main():
    parser = argparse.ArgumentParser(description="Render Mermaid C4/ERD diagrams for SGB Handover Documentation")
    parser.add_argument("targets", nargs="*", help="Optional package numbers ('00'-'05') or diagram names. Default: all.")
    parser.add_argument("--dir", type=str, default=None, help="Path to diagrams directory (defaults to docs/handover/sprint-1-2/diagrams)")
    args = parser.parse_args()

    workspace_root = find_workspace_root()
    if args.dir:
        diag_dir = Path(args.dir).resolve()
    else:
        diag_dir = workspace_root / "docs" / "handover" / "sprint-1-2" / "diagrams"

    if not diag_dir.exists():
        diag_dir.mkdir(parents=True, exist_ok=True)

    try:
        mmdc_cmd = find_mmdc()
    except Exception as e:
        print(f"Error finding mmdc: {e}")
        sys.exit(1)

    theme_path = find_theme_json()
    puppeteer_cfg = find_puppeteer_config()

    if theme_path:
        print(f"Using Zoi Mermaid theme: {theme_path}")
    if puppeteer_cfg:
        print(f"Using Puppeteer config: {puppeteer_cfg}")

    to_render = resolve_diagram_targets(args.targets)
    if not to_render:
        print("No valid diagram targets found.")
        sys.exit(1)

    print(f"Rendering {len(to_render)} diagram(s) into {diag_dir}...")
    all_ok = True
    for name in to_render:
        ok = render_diagram(name, diag_dir, mmdc_cmd, theme_path, puppeteer_cfg)
        if not ok:
            all_ok = False

    if not all_ok:
        print("\nSome diagrams failed to render.")
        sys.exit(1)

    print(f"\nSuccessfully rendered {len(to_render)} diagram(s).")


if __name__ == "__main__":
    main()
