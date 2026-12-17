"""Tool: load_bu — returns the checklist + law reference for a business unit."""
from __future__ import annotations

from pathlib import Path

import yaml

_KNOWLEDGE = Path(__file__).parent.parent / "knowledge"
_REGISTRY_PATH = _KNOWLEDGE / "bu_registry.yaml"


def _read_text_file(path: Path) -> str:
    """Read knowledge files as UTF-8, fall back to legacy Windows encodings."""
    raw = path.read_bytes()
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _load_registry() -> dict:
    return yaml.safe_load(_read_text_file(_REGISTRY_PATH))


def default_law_code(bu_code: str) -> str:
    """The BU's default law code from the registry (e.g. "DE", "EN"), "DE" if the BU or its law is unknown."""
    entry = (_load_registry().get("business_units") or {}).get(str(bu_code).strip().upper()) or {}
    law_file = str(entry.get("law") or "DE.md")
    return Path(law_file).stem.upper()


def _format_bu_picker(
    bus: dict,
    *,
    intro: str,
    hidden_codes: set[str] | None = None,
) -> str:
    if hidden_codes:
        bus = {k: v for k, v in bus.items() if k not in hidden_codes}
    lines = [
        intro,
        "",
        "**FOR THE MODEL:** Tool results are not shown in ADK chat. Copy the table below "
        "into your next assistant message to the user. Do not say 'list above'.",
        "",
        "Choose one **BU code** in your next message (required before review):",
        "",
        "| BU code | Business unit | Country | Checklist | Output language |",
        "|---------|---------------|---------|-----------|-----------------|",
    ]
    for key, cfg in bus.items():
        status = "Placeholder (not available)" if cfg.get("placeholder") else "Ready"
        lines.append(
            f"| **{key}** | {cfg['full_name']} | {cfg['country']} | {status} | "
            f"{cfg['language']} |"
        )
    codes = ", ".join(bus.keys())
    ready_list = [k for k, c in bus.items() if not c.get("placeholder")]
    ready = ", ".join(ready_list)
    ex1 = ready_list[0] if ready_list else "LPT"
    ex2 = ready_list[-1] if len(ready_list) > 1 else ex1
    example_hint = f"`BU: {ex1}`" if ex1 == ex2 else f"`BU: {ex1}` or `{ex2}`"
    lines.extend(
        [
            "",
            f"**Ready for review:** {ready}",
            f"**All codes:** {codes}",
            "",
            f"Reply with e.g. {example_hint} (and keep your contract attachments).",
            "Do **not** start checklist evaluation until you send a valid, ready BU code.",
        ]
    )
    return "\n".join(lines)


