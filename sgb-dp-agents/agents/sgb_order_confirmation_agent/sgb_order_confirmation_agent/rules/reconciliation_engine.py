"""Deterministic reconciliation engine for SGB DT order confirmations."""

from __future__ import annotations

import datetime
import re
from typing import Any

from .contamination_guard import classify_and_filter_artifacts, load_reconciliation_policy, normalize_nfc
from .escalation import detect_price_escalation_by_side, find_price_escalation_clause
from .i18n import LABELS, normalize_language, translate
from .readability import capped_files, unreadable_entries
from .models import (
    ExtractedOrderHeader,
    ExtractedOrderPosition,
    OfferReview,
    OrderDocumentArtifact,
    ReconciliationFinding,
    ReconciliationReport,
    TrafficLightStatus,
)
from .offer_review import format_eur, is_offer_id, review_offer_findings
from .precedence_resolver import _score_artifact_version, resolve_document_precedence
from .report_renderer import format_pruefbericht_html

_FLUID_ACCESSORY_KEYWORDS = (
    "ester",
    "midel",
    "befüllung",
    "füllung",
    "isolierflüssigkeit",
    "beipack",
    "fahrrollen",
    "schwingungsdämpfer",
)


def parse_iso_calendar_week(raw: str | None, default_year: int = 2026) -> tuple[int, int] | None:
    """Parse a German calendar week ('KW 38/2026', '28.KW 2026', 'W21.26') or date ('15.09.2026') to (year, week)."""
    if not raw:
        return None
    s = normalize_nfc(raw).strip()
    if not s:
        return None

    # 1. Explicit W21.26 or W21/26 format (common in SGB Neumark control sheets)
    m_w = re.search(r"\bW\s*(\d{1,2})[./](\d{2,4})\b", s, re.IGNORECASE)
    if m_w:
        wk = int(m_w.group(1))
        yr = int(m_w.group(2))
        if yr < 100:
            yr += 2000
        if 1 <= wk <= 53:
            return (yr, wk)

    # 2. Explicit KW format: "KW 38/2026", "38. KW 2026", "KW24", "KW 38"
    m_kw = re.search(
        r"(?:KW\s*(\d{1,2})(?:\s*[./-]\s*(\d{2,4})|\s+(\d{4}))?|(\d{1,2})\.?\s*KW(?:\s*[./-]?\s*(\d{2,4}))?)",
        s,
        re.IGNORECASE,
    )
    if m_kw:
        wk_str = m_kw.group(1) or m_kw.group(4)
        yr_str = m_kw.group(2) or m_kw.group(3) or m_kw.group(5)
        wk = int(wk_str)
        yr = int(yr_str) if yr_str else default_year
        if yr < 100:
            yr += 2000
        if 1 <= wk <= 53:
            return (yr, wk)

    # 3. German date DD.MM.YYYY or DD.MM.YY
    m_de = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})\b", s)
    if m_de:
        day, month, yr = int(m_de.group(1)), int(m_de.group(2)), int(m_de.group(3))
        if yr < 100:
            yr += 2000
        try:
            iso = datetime.date(yr, month, day).isocalendar()
            return (iso.year, iso.week)
        except ValueError:
            pass

    # 4. ISO date YYYY-MM-DD
    m_iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m_iso:
        yr, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            iso = datetime.date(yr, month, day).isocalendar()
            return (iso.year, iso.week)
        except ValueError:
            pass

    return None


def _is_fluid_or_accessory(pos: ExtractedOrderPosition) -> bool:
    if pos.is_accessory_or_fluid:
        return True
    desc = normalize_nfc(pos.description).lower()
    return any(k in desc for k in _FLUID_ACCESSORY_KEYWORDS) and (pos.power_kva is None or pos.power_kva == 0)


def _consolidate_po_positions(
    po_positions: list[ExtractedOrderPosition],
    ab_positions: list[ExtractedOrderPosition],
) -> tuple[list[ExtractedOrderPosition], list[ReconciliationFinding]]:
    """Consolidate PO transformer + fluid/accessory positions when AB combines them into one line item.

    Example (Order 212074122):
    PO Pos 10 (Transformer 630 kVA: 12.250,00 EUR) + PO Pos 20 (Ester filling: 550,00 EUR) = 12.800,00 EUR
    matches AB Pos 10 (Transformer incl. Ester filling: 12.800,00 EUR).
    """
    consolidation_findings: list[ReconciliationFinding] = []
    if len(po_positions) <= len(ab_positions) or not ab_positions:
        return list(po_positions), consolidation_findings

    remaining_po = list(po_positions)
    consolidated_po: list[ExtractedOrderPosition] = []
    used_indices: set[int] = set()

    for i, main_pos in enumerate(remaining_po):
        if i in used_indices or _is_fluid_or_accessory(main_pos):
            continue
        main_total = main_pos.total_price_eur if main_pos.total_price_eur is not None else main_pos.unit_price_eur
        if main_total is None:
            consolidated_po.append(main_pos)
            used_indices.add(i)
            continue

        # Check if any single AB position already matches main_total directly
        if any(
            ab.total_price_eur is not None and abs(ab.total_price_eur - main_total) < 0.02
            for ab in ab_positions
        ):
            consolidated_po.append(main_pos)
            used_indices.add(i)
            continue

        # Look for accessory/fluid PO positions that sum with main_pos to an AB position total
        matched_addon_indices: list[int] = []
        running_sum = main_total
        for j, addon_pos in enumerate(remaining_po):
            if j == i or j in used_indices or not _is_fluid_or_accessory(addon_pos):
                continue
            addon_total = (
                addon_pos.total_price_eur if addon_pos.total_price_eur is not None else addon_pos.unit_price_eur
            )
            if addon_total is None:
                continue
            candidate_sum = running_sum + addon_total
            for ab in ab_positions:
                ab_tot = ab.total_price_eur if ab.total_price_eur is not None else ab.unit_price_eur
                if ab_tot is not None and abs(ab_tot - candidate_sum) < 0.05:
                    matched_addon_indices.append(j)
                    running_sum = candidate_sum
                    break

        if matched_addon_indices:
            used_indices.add(i)
            used_indices.update(matched_addon_indices)
            addon_descs = [remaining_po[idx].description for idx in matched_addon_indices]
            addon_amounts = [
                f"{(remaining_po[idx].total_price_eur or remaining_po[idx].unit_price_eur or 0.0):,.2f} EUR"
                for idx in matched_addon_indices
            ]
            merged_pos = main_pos.model_copy(
                update={
                    "description": f"{main_pos.description} + {' + '.join(addon_descs)}",
                    "unit_price_eur": running_sum / max(main_pos.quantity, 1.0),
                    "total_price_eur": running_sum,
                }
            )
            consolidated_po.append(merged_pos)
            consolidation_findings.append(
                ReconciliationFinding(
                    field_or_position=f"Positionskonsolidierung (PO Pos. {main_pos.position_number})",
                    po_value=f"{main_total:,.2f} EUR + {' + '.join(addon_amounts)} = {running_sum:,.2f} EUR",
                    ab_value=f"{running_sum:,.2f} EUR (konsolidierte AB-Position)",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de=(
                        f"Kundenbestellung splittet Transformator und Zusatzposition ({', '.join(addon_descs)}), "
                        f"während die SGB-AB beide rechnerisch exakt zu {running_sum:,.2f} EUR zusammenfasst."
                    ),
                    recommended_action_de="Keine Korrektur erforderlich (Summengleichheit gegeben).",
                )
            )
        else:
            consolidated_po.append(main_pos)
            used_indices.add(i)

    for idx, pos in enumerate(remaining_po):
        if idx not in used_indices:
            consolidated_po.append(pos)

    return consolidated_po, consolidation_findings


