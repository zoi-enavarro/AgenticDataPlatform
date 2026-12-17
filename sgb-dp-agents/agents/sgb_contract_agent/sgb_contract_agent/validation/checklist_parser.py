"""Parse checklist Nr. values out of BU checklist markdown."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

_KNOWLEDGE = Path(__file__).parent.parent / "knowledge"
_REGISTRY_PATH = _KNOWLEDGE / "bu_registry.yaml"

_SEPARATOR_RE = re.compile(r"^[-:\s]+$")
_FLAG_PREFIX_RE = re.compile(r"^🟧\s*")


def clean_nr(cell: str) -> str:
    """Clean flag prefix, bold markdown markup, and surrounding whitespace from Nr cell."""
    cell = cell.strip()
    cell = re.sub(r"^\*+|\*+$", "", cell).strip()
    cell = _FLAG_PREFIX_RE.sub("", cell).strip()
    cell = re.sub(r"^\*+|\*+$", "", cell).strip()
    return cell


def get_parent_nr(nr: str, known_nrs: set[str] | None = None) -> str | None:
    """Return parent Nr for dot-notation sub-items (e.g. '1.1.6.1' -> '1.1.6').

    Returns None if nr is a top-level checklist item (e.g. '1.1.6' or '1.1').
    """
    cleaned = clean_nr(nr)
    parts = cleaned.split(".")
    if len(parts) <= 2:
        return None
    parent = ".".join(parts[:-1])
    if known_nrs is not None and parent in known_nrs:
        return parent
    if len(parts) > 3:
        return parent
    return None


def parse_hierarchical_checklist(markdown: str) -> dict[str, list[str]]:
    """Parse checklist items and group sub-items under top-level parent Nr.

    Returns a dict mapping top-level Nr (e.g. '1.1.6') to list of its sub-item Nrs
    (e.g. ['1.1.6.1', '1.1.6.2', ...]). Top-level items without sub-items map to [].
    """
    nrs = parse_checklist_nrs(markdown)
    known_nrs = set(nrs)
    res: dict[str, list[str]] = {}
    for nr in nrs:
        parent = get_parent_nr(nr, known_nrs=known_nrs)
        if parent:
            if parent not in res:
                res[parent] = []
            res[parent].append(nr)
        else:
            if nr not in res:
                res[nr] = []
    return res



def _read_text_file(path: Path) -> str:
    """Read knowledge files as UTF-8, fall back to legacy Windows encodings."""
    raw = path.read_bytes()
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_checklist_nrs(markdown: str) -> list[str]:
    """Extract unique Nr. values, in first-occurrence order, from markdown tables.

    Only tables whose header row's first column is exactly "Nr." are
    considered; other tables (e.g. RED Condition Reference tables keyed by
    "Item") are ignored.
    """
    nrs: list[str] = []
    seen: set[str] = set()
    in_nr_table = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            in_nr_table = False
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        first = cells[0] if cells else ""
        if first == "Nr.":
            in_nr_table = True
            continue
        if not in_nr_table:
            continue
        if not first or _SEPARATOR_RE.match(first):
            continue
        first = clean_nr(first)
        if first not in seen:
            seen.add(first)
            nrs.append(first)
    return nrs


def parse_checklist_stages(markdown: str) -> dict[str, str]:
    """Extract {Nr.: Stage} from markdown tables whose header row's first
    column is "Nr." and that also have a column literally named "Stage".

    Returns {} if no such column exists in the markdown (e.g. a checklist
    that hasn't been migrated to the Stage-column schema yet — today that's
    LPT.md and DT.md, whose items are all implicitly "Stage 1 + Stage 2").
    Only the first occurrence of each Nr. is kept, mirroring
    parse_checklist_nrs's dedup behavior.
    """
    stages: dict[str, str] = {}
    in_nr_table = False
    stage_idx: int | None = None
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            in_nr_table = False
            stage_idx = None
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        first = cells[0] if cells else ""
        if first == "Nr.":
            in_nr_table = True
            stage_idx = cells.index("Stage") if "Stage" in cells else None
            continue
        if not in_nr_table:
            continue
        if not first or _SEPARATOR_RE.match(first):
            continue
        first = clean_nr(first)
        if stage_idx is not None and stage_idx < len(cells) and first not in stages:
            stages[first] = cells[stage_idx]
    return stages


def expected_checklist_nrs(bu_code: str) -> tuple[list[str] | None, str | None]:
    """Load the checklist markdown for a BU and return its Nr. values.

    Args:
        bu_code: BU registry code (e.g. "LPT", "DT").

    Returns:
        (nrs, None) on success, or (None, error_message) if the BU code is
        not found in the registry.
    """
    registry = yaml.safe_load(_read_text_file(_REGISTRY_PATH))
    bus: dict = registry.get("business_units", {})
    cfg = bus.get(bu_code)
    if cfg is None:
        norm = re.sub(r"[\s_\-.]", "", bu_code).upper()
        for key, candidate in bus.items():
            if re.sub(r"[\s_\-.]", "", key).upper() == norm or any(
                re.sub(r"[\s_\-.]", "", a).upper() == norm for a in candidate.get("aliases", [])
            ):
                cfg = candidate
                break
    if cfg is None:
        return None, f"Unknown BU code '{bu_code}'."
    checklist_path = _KNOWLEDGE / "checklists" / str(cfg["checklist"])
    markdown = _read_text_file(checklist_path)
    return parse_checklist_nrs(markdown), None

