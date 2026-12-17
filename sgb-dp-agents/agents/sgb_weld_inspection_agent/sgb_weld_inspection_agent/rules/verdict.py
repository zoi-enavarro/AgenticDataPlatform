"""Verdict, title, rating words, ISO block, material number and file names. Plain Python, no ADK."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

_KNOWLEDGE = Path(__file__).resolve().parents[1] / "knowledge"


def _load(name: str) -> dict:
    return yaml.safe_load((_KNOWLEDGE / name).read_text(encoding="utf-8"))


RULES = _load("verdict_rules.yaml")
ISO = _load("iso_defects.yaml")


def decide(openings: list[dict] | None, quality_blocks_check: bool) -> str:
    """Return "not_acceptable", "human_review" or "acceptable".

    Any reported opening of a blocking kind decides, whatever the paint or image quality.
    """
    kinds = [str(o.get("kind", "")).strip().lower() for o in (openings or [])]
    unknown = [k for k in kinds if k not in RULES["blocking_kinds"]]
    if unknown:
        raise ValueError(f"unknown finding kind(s): {', '.join(sorted(set(unknown)))}")
    if kinds:
        return "not_acceptable"
    if quality_blocks_check:
        return "human_review"
    return "acceptable"


def title(surface: str, file_label: str) -> str:
    surface = (surface or "").strip().lower()
    if surface not in RULES["surfaces"]:
        raise ValueError(f"surface must be one of {sorted(RULES['surfaces'])}, got {surface!r}")
    return f"{RULES['surfaces'][surface]['title']} ({file_label})"


def feature_rating(kind: str | None, assessable: bool = True) -> str:
    """Rating word for a feature row. kind is a blocking kind or None for a neutral feature."""
    if kind:
        if kind not in RULES["blocking_kinds"]:
            raise ValueError(f"unknown finding kind: {kind}")
        return RULES["ratings"]["not_ok"]
    return RULES["ratings"]["ok"] if assessable else RULES["ratings"]["not_assessable"]


def iso_block(openings: list[dict] | None) -> list[str]:
    """Lines of the ISO/norm reference for a not-acceptable photo; only values from the knowledge file."""
    lines: list[str] = []
    seen: set[str] = set()
    for o in openings or []:
        kind = str(o.get("kind", "")).strip().lower()
        if kind in seen:
            continue
        seen.add(kind)
        entry = ISO["defects"].get(kind)
        label = RULES["blocking_kinds"][kind]
        if entry:
            adm = entry["admissibility"]
            lines.append(
                f"{label}: {ISO['norm']}, {ISO['classification']} Nr. {entry['iso_6520_1']} ({entry['name']}); "
                f"Bewertungsgruppe B: {adm['B']}, C: {adm['C']}, D: {adm['D']}."
            )
        else:
            lines.append(f"{label}: {ISO['norm']}. {ISO['no_match_text']}")
    return lines


def _norm_label(text: str) -> str:
    """Lower case, letters and digits only: "Zeichnungs-Nummer" and "zeichnungsnummer" compare equal."""
    return re.sub(r"[^0-9a-zäöüß]", "", str(text).lower())


def material_number(candidates: list[dict] | None, user_text_value: str = "") -> str:
    """Pick the material number from labelled values read off a datasheet; "—" if none qualifies.

    Labels are compared after dropping case, spaces, dots and hyphens, so spelling variants match.
    """
    bad = [_norm_label(b) for b in RULES["not_material_number_labels"]]
    rows = []
    for c in candidates or []:
        label = _norm_label(c.get("label", ""))
        value = str(c.get("value", "")).strip()
        if value and not any(label.startswith(b) for b in bad):
            rows.append((label, value))
    for labels in (RULES["material_number_labels"], RULES["material_number_fallback_labels"]):
        wanted = [_norm_label(o) for o in labels]
        for label, value in rows:
            if any(label.startswith(o) for o in wanted):
                return value
    return user_text_value.strip() or "—"


def today_berlin(now: datetime | None = None) -> str:
    now = now.astimezone(ZoneInfo(RULES["report"]["timezone"])) if now else datetime.now(ZoneInfo(RULES["report"]["timezone"]))
    return now.strftime("%d.%m.%Y")


def _safe_stem(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_")
    return stem or "Bild"


def pdf_name(photo_names: list[str], now: datetime | None = None) -> str:
    """New file name every time: prefix, photo stem (or Batch for several), Berlin timestamp."""
    tz = ZoneInfo(RULES["report"]["timezone"])
    ts = (now.astimezone(tz) if now else datetime.now(tz)).strftime("%Y%m%d-%H%M%S")
    middle = _safe_stem(photo_names[0]) if len(photo_names) == 1 else RULES["report"]["batch_name"]
    return f"{RULES['report']['pdf_prefix']}_{middle}_{ts}.pdf"