def _position_similarity_score(po_pos: ExtractedOrderPosition, ab_pos: ExtractedOrderPosition) -> float:
    """Compute technical/commercial similarity score between a PO position and an AB position."""
    score = 0.0
    if po_pos.enr_code and ab_pos.enr_code:
        if po_pos.enr_code.strip().upper() == ab_pos.enr_code.strip().upper():
            score += 50.0
    if po_pos.power_kva is not None and ab_pos.power_kva is not None:
        if abs(po_pos.power_kva - ab_pos.power_kva) < 0.1:
            score += 30.0
    if po_pos.serial_numbers and ab_pos.serial_numbers:
        po_sn = {s.strip().lstrip("0") for s in po_pos.serial_numbers if s.strip()}
        ab_sn = {s.strip().lstrip("0") for s in ab_pos.serial_numbers if s.strip()}
        if po_sn & ab_sn:
            score += 25.0
    if po_pos.type_model and ab_pos.type_model:
        if po_pos.type_model.strip().upper() == ab_pos.type_model.strip().upper():
            score += 20.0
    po_tot = po_pos.total_price_eur if po_pos.total_price_eur is not None else po_pos.unit_price_eur
    ab_tot = ab_pos.total_price_eur if ab_pos.total_price_eur is not None else ab_pos.unit_price_eur
    if po_tot is not None and ab_tot is not None and abs(po_tot - ab_tot) < 0.05:
        score += 15.0
    if abs(po_pos.quantity - ab_pos.quantity) < 0.01:
        score += 5.0
    if _is_fluid_or_accessory(po_pos) == _is_fluid_or_accessory(ab_pos):
        score += 5.0
    return score


def match_positions_bipartite(
    po_positions: list[ExtractedOrderPosition],
    ab_positions: list[ExtractedOrderPosition],
) -> tuple[
    list[tuple[ExtractedOrderPosition, ExtractedOrderPosition]],
    list[ExtractedOrderPosition],
    list[ExtractedOrderPosition],
]:
    """Match active PO positions to active AB positions by technical identity rather than line number."""
    candidates: list[tuple[float, int, int]] = []
    for i, po_p in enumerate(po_positions):
        for j, ab_p in enumerate(ab_positions):
            candidates.append((_position_similarity_score(po_p, ab_p), i, j))

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    matched_po: set[int] = set()
    matched_ab: set[int] = set()
    pairs: list[tuple[ExtractedOrderPosition, ExtractedOrderPosition]] = []

    for score, i, j in candidates:
        if i in matched_po or j in matched_ab:
            continue
        if score <= 0.0 and len(po_positions) > 1 and len(ab_positions) > 1:
            continue
        matched_po.add(i)
        matched_ab.add(j)
        pairs.append((po_positions[i], ab_positions[j]))

    # Fallback positional pairing if single remaining unmatched items exist
    unmatched_po_idx = [i for i in range(len(po_positions)) if i not in matched_po]
    unmatched_ab_idx = [j for j in range(len(ab_positions)) if j not in matched_ab]
    while unmatched_po_idx and unmatched_ab_idx:
        i = unmatched_po_idx.pop(0)
        j = unmatched_ab_idx.pop(0)
        pairs.append((po_positions[i], ab_positions[j]))

    unmatched_po = [po_positions[i] for i in unmatched_po_idx]
    unmatched_ab = [ab_positions[j] for j in unmatched_ab_idx]
    return pairs, unmatched_po, unmatched_ab


def _normalize_payment_days(terms: str | None) -> int | None:
    if not terms:
        return None
    m = re.search(r"\b(\d{1,3})\s*Tage(?:n)?\b", terms, re.IGNORECASE)
    return int(m.group(1)) if m else None


def _unread_payment_term_findings(
    po: ExtractedOrderHeader, ab: ExtractedOrderHeader, unread: dict[str, str | None]
) -> list[ReconciliationFinding]:
    """A payment term that is in no readable document is not compared; the review says so and asks for a manual check."""
    findings: list[ReconciliationFinding] = []
    for side, header, doc in (("po", po, "Bestellung"), ("ab", ab, "Auftragsbestätigung")):
        value = unread.get(side)
        if not value or header.payment_terms:
            continue
        findings.append(
            ReconciliationFinding(
                field_or_position="Zahlungsbedingungen",
                po_value="nicht lesbar" if side == "po" else (po.payment_terms or "k. A."),
                ab_value="nicht lesbar" if side == "ab" else (ab.payment_terms or "k. A."),
                category="SALES_CLARIFICATION_REQUIRED",
                severity="YELLOW",
                explanation_de=(
                    f"Das Zahlungsziel der {doc} konnte nicht aus einem lesbaren Dokument ausgelesen werden "
                    f"('{value}' steht in keinem lesbaren Dokument) und wurde nicht verglichen."
                ),
                recommended_action_de=f"Zahlungsbedingung der {doc} manuell prüfen.",
            )
        )
    return findings


