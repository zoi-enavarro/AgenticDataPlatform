"""Minimal YAML reader for mcp.yaml.

Supports the subset used by mcp.yaml: nested mappings, string/list/dict lists,
inline lists ([a, b]), empty mappings ({}), quoted or bare strings, ints, floats,
booleans, and # comments. Uses the standard library only so it can run in
pipeline check steps before any pip install.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


class ManifestError(ValueError):
    """Raised when mcp.yaml parsing or structure validation fails."""


_MAP_ENTRY = re.compile(r"^[A-Za-z_][\w-]*:( |$)")


def _strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] == " "):
            return line[:i]
    return line


def _scalar(text: str, line_no: int) -> Any:
    text = text.strip()
    if not text:
        return None
    if text[0] in "\"'":
        if len(text) < 2 or text[-1] != text[0]:
            raise ManifestError(f"line {line_no}: unterminated quote in {text}")
        return text[1:-1]
    if text.startswith("["):
        if not text.endswith("]"):
            raise ManifestError(f"line {line_no}: unterminated [ list in {text}")
        inner = text[1:-1].strip()
        if not inner:
            return []
        items = []
        for part in inner.split(","):
            part_s = part.strip()
            if part_s:
                items.append(_scalar(part_s, line_no))
        return items
    if text == "{}":
        return {}
    if text.startswith("{"):
        raise ManifestError(f"line {line_no}: write mappings in block style, not {{...}}")
    lowered = text.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text


def _block(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[Any, int]:
    text = lines[i][2]
    if text == "-" or text.startswith("- "):
        return _list(lines, i, indent)
    return _map(lines, i, indent)


def _map(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while i < len(lines) and lines[i][1] == indent:
        line_no, _, text = lines[i]
        if not _MAP_ENTRY.match(text):
            raise ManifestError(f"line {line_no}: expected 'key: value', got '{text}'")
        key, _, rest = text.partition(":")
        key = key.strip()
        rest = rest.strip()
        if key in result:
            raise ManifestError(f"line {line_no}: duplicate key '{key}'")
        i += 1
        if rest:
            result[key] = _scalar(rest, line_no)
        elif i < len(lines) and lines[i][1] > indent:
            result[key], i = _block(lines, i, lines[i][1])
        elif i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
            result[key], i = _list(lines, i, indent)
        else:
            result[key] = None
    if i < len(lines) and lines[i][1] > indent:
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    return result, i


def _list(lines: list[tuple[int, int, str]], i: int, indent: int) -> tuple[list[Any], int]:
    result: list[Any] = []
    while i < len(lines) and lines[i][1] == indent and (lines[i][2] == "-" or lines[i][2].startswith("- ")):
        line_no, _, text = lines[i]
        rest = text[1:].strip()
        if not rest:
            i += 1
            if i < len(lines) and lines[i][1] > indent:
                item, i = _block(lines, i, lines[i][1])
            else:
                item = None
        elif _MAP_ENTRY.match(rest):
            lines[i] = (line_no, indent + 2, rest)
            item, i = _map(lines, i, indent + 2)
        else:
            item = _scalar(rest, line_no)
            i += 1
        result.append(item)
    return result, i


def parse_yaml_str(content: str) -> dict[str, Any]:
    lines = []
    for line_no, raw in enumerate(content.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ManifestError(f"line {line_no}: indent with spaces, not tabs")
        line = _strip_comment(raw).rstrip()
        if line.strip():
            lines.append((line_no, len(line) - len(line.lstrip(" ")), line.strip()))
    if not lines:
        return {}
    value, i = _block(lines, 0, lines[0][1])
    if i != len(lines):
        raise ManifestError(f"line {lines[i][0]}: unexpected indentation")
    if not isinstance(value, dict):
        raise ManifestError("top level must be a mapping")
    return value


def read_manifest(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    return parse_yaml_str(text)


def manifest_path(mcp_dir: Path) -> Path:
    return mcp_dir / "mcp.yaml"