def load_business_unit_checklist(bu_name: str, law_override: str = "") -> str:
    """Load the checklist and law reference for the given business unit.

    Args:
        bu_name: Name or alias of the business unit (e.g. "LPT", "DT_OIL").
                 Pass "?" to get a list of available BUs.
        law_override: Optional law jurisdiction to use instead of the BU default.
                      Accepted values: "DE" (German law), "AT" (Austrian law),
                      "EN" (English / International law). Leave empty to use the
                      BU default from the registry.

    Returns:
        A markdown string containing the BU identification, checklist, and
        law reference to use for contract analysis. Returns an error message
        if the BU is not found.
    """
    registry = _load_registry()
    bus: dict = registry.get("business_units", {})
    active_variant = registry.get("active_dt_variant", "legacy")
    dt_variants: dict[str, list[str]] = registry.get("dt_variants", {})

    active_group = dt_variants.get(active_variant, [])
    hidden_codes: set[str] = set()
    for variant_name, codes in dt_variants.items():
        if variant_name != active_variant:
            hidden_codes.update(codes)

    if bu_name.strip() in ("?", "", "list", "help"):
        return _format_bu_picker(
            bus,
            hidden_codes=hidden_codes,
            intro="## BU selection required - no business unit specified",
        )

    import re as _re

    def _norm(s: str) -> str:
        """Normalize for fuzzy matching: uppercase, strip punctuation/spaces."""
        return _re.sub(r"[\s_\-.]", "", s).upper()

    query = _norm(bu_name)

    # Direct key match (also normalized) against full registry
    match = None
    for key, cfg in bus.items():
        if _norm(key) == query:
            match = cfg
            break

    # Alias match fallback
    if match is None:
        # 1. First try aliases against visible entries only
        for key, cfg in bus.items():
            if key not in hidden_codes:
                if any(_norm(a) == query for a in cfg.get("aliases", [])):
                    match = cfg
                    break

        # 2. If nothing matched in visible entries, check hidden entries' aliases
        if match is None:
            hidden_match = None
            for key, cfg in bus.items():
                if key in hidden_codes:
                    if any(_norm(a) == query for a in cfg.get("aliases", [])):
                        hidden_match = cfg
                        break
            # If hidden entry matches and active variant group has exactly 1 member, redirect
            if hidden_match is not None and len(active_group) == 1:
                target_code = active_group[0]
                match = bus.get(target_code)

    if match is None:
        return _format_bu_picker(
            bus,
            hidden_codes=hidden_codes,
            intro=f"## BU selection required - '{bu_name}' is not a registered BU code",
        )

    if match.get("placeholder"):
        return (
            f"## BU: {match['full_name']}\n"
            "**Status: CHECKLIST PLACEHOLDER** - source file not yet provided.\n\n"
            "Do **not** run a full contract review for this BU. Tell the user the PT "
            "checklist must be added under `Agent Files/Checklists` and the registry "
            "updated, then re-run `python scripts/convert_bu_checklists.py`.\n"
        )

    _LAW_FILES = {"DE": "DE.md", "AT": "AT.md", "EN": "EN.md"}
    law_key = law_override.strip().upper()
    if law_key and law_key not in _LAW_FILES:
        return (
            f"Unknown law override '{law_override}'. "
            f"Valid values: {', '.join(_LAW_FILES.keys())}. "
            "Call load_bu again with a valid law_override or leave it empty to use the BU default."
        )
    law_file = _LAW_FILES.get(law_key, match["law"])

    checklist_text = _read_text_file(_KNOWLEDGE / "checklists" / str(match["checklist"]))
    law_text = _read_text_file(_KNOWLEDGE / "law" / str(law_file))
    lang = match["language"]
    lang_hint = (
        f"**Output language:** {lang} — independent of law reference (DE/AT/EN controls citations only). "
        "Default **English**; use German only if the user writes in German or asks for German output. "
        "Set `\"output_language\": \"en\"` (default) or `\"de\"` in DOCX / internal-report JSON.\n\n"
    )
    return (
        f"## BU: {match['full_name']}\n"
        f"**Country / Law:** {match['country']}\n"
        f"**Law reference file:** {law_file}\n"
        f"{lang_hint}"
        "**Evaluation (all BUs):** For each checklist row, classify RED condition as "
        "type A (RED if Yes/bad present → not found = GREEN) or type B (RED if No/missing "
        "→ not found = RED). Fundstelle with `searched … not found` → Grundlage `Checkliste` "
        "only, Norm blank. Use `Recht` / `Checkliste + Recht` only when quoting existing "
        "clause text that conflicts with the law reference below.\n\n"
        "**LPT Freigabe:** The checklist column **Escalation / Freigabe** uses "
        "`If <trigger> -> **Approver**`. On RED rows, set **Freigabe (bei Rot)** to the "
        "**approver role** for the tier that matches the contract (e.g. `Royal SMIT CEO or CFO`, "
        "`Group Head of Sales`, `SGB-SMIT Group`) — never paste only the threshold "
        "(e.g. not `> 10% cap` alone).\n\n"
        "**Legal verification:** After Step A, check quoted clauses against "
        f"{law_file}. Do not cite law for rows with no contract quote.\n\n"
        f"**{law_file} is citation-only, never a source of checklist items:** it fills "
        "Grundlage/Norm/Statute on rows that already exist from the checklist below — it never "
        "creates a new `section_a` row, and never supplies a `Nr.` value of its own. This applies "
        "even to the law file's own introductory commentary (e.g. a general 'governing law' note) "
        "and to any `Nr.` column inside the law file itself, which is an unrelated cross-reference "
        "of legal norms, not a checklist item — do not reuse those numbers, or the checklist's own "
        "Nr. values, to add rows for topics the checklist doesn't cover. `section_a`'s row set is "
        "closed to the checklist's own Nr. values (see its master item index if present); if the "
        "law reference surfaces a concern with no matching checklist item, do not add a row for it.\n\n"
        "**Contract input:** Read uploaded PDF(s) from the chat (including earlier turns). "
        "Never ask the user to paste full contract text if PDFs are in the session.\n\n"
        "---\n\n"
        f"{checklist_text}\n\n"
        "---\n\n"
        f"{law_text}"
    )


def load_bu(bu_name: str, law_override: str = "") -> str:
    """Alias for load_business_unit_checklist."""
    return load_business_unit_checklist(bu_name, law_override)