def _compare_header_fields(
    po: ExtractedOrderHeader,
    ab: ExtractedOrderHeader,
    policy: dict[str, Any],
) -> list[ReconciliationFinding]:
    findings: list[ReconciliationFinding] = []

    # 1. Payment terms comparison
    if po.payment_terms or ab.payment_terms:
        po_days = _normalize_payment_days(po.payment_terms)
        ab_days = _normalize_payment_days(ab.payment_terms)
        po_pt_norm = normalize_nfc(po.payment_terms or "").strip()
        ab_pt_norm = normalize_nfc(ab.payment_terms or "").strip()
        if po_days is not None and ab_days is not None and po_days != ab_days:
            findings.append(
                ReconciliationFinding(
                    field_or_position="Zahlungsbedingungen",
                    po_value=po_pt_norm or f"{po_days} Tage",
                    ab_value=ab_pt_norm or f"{ab_days} Tage",
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Abweichendes Zahlungsziel: Bestellung fordert '{po_pt_norm}', "
                        f"Auftragsbestätigung bestätigt '{ab_pt_norm}'."
                    ),
                    recommended_action_de=(
                        f"Zahlungsbedingung in SAP auf '{po_pt_norm}' korrigieren oder Freigabe einholen."
                    ),
                )
            )
        elif po_pt_norm and ab_pt_norm and po_pt_norm.lower() != ab_pt_norm.lower() and po_days is None:
            findings.append(
                ReconciliationFinding(
                    field_or_position="Zahlungsbedingungen",
                    po_value=po_pt_norm,
                    ab_value=ab_pt_norm,
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=f"Zahlungsbedingungen weichen ab (PO: '{po_pt_norm}' vs. AB: '{ab_pt_norm}').",
                    recommended_action_de="Zahlungsbedingung in SAP prüfen und anpassen.",
                )
            )
        elif po_pt_norm and ab_pt_norm:
            findings.append(
                ReconciliationFinding(
                    field_or_position="Zahlungsbedingungen",
                    po_value=po_pt_norm,
                    ab_value=ab_pt_norm,
                    category="MATCH",
                    severity="GREEN",
                    explanation_de="Zahlungsbedingungen stimmen überein.",
                    recommended_action_de="Keine Aktion.",
                )
            )

    # 2. Delivery postal code / address check
    if po.delivery_postal_code and ab.delivery_postal_code:
        if po.delivery_postal_code.strip() != ab.delivery_postal_code.strip():
            findings.append(
                ReconciliationFinding(
                    field_or_position="Lieferanschrift / PLZ",
                    po_value=f"{po.delivery_postal_code} ({po.delivery_address or ''})".strip(),
                    ab_value=f"{ab.delivery_postal_code} ({ab.delivery_address or ''})".strip(),
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Postleitzahl der Lieferanschrift weicht ab: PO '{po.delivery_postal_code}' "
                        f"vs. AB '{ab.delivery_postal_code}'."
                    ),
                    recommended_action_de="Lieferanschrift/PLZ im SAP-Auftrag korrigieren.",
                )
            )

    # 3. Incoterms comparison
    if po.incoterms and ab.incoterms:
        po_inc = po.incoterms.strip().upper()[:3]
        ab_inc = ab.incoterms.strip().upper()[:3]
        if po_inc != ab_inc and not (
            {"DAP", "CPT", "DDP", "FRE"} >= {po_inc, ab_inc}
            and ("frei" in po.incoterms.lower() or "frei" in ab.incoterms.lower())
        ):
            findings.append(
                ReconciliationFinding(
                    field_or_position="Incoterms / Lieferbedingung",
                    po_value=po.incoterms,
                    ab_value=ab.incoterms,
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=f"Incoterms weichen ab (PO: '{po.incoterms}' vs. AB: '{ab.incoterms}').",
                    recommended_action_de="Incoterms mit Vertrieb bzw. Kunden abstimmen.",
                )
            )

    # 4. Warranty period comparison
    if po.warranty_months is not None and ab.warranty_months is not None:
        if po.warranty_months != ab.warranty_months:
            findings.append(
                ReconciliationFinding(
                    field_or_position="Gewährleistungsfrist",
                    po_value=f"{po.warranty_months} Monate",
                    ab_value=f"{ab.warranty_months} Monate",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Gewährleistungsfrist weicht ab: PO fordert {po.warranty_months} Monate, "
                        f"AB bestätigt {ab.warranty_months} Monate."
                    ),
                    recommended_action_de="Gewährleistungsfrist vertraglich prüfen und ggf. in AB anpassen.",
                )
            )

    # 5. Terms & Conditions (SGB Baseline Orgalime S / CBAM vs. Customer AEB Battle of Forms)
    baseline_cfg = policy.get("sgb_baseline_clauses", {})
    allowed_markers: list[str] = []
    for group in baseline_cfg.values():
        if isinstance(group, list):
            allowed_markers.extend(group)
    customer_triggers: list[str] = policy.get("customer_tc_triggers", [])

    po_has_customer_tc = any(
        any(trig.lower() in tc.lower() for trig in customer_triggers)
        for tc in po.terms_and_conditions
    )
    ab_has_sgb_baseline = any(
        any(marker.lower() in tc.lower() for marker in allowed_markers)
        for tc in ab.terms_and_conditions
    )

    if po_has_customer_tc and ab_has_sgb_baseline:
        findings.append(
            ReconciliationFinding(
                field_or_position="AGB / Vertragsbedingungen (Battle of Forms)",
                po_value=", ".join(po.terms_and_conditions),
                ab_value=", ".join(ab.terms_and_conditions),
                category="LEGAL_BATTLE_OF_FORMS",
                severity="YELLOW",
                explanation_de=(
                    "Kunde verweist auf eigene Einkaufsbedingungen (AEB/AGB), SGB bestätigt auf Basis "
                    "der SGB-Standardbedingungen (Orgalime S / CBAM)."
                ),
                recommended_action_de=(
                    "Standard-Abwehrkonstellation (Battle of Forms): SGB-Standardklauseln (Orgalime S / CBAM) "
                    "bleiben als SGB-Baseline bestehen; nur bei ausdrücklichem Kundenwiderspruch eskalieren."
                ),
            )
        )
    elif ab_has_sgb_baseline:
        findings.append(
            ReconciliationFinding(
                field_or_position="SGB-Standardklauseln (Orgalime S / CBAM)",
                po_value=", ".join(po.terms_and_conditions) or "Keine abweichenden AEB",
                ab_value=", ".join(ab.terms_and_conditions),
                category="SGB_BASELINE_ALLOWED",
                severity="GREEN",
                explanation_de="SGB-Standardklauseln (Orgalime S, CBAM, Haftungsbegrenzung) sind zulässiger Standard.",
                recommended_action_de="Keine Aktion (zulässige SGB-Baseline).",
            )
        )

    return findings


def _compare_position_pair(
    po_pos: ExtractedOrderPosition,
    ab_pos: ExtractedOrderPosition,
    po_header: ExtractedOrderHeader,
    ab_header: ExtractedOrderHeader,
    policy: dict[str, Any],
) -> list[ReconciliationFinding]:
    findings: list[ReconciliationFinding] = []
    tolerances = policy.get("tolerances", {})
    price_tol = float(tolerances.get("price_tolerance_eur", 0.0)) + 0.01
    weight_tol_pct = float(tolerances.get("weight_tolerance_pct", 10.0))
    dim_tol_pct = float(tolerances.get("dimension_tolerance_pct", 10.0))

    primary_voltage_tol = float(tolerances.get("primary_voltage_tolerance_kv", 0.001))
    secondary_voltage_tol = float(tolerances.get("secondary_voltage_tolerance_v", 0.1))
    uk_tol = float(tolerances.get("uk_tolerance_percent", 0.01))

    label = f"Pos. {ab_pos.position_number or po_pos.position_number or '10'}"
    if ab_pos.enr_code or po_pos.enr_code:
        label += f" (ENR {ab_pos.enr_code or po_pos.enr_code})"

    # 1. Power (kVA)
    if po_pos.power_kva is not None and ab_pos.power_kva is not None:
        if abs(po_pos.power_kva - ab_pos.power_kva) > 0.1:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Nennleistung (kVA)",
                    po_value=f"{po_pos.power_kva:g} kVA",
                    ab_value=f"{ab_pos.power_kva:g} kVA",
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Nennleistung weicht ab: Bestellung fordert {po_pos.power_kva:g} kVA, "
                        f"AB bestätigt {ab_pos.power_kva:g} kVA."
                    ),
                    recommended_action_de="Transformator-Leistung in SAP prüfen bzw. Änderungs-AB erstellen.",
                )
            )
        else:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Nennleistung (kVA)",
                    po_value=f"{po_pos.power_kva:g} kVA",
                    ab_value=f"{ab_pos.power_kva:g} kVA",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de="Nennleistung stimmt exakt überein.",
                    recommended_action_de="Keine Aktion.",
                )
            )

    # 2. Quantity
    if abs(po_pos.quantity - ab_pos.quantity) > 1e-4:
        findings.append(
            ReconciliationFinding(
                field_or_position=f"{label} — Menge",
                po_value=f"{po_pos.quantity:g} Stk",
                ab_value=f"{ab_pos.quantity:g} Stk",
                category="SAP_CORRECTION_REQUIRED",
                severity="RED",
                explanation_de=f"Stückzahl weicht ab: PO {po_pos.quantity:g} Stk vs. AB {ab_pos.quantity:g} Stk.",
                recommended_action_de="Positionsmenge in SAP korrigieren.",
            )
        )

    # 3. Price comparison
    po_price = po_pos.total_price_eur if po_pos.total_price_eur is not None else po_pos.unit_price_eur
    ab_price = ab_pos.total_price_eur if ab_pos.total_price_eur is not None else ab_pos.unit_price_eur
    if po_price is not None and ab_price is not None:
        diff_eur = abs(po_price - ab_price)
        if diff_eur <= price_tol:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Gesamtpreis",
                    po_value=f"{po_price:,.2f} EUR",
                    ab_value=f"{ab_price:,.2f} EUR",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de=f"Preis stimmt exakt überein ({ab_price:,.2f} EUR).",
                    recommended_action_de="Keine Aktion.",
                )
            )
        else:
            has_escalation = bool(po_header.price_escalation_clause or ab_header.price_escalation_clause)
            category = "SALES_CLARIFICATION_REQUIRED" if has_escalation else "SAP_CORRECTION_REQUIRED"
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Preisabweichung",
                    po_value=f"{po_price:,.2f} EUR",
                    ab_value=f"{ab_price:,.2f} EUR",
                    category=category,
                    severity="RED",
                    explanation_de=(
                        f"Preisabweichung von {diff_eur:,.2f} EUR (0,00 EUR Toleranz): "
                        f"PO {po_price:,.2f} EUR vs. AB {ab_price:,.2f} EUR"
                        + (" (Preisgleitklausel im Vorgang vorhanden)." if has_escalation else ".")
                    ),
                    recommended_action_de=(
                        "Preisgleitungsberechnung mit Vertrieb/Kunden klären und schriftliche Bestätigung ablegen."
                        if has_escalation
                        else "Preis in SAP prüfen bzw. mit Vertrieb klären."
                    ),
                )
            )

    # 4. Delivery week (ISO calendar week KW)
    po_kw = parse_iso_calendar_week(po_pos.delivery_calendar_week or po_pos.delivery_date_raw)
    ab_kw = parse_iso_calendar_week(ab_pos.delivery_calendar_week or ab_pos.delivery_date_raw)
    if po_kw and ab_kw:
        if po_kw == ab_kw:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Liefertermin (KW)",
                    po_value=f"KW {po_kw[1]:02d}/{po_kw[0]} ({po_pos.delivery_date_raw or po_pos.delivery_calendar_week})",
                    ab_value=f"KW {ab_kw[1]:02d}/{ab_kw[0]} ({ab_pos.delivery_date_raw or ab_pos.delivery_calendar_week})",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de=f"Lieferwoche stimmt überein (KW {ab_kw[1]:02d}/{ab_kw[0]}).",
                    recommended_action_de="Keine Aktion.",
                )
            )
        else:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Liefertermin (KW)",
                    po_value=f"KW {po_kw[1]:02d}/{po_kw[0]} ({po_pos.delivery_date_raw or po_pos.delivery_calendar_week})",
                    ab_value=f"KW {ab_kw[1]:02d}/{ab_kw[0]} ({ab_pos.delivery_date_raw or ab_pos.delivery_calendar_week})",
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Liefertermin weicht ab: PO fordert KW {po_kw[1]:02d}/{po_kw[0]}, "
                        f"AB bestätigt KW {ab_kw[1]:02d}/{ab_kw[0]}."
                    ),
                    recommended_action_de="Lieferwoche mit Fertigungsplanung/Kunden abstimmen bzw. in SAP korrigieren.",
                )
            )
    elif po_kw is None and ab_kw is not None and not (po_pos.delivery_date_raw or po_pos.delivery_calendar_week):
        findings.append(
            ReconciliationFinding(
                field_or_position=f"{label} — Liefertermin (KW)",
                po_value="Keine Angabe in Bestellung",
                ab_value=f"KW {ab_kw[1]:02d}/{ab_kw[0]}",
                category="SALES_CLARIFICATION_REQUIRED",
                severity="RED",
                explanation_de=(
                    f"Bestellung enthält keinen Liefertermin; AB bestätigt KW {ab_kw[1]:02d}/{ab_kw[0]}."
                ),
                recommended_action_de="Bestätigten Liefertermin vom Kunden rückbestätigen lassen.",
            )
        )

    # Electrical Parameters
    def _check_param(val_po, val_ab, tol, label_suffix, unit, name_de):
        if val_po is None or val_ab is None:
            return
        if isinstance(val_po, str):
            diff = re.sub(r"\s+", "", val_po).upper() != re.sub(r"\s+", "", val_ab).upper()
            val_po_str, val_ab_str = val_po, val_ab
        else:
            diff = abs(val_po - val_ab) > tol
            val_po_str, val_ab_str = f"{val_po:g} {unit}".strip(), f"{val_ab:g} {unit}".strip()

        if diff:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — {label_suffix}",
                    po_value=val_po_str,
                    ab_value=val_ab_str,
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=f"{name_de} weicht ab: PO '{val_po_str}' vs. AB '{val_ab_str}'.",
                    recommended_action_de=f"Transformator-{name_de} in SAP prüfen bzw. Änderungs-AB erstellen."
                )
            )
        else:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — {label_suffix}",
                    po_value=val_po_str,
                    ab_value=val_ab_str,
                    category="MATCH",
                    severity="GREEN",
                    explanation_de=f"{name_de} stimmt exakt überein.",
                    recommended_action_de="Keine Aktion."
                )
            )

    _check_param(po_pos.primary_voltage_kv, ab_pos.primary_voltage_kv, primary_voltage_tol, "Oberspannung (kV)", "kV", "Oberspannung")
    _check_param(po_pos.secondary_voltage_v, ab_pos.secondary_voltage_v, secondary_voltage_tol, "Unterspannung (V)", "V", "Unterspannung")
    _check_param(po_pos.vector_group, ab_pos.vector_group, 0, "Schaltgruppe", "", "Schaltgruppe")
    _check_param(po_pos.uk_percent, ab_pos.uk_percent, uk_tol, "Kurzschlussspannung (uk %)", "%", "Kurzschlussspannung")

    # 5. Weight tolerance (±10 %)
    if po_pos.weight_kg and ab_pos.weight_kg and po_pos.weight_kg > 0:
        diff_pct = abs(po_pos.weight_kg - ab_pos.weight_kg) / po_pos.weight_kg * 100.0
        if diff_pct < 1e-4:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Gesamtgewicht",
                    po_value=f"{po_pos.weight_kg:g} kg",
                    ab_value=f"{ab_pos.weight_kg:g} kg",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de="Gewicht stimmt exakt überein.",
                    recommended_action_de="Keine Aktion.",
                )
            )
        elif diff_pct <= weight_tol_pct:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Gesamtgewicht",
                    po_value=f"{po_pos.weight_kg:g} kg",
                    ab_value=f"{ab_pos.weight_kg:g} kg ({diff_pct:.1f} % Abweichung)",
                    category="WITHIN_TOLERANCE",
                    severity="YELLOW",
                    explanation_de=(
                        f"Gewichtsabweichung von {diff_pct:.1f} % liegt innerhalb der zulässigen "
                        f"technischen Toleranz von ±{weight_tol_pct:g} %."
                    ),
                    recommended_action_de="Keine Eskalation erforderlich (innerhalb ±10 % Toleranz).",
                )
            )
        else:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Gesamtgewicht",
                    po_value=f"{po_pos.weight_kg:g} kg",
                    ab_value=f"{ab_pos.weight_kg:g} kg ({diff_pct:.1f} % Abweichung)",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        f"Gewichtsabweichung von {diff_pct:.1f} % überschreitet die ±{weight_tol_pct:g} % Toleranz."
                    ),
                    recommended_action_de="Technische Klärung mit Konstruktion und Kunden erforderlich.",
                )
            )

    # 6. Dimensions tolerance (±10 %)
    if po_pos.dimensions_mm and ab_pos.dimensions_mm:
        max_dim_pct = 0.0
        for p_d, a_d in zip(po_pos.dimensions_mm, ab_pos.dimensions_mm):
            if p_d > 0:
                max_dim_pct = max(max_dim_pct, abs(p_d - a_d) / p_d * 100.0)
        if max_dim_pct <= dim_tol_pct and max_dim_pct > 0:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Abmessungen (L×B×H)",
                    po_value=f"{po_pos.dimensions_mm}",
                    ab_value=f"{ab_pos.dimensions_mm} (max. {max_dim_pct:.1f} %)",
                    category="WITHIN_TOLERANCE",
                    severity="YELLOW",
                    explanation_de=f"Maßabweichung ({max_dim_pct:.1f} %) innerhalb der ±{dim_tol_pct:g} % Toleranz.",
                    recommended_action_de="Keine Eskalation erforderlich.",
                )
            )
        elif max_dim_pct > dim_tol_pct:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"{label} — Abmessungen (L×B×H)",
                    po_value=f"{po_pos.dimensions_mm}",
                    ab_value=f"{ab_pos.dimensions_mm} (max. {max_dim_pct:.1f} %)",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=f"Maßabweichung ({max_dim_pct:.1f} %) überschreitet ±{dim_tol_pct:g} % Toleranz.",
                    recommended_action_de="Maßbildfreigabe beim Kunden einholen.",
                )
            )

    return findings


def _fmt_num(value: float | None, lang: str, decimals: int = 2) -> str:
    if value is None:
        return ""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".") if lang == "de" else text


def _cell(text: object) -> str:
    return str(text).replace("|", "/").replace("\n", " ").strip()


def _quoted(value: str | None, na: str) -> str:
    """Document-sourced text is shown verbatim (quoted), never translated."""
    text = _cell(value) if value else ""
    return f"`{text}`" if text else na


def _technical_summary(pos: ExtractedOrderPosition, lang: str) -> str:
    parts: list[str] = []
    if pos.type_model:
        parts.append(pos.type_model)
    if pos.power_kva is not None:
        parts.append(f"{_fmt_num(pos.power_kva, lang, 0 if float(pos.power_kva).is_integer() else 1)} kVA")
    if pos.primary_voltage_kv is not None and pos.secondary_voltage_v is not None:
        parts.append(
            f"{_fmt_num(pos.primary_voltage_kv, lang, 1)} kV / {_fmt_num(pos.secondary_voltage_v, lang, 0)} V"
        )
    if pos.vector_group:
        parts.append(pos.vector_group)
    if pos.uk_percent is not None:
        parts.append(f"uk {_fmt_num(pos.uk_percent, lang, 1)} %")
    return ", ".join(parts)


def _header_overview_lines(header: ExtractedOrderHeader | None, L: dict[str, str], lang: str) -> list[str]:
    """Bullet list of header data plus a positions table, for the report's PO/AB sections."""
    na = L["na"]
    if header is None:
        return []
    lines = [
        f"- **{L['ov_source']}:** `{header.source_filename or na}`",
        f"- **{L['ov_order_date']}:** {_quoted(header.order_date, na)}",
        f"- **{L['ov_quote']}:** {_quoted(header.quote_reference, na)}",
        f"- **{L['ov_payment']}:** {_quoted(header.payment_terms, na)}",
        f"- **{L['ov_incoterms']}:** {_quoted(header.incoterms, na)}",
        f"- **{L['ov_address']}:** {_quoted(header.delivery_address, na)}",
        f"- **{L['ov_warranty']}:** "
        + (f"{header.warranty_months} {L['ov_months']}" if header.warranty_months is not None else na),
        f"- **{L['ov_escalation']}:** {_quoted(header.price_escalation_clause, na)}",
        f"- **{L['ov_positions']}:** {len(header.positions)}",
        "",
    ]
    if not header.positions:
        lines.insert(-1, f"  - {L['ov_no_positions']}")
        return lines
    lines.append(L["pos_head"])
    lines.append("|---|---|---|---|---|---|---|")
    for pos in header.positions:
        delivery = pos.delivery_calendar_week or pos.delivery_date_raw or ""
        lines.append(
            f"| {_cell(pos.position_number)} | {_cell(pos.description)}{' (STORNO)' if pos.is_storno else ''} "
            f"| {_cell(_technical_summary(pos, lang))} | {_fmt_num(pos.quantity, lang, 0 if float(pos.quantity).is_integer() else 2)} "
            f"{L['unit_pcs']} | {_fmt_num(pos.unit_price_eur, lang)} | {_fmt_num(pos.total_price_eur, lang)} | {_cell(delivery)} |"
        )
    lines.append("")
    return lines


def format_pruefbericht_markdown(report: ReconciliationReport, language: str = "de") -> str:
    """Format a ReconciliationReport into the Markdown Prüfbericht (German) / review report (English)."""
    lang = normalize_language(language)
    L = LABELS[lang]
    na = L["na"]

    def tr(text: str) -> str:
        return translate(text, lang)

    offer = report.offer_review
    if offer is not None:
        lines: list[str] = [
            f"# {L['title_offer'].format(id=report.sap_order_id)}",
            "",
            f"**{L['overall']}:** {L[report.overall_status]}",
            f"**{L['customer']}:** {report.customer_name or na}",
            f"**{L['customer_po']}:** `{report.customer_po_number or na}`",
            f"**{L['active_award']}:** `{report.active_po_source or offer.award_source or na}`",
            f"**{L['active_offer']}:** `{report.active_offer_source or offer.offer_source or na}`",
            "",
        ]
    else:
        lines = [
            f"# {L['title'].format(id=report.sap_order_id)}",
            "",
            f"**{L['overall']}:** {L[report.overall_status]}",
            f"**{L['customer']}:** {report.customer_name or na}",
            f"**{L['customer_po']}:** `{report.customer_po_number or na}`",
            f"**{L['active_po']}:** `{report.active_po_source or na}`",
            f"**{L['active_ab']}:** `{report.active_ab_source or na}`",
            "",
        ]

    section = 0

    def heading(label_key: str) -> str:
        nonlocal section
        section += 1
        return f"## {section}. {L[label_key]}"

    # Always present: the verdict at a glance, so nobody has to read the whole table first.
    counts = {sev: sum(1 for f in report.findings if f.severity == sev) for sev in ("RED", "YELLOW", "GREEN")}
    has_po = bool(report.po_basis and report.po_basis.positions) or bool(report.active_po_source)
    has_ab = bool(report.ab_basis and report.ab_basis.positions) or bool(report.active_ab_source)
    if offer is not None:
        has_po = bool(report.active_po_source or offer.award_source)
        has_ab = bool(report.active_offer_source or offer.offer_source)
    lines.append(heading("h_summary"))
    lines.append(
        f"- **{L['sum_findings']}:** "
        + L["sum_counts"].format(red=counts["RED"], yellow=counts["YELLOW"], green=counts["GREEN"])
    )
    lines.append(
        f"- **{L['sum_basis']}:** "
        + L["sum_basis_offer" if offer is not None else "sum_basis_value"].format(
            po=L["present"] if has_po else L["missing"], ab=L["present"] if has_ab else L["missing"]
        )
    )
    open_points = [f for f in report.findings if f.severity in ("RED", "YELLOW")]
    if open_points:
        lines.append(f"- **{L['sum_open']}:**")
        for f in open_points[:8]:
            icon = {"YELLOW": "🟡", "RED": "🔴"}[f.severity]
            lines.append(f"  - {icon} {tr(f.field_or_position)}: {tr(f.explanation_de)}")
        if len(open_points) > 8:
            lines.append(f"  - {L['sum_more'].format(n=len(open_points) - 8)}")
    else:
        lines.append(f"- {L['sum_none_open']}")
    lines.append("")

    # What the report is based on, so a missing AB or unreadable files are never silent.
    lines.append(heading("h_documents"))
    if offer is not None and not report.inspection_available:
        lines.append(f"- ⚠️ {L['docs_list_missing']}")
    lines.append(f"- **{L['docs_in_scope']}:** {len(report.documents_in_scope)}")
    for src in report.documents_in_scope:
        lines.append(f"  - `{src}`")
    lines.append(f"- **{L['docs_out_of_scope']}:** {report.documents_out_of_scope_count}")
    if report.unreadable_files:
        lines.append(f"- **{L['docs_unreadable']}:** {len(report.unreadable_files)}")
        for src in report.unreadable_files:
            lines.append(f"  - `{src}`")
        lines.append(f"  - {L['docs_unreadable_hint']}")
    elif (
        not report.documents_in_scope
        and not report.documents_out_of_scope_count
        and not any(f.category == "CONTAMINATION_QUARANTINED" for f in report.findings)
    ):
        lines.append(f"- ⚠️ {L['docs_none_read']}")
    else:
        lines.append(f"- {L['docs_none_unreadable']}")
    if report.classification_capped_files:
        lines.append(f"- **{L['docs_capped']}:** {len(report.classification_capped_files)}")
        for src in report.classification_capped_files:
            lines.append(f"  - `{src}`")
        lines.append(f"  - {L['docs_capped_hint']}")
    lines.append("")

    if offer is not None:
        # Offer / tender folder: the award, the offer and the values compared.
        lines.append(heading("h_offer"))
        lines.append(f"- **{L['of_customer']}:** {_quoted(offer.customer_name or report.customer_name, na)}")
        lines.append(f"- **{L['of_po_ref']}:** {_quoted(offer.customer_po_number or report.customer_po_number, na)}")
        lines.append(f"- **{L['of_offer_ref']}:** {_quoted(offer.offer_reference or report.sap_order_id, na)}")
        lines.append(f"- **{L['of_offer_date']}:** {_quoted(offer.offer_date, na)}")
        lines.append(f"- **{L['of_award_date']}:** {_quoted(offer.award_date, na)}")
        award_value = f"{format_eur(offer.award_value_eur, lang)} EUR" if offer.award_value_eur is not None else na
        offer_value = f"{format_eur(offer.offer_value_eur, lang)} EUR" if offer.offer_value_eur is not None else na
        lines.append(f"- **{L['of_award_value']}:** {award_value}")
        lines.append(f"- **{L['of_offer_value']}:** {offer_value}")
        lines.append(f"- **{L['of_award_source']}:** {_quoted(offer.award_source or report.active_po_source, na)}")
        lines.append(f"- **{L['of_offer_source']}:** {_quoted(offer.offer_source or report.active_offer_source, na)}")
        lines.append("")
    else:
        # What was actually read from the PO and the AB (also without an AB, so the reader sees the evidence).
        if report.po_basis is not None:
            lines.append(heading("h_po"))
            lines.extend(_header_overview_lines(report.po_basis, L, lang))
        if has_ab:
            lines.append(heading("h_ab"))
            lines.extend(_header_overview_lines(report.ab_basis, L, lang))
        elif report.ab_basis is not None:
            lines.append(heading("h_ab"))
            lines.append(f"- {L['ab_missing']}")
            lines.append("")

    if report.superseded_sources:
        lines.append(heading("h_hierarchy"))
        for src in report.superseded_sources:
            lines.append(f"- **{L['superseded']}:** `{src}`")
        lines.append("")

    if report.storno_positions:
        lines.append(heading("h_storno"))
        for st in report.storno_positions:
            lines.append(f"- {tr(st)}")
        lines.append("")

    if report.quarantined_files:
        lines.append(heading("h_quarantine"))
        for qf in report.quarantined_files:
            lines.append(f"- ⚠️ `{tr(qf)}`")
        lines.append("")

    if report.multimodal_vision_files:
        lines.append(heading("h_vision"))
        for mf in report.multimodal_vision_files:
            lines.append(f"- 🔍 `{mf}`")
        lines.append("")

    lines.append(heading("h_detail_offer" if offer is not None else "h_detail"))
    lines.append("")
    lines.append(L["table_head_offer"] if offer is not None else L["table_head"])
    lines.append("|---|---|---|---|---|---|")
    for f in report.findings:
        icon = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴"}[f.severity]
        lines.append(
            f"| {tr(f.field_or_position)} | {tr(f.po_value)} | {tr(f.ab_value)} | `{f.category}` "
            f"| {icon} {f.severity} | {tr(f.explanation_de)} |"
        )
    lines.append("")

    if report.action_items_de:
        lines.append(heading("h_actions"))
        for idx, act in enumerate(report.action_items_de, 1):
            lines.append(f"{idx}. {tr(act)}")
        lines.append("")

    return "\n".join(lines).strip()


def reconcile_order_package(
    sap_order_id: str,
    po_header: ExtractedOrderHeader,
    ab_header: ExtractedOrderHeader,
    raw_artifacts: list[OrderDocumentArtifact] | None = None,
    po_overrides: list[ExtractedOrderHeader] | None = None,
    ab_amendments: list[ExtractedOrderHeader] | None = None,
    language: str = "de",
    offer_review: OfferReview | None = None,
    inspection_available: bool | None = None,
    unread_payment_terms: dict[str, str | None] | None = None,
) -> ReconciliationReport:
    """Execute full deterministic reconciliation of an SGB DT order package or offer / tender folder.

    `inspection_available` tells "no folder inspection reached the reconciliation" (False) apart from "the folder was
    inspected and is really empty" (True). None means unknown: it is derived from whether any artifact was passed.
    `unread_payment_terms` holds per side (`po`, `ab`) a payment term that was passed but appears in no readable
    document of that side; it is reported instead of compared.
    """
    if inspection_available is None:
        inspection_available = bool(raw_artifacts)
    policy = load_reconciliation_policy()
    classified_artifacts = classify_and_filter_artifacts(
        target_order_id=sap_order_id,
        raw_artifacts=raw_artifacts or [],
        expected_customer_po=po_header.customer_po_number or None,
    )

    resolved = resolve_document_precedence(
        artifacts=classified_artifacts,
        po_header=po_header,
        ab_header=ab_header,
        po_overrides=po_overrides,
        ab_amendments=ab_amendments,
    )

    eff_po = resolved.effective_po or po_header
    eff_ab = resolved.effective_ab or ab_header

    # A price escalation clause is read from the documents, never trusted from the model's JSON.
    clauses = detect_price_escalation_by_side(classified_artifacts)
    for side, header in (("po", eff_po), ("ab", eff_ab)):
        if header.price_escalation_clause:
            continue
        clause = clauses[side] or next(
            (c for tc in header.terms_and_conditions if (c := find_price_escalation_clause(tc))), None
        )
        if clause:
            updated = header.model_copy(update={"price_escalation_clause": clause})
            if side == "po":
                eff_po = updated
            else:
                eff_ab = updated
    findings: list[ReconciliationFinding] = []

    # 1. Record foreign document contamination findings first
    for art in classified_artifacts:
        if art.document_role == "quarantined_foreign":
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"Ordner-Hygiene ({art.relative_path})",
                    po_value=f"Zielauftrag {sap_order_id}",
                    ab_value=f"Fremdbeleg ({', '.join(art.sap_order_ids_found or art.customer_po_numbers_found)})",
                    category="CONTAMINATION_QUARANTINED",
                    severity="RED",
                    explanation_de=art.quarantine_reason or f"Fremdbeleg '{art.relative_path}' isoliert.",
                    recommended_action_de=(
                        f"Datei '{art.relative_path}' aus dem Auftragsordner {sap_order_id} entfernen "
                        f"und in den korrekten Auftragsordner verschieben."
                    ),
                )
            )

    lang = normalize_language(language)
    documents_in_scope = [a.relative_path for a in classified_artifacts if a.is_in_scope and not a.is_quarantined]
    offer_letters = sorted(
        (a for a in classified_artifacts if a.document_role == "offer_letter" and a.is_in_scope and not a.is_quarantined),
        key=_score_artifact_version,
    )
    active_offer_source = offer_letters[-1].relative_path if offer_letters else ""

    if offer_review is not None:
        # Offer / tender folder: requirements, award and offer are compared from the structured offer review.
        findings.extend(review_offer_findings(
                offer_review, documents_in_scope, lang, inspection_available=inspection_available
            ))
    else:
        # 2. Consolidate multi-line PO positions (e.g. transformer + Ester filling) when AB merges them
        consolidated_po_positions, consolidation_findings = _consolidate_po_positions(
            eff_po.positions, eff_ab.positions
        )
        findings.extend(consolidation_findings)

        # 3. Bipartite position matching & line-by-line reconciliation
        pairs, unmatched_po, unmatched_ab = match_positions_bipartite(
            consolidated_po_positions, eff_ab.positions
        )
        for po_pos, ab_pos in pairs:
            findings.extend(_compare_position_pair(po_pos, ab_pos, eff_po, eff_ab, policy))

        for upo in unmatched_po:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"Fehlende AB-Position (PO Pos. {upo.position_number or '?'})",
                    po_value=f"{upo.description} ({upo.quantity:g} Stk)",
                    ab_value="Nicht in aktiver AB enthalten",
                    category="SAP_CORRECTION_REQUIRED",
                    severity="RED",
                    explanation_de=f"Bestellposition '{upo.description}' fehlt in der aktiven Auftragsbestätigung.",
                    recommended_action_de="Fehlende Position in SAP-Auftragsbestätigung ergänzen oder mit Kunden klären.",
                )
            )

        # Without a customer PO every AB item would be reported as "additional"; report the missing PO instead.
        po_missing = not eff_po.positions and bool(eff_ab.positions) and not is_offer_id(sap_order_id)
        for uab in [] if po_missing else unmatched_ab:
            findings.append(
                ReconciliationFinding(
                    field_or_position=f"Zusätzliche AB-Position (AB Pos. {uab.position_number or '?'})",
                    po_value="Nicht separat in PO ausgewiesen",
                    ab_value=f"{uab.description} ({uab.quantity:g} Stk)",
                    category="SAP_CORRECTION_REQUIRED" if (uab.total_price_eur or 0.0) > 0 else "WITHIN_TOLERANCE",
                    severity="RED" if (uab.total_price_eur or 0.0) > 0 else "YELLOW",
                    explanation_de=f"Position '{uab.description}' ist in der AB aufgeführt, jedoch nicht separat in der PO.",
                    recommended_action_de="Prüfen, ob Position im Angebot/Rahmenvertrag enthalten ist.",
                )
            )

        # 4. Header-level comparisons
        findings.extend(_compare_header_fields(eff_po, eff_ab, policy))
        findings.extend(_unread_payment_term_findings(eff_po, eff_ab, unread_payment_terms or {}))

        # 4b. Nothing read from either document: no comparison took place, so the review fails closed.
        if not eff_po.positions and not eff_ab.positions and not is_offer_id(sap_order_id):
            findings.append(
                ReconciliationFinding(
                    field_or_position="Abgleich Bestellung / Auftragsbestätigung",
                    po_value="Keine Positionen ausgelesen",
                    ab_value="Keine Positionen ausgelesen",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=(
                        "Aus Bestellung und Auftragsbestätigung wurden keine Positionen ausgelesen; "
                        "es wurde kein Abgleich durchgeführt."
                    ),
                    recommended_action_de=(
                        "Dokumente prüfen (vorhanden und lesbar) und die Prüfung danach erneut ausführen."
                    ),
                )
            )
        # 4c. Without any SGB order confirmation nothing was compared: never report GREEN ("Freigabe möglich").
        elif not resolved.active_ab_source and not eff_ab.positions:
            findings.append(
                ReconciliationFinding(
                    field_or_position="Auftragsbestätigung (AB)",
                    po_value="Bestellgrundlage: " + (resolved.active_po_source or eff_po.source_filename or "k. A."),
                    ab_value="Keine Auftragsbestätigung im Ordner",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="YELLOW",
                    explanation_de="Es liegt keine SGB-Auftragsbestätigung vor, ein Positionsvergleich war nicht möglich.",
                    recommended_action_de="Auftragsbestätigung bereitstellen und die Prüfung danach erneut ausführen.",
                )
            )

        if po_missing:
            ignored_po_files = [
                a.relative_path
                for a in classified_artifacts
                if a.document_role == "ignored_out_of_scope" and a.relative_path.replace("\\", "/").startswith("01")
            ]
            if resolved.active_po_source:
                po_value = f"Bestellgrundlage: {resolved.active_po_source} (keine Positionen ausgelesen)"
                explanation = "Aus der Kundenbestellung wurden keine Positionen ausgelesen, ein Positionsvergleich war nicht möglich."
            else:
                po_value = "Keine Kundenbestellung erkannt"
                explanation = "Es wurde keine Kundenbestellung erkannt, ein Positionsvergleich war nicht möglich."
            if ignored_po_files:
                explanation += f" Nicht als Bestellung erkannt: {', '.join(ignored_po_files)}."
            findings.append(
                ReconciliationFinding(
                    field_or_position="Kundenbestellung (PO)",
                    po_value=po_value,
                    ab_value="Bestätigungsgrundlage: " + (resolved.active_ab_source or eff_ab.source_filename or "k. A."),
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="YELLOW",
                    explanation_de=explanation,
                    recommended_action_de="Kundenbestellung im Ordner prüfen oder bereitstellen und die Prüfung danach erneut ausführen.",
                )
            )

        # 4d. An offer folder (1100xxxxx) without an offer review: say so, never pass silently as a plain PO/AB check.
        if is_offer_id(sap_order_id):
            lab = LABELS[lang]
            findings.append(
                ReconciliationFinding(
                    field_or_position=lab["f_missing_review_topic"],
                    po_value="—",
                    ab_value="—",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="YELLOW",
                    explanation_de=lab["f_missing_review_expl"].format(id=sap_order_id),
                    recommended_action_de=lab["f_missing_review_action"],
                )
            )

    # 5. Compute overall status and actionable HITL checklist
    severities = {f.severity for f in findings}
    if "RED" in severities:
        overall_status: TrafficLightStatus = "RED"
    elif "YELLOW" in severities:
        overall_status = "YELLOW"
    else:
        overall_status = "GREEN"

    action_items: list[str] = []
    for f in findings:
        if f.severity in ("RED", "YELLOW") and f.recommended_action_de not in action_items:
            action_items.append(f"[{f.category}] {f.recommended_action_de}")

    report = ReconciliationReport(
        sap_order_id=sap_order_id,
        language=lang,
        customer_name=(offer_review.customer_name if offer_review else "") or eff_ab.customer_name or eff_po.customer_name,
        customer_po_number=(offer_review.customer_po_number if offer_review else "")
        or eff_ab.customer_po_number
        or eff_po.customer_po_number,
        overall_status=overall_status,
        active_po_source=resolved.active_po_source,
        active_ab_source=resolved.active_ab_source,
        superseded_sources=resolved.superseded_sources,
        quarantined_files=resolved.quarantined_files,
        multimodal_vision_files=resolved.multimodal_vision_files,
        storno_positions=resolved.storno_positions,
        documents_in_scope=documents_in_scope,
        inspection_available=inspection_available,
        documents_out_of_scope_count=sum(1 for a in classified_artifacts if not a.is_in_scope and not a.is_quarantined),
        unreadable_files=unreadable_entries(classified_artifacts),
        classification_capped_files=capped_files(classified_artifacts),
        offer_review=offer_review,
        active_offer_source=active_offer_source,
        po_basis=eff_po,
        ab_basis=eff_ab,
        findings=findings,
        action_items_de=action_items,
    )
    report.markdown_report_de = format_pruefbericht_markdown(report, lang)
    report.html_report_de = format_pruefbericht_html(report)
    return report
