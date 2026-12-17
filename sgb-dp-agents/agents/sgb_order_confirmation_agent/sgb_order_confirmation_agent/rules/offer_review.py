"""Deterministic evaluation of an offer / tender folder (`Ablage_Angebotsordner`).

The model reads the documents (award letter, offer, costing, tender requirements, clarification letter) and passes
structured facts as `OfferReview`. Everything with one right answer is decided here, not in the prompt:
the evidence rule (a statement counts only with a source file that is part of the folder review), the comparison of
award value and offer price, deadline versus award date, the finding categories and, through them, the traffic light.
"""

from __future__ import annotations

import datetime
import re

from .contamination_guard import normalize_nfc
from .i18n import LABELS, Language
from .models import OfferRequirementItem, OfferReview, ReconciliationFinding

_OFFER_ID_RE = re.compile(r"^1100\d{5}$")
_DATE_DMY_RE = re.compile(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})")
_DATE_ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def is_offer_id(order_id: str) -> bool:
    """Offer / quotation numbers look like `1100xxxxx` (SAP orders are `212xxxxxx`)."""
    return bool(_OFFER_ID_RE.match((order_id or "").strip()))


def parse_date(raw: str | None) -> datetime.date | None:
    """Parse `27.07.2026` or `2026-07-27` (first date in the text); None when there is none."""
    text = raw or ""
    try:
        if m := _DATE_DMY_RE.search(text):
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if m := _DATE_ISO_RE.search(text):
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def format_eur(value: float | None, lang: Language) -> str:
    if value is None:
        return ""
    text = f"{value:,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".") if lang == "de" else text


def _evidence_in_folder(evidence: str, documents: list[str]) -> bool:
    """True when `evidence` names a file of the reviewed folder (file name or path, page numbers allowed)."""
    probe = normalize_nfc(evidence or "").lower()
    if not probe.strip():
        return False
    for doc in documents:
        full = normalize_nfc(doc).lower()
        base = full.rsplit("/", 1)[-1]
        if base in probe or full in probe:
            return True
    return False


def _item_finding(
    item: OfferRequirementItem,
    offer: OfferReview,
    documents: list[str],
    L: dict[str, str],
    inspection_available: bool = True,
) -> ReconciliationFinding:
    evidence_ok = _evidence_in_folder(item.evidence, documents)
    base = dict(
        field_or_position=item.topic,
        po_value=item.requirement or "—",
        ab_value=item.offered or "—",
    )
    note = f" {item.note}" if item.note else ""
    if item.status in ("CONFIRMED", "CLARIFIED"):
        if evidence_ok:
            key = "f_confirmed" if item.status == "CONFIRMED" else "f_clarified"
            return ReconciliationFinding(
                **base,
                category="MATCH",
                severity="GREEN",
                explanation_de=L[key].format(evidence=item.evidence) + note,
                recommended_action_de="",
            )
        shown = item.evidence or L["f_no_evidence_none"]
        # Without any inspected document the evidence cannot be judged either way: say so instead of "no evidence".
        key = "f_no_evidence" if inspection_available else "f_no_scope"
        return ReconciliationFinding(
            **base,
            category="SALES_CLARIFICATION_REQUIRED",
            severity="YELLOW",
            explanation_de=L[key].format(evidence=shown) + note,
            recommended_action_de=L["f_action_evidence"].format(topic=item.topic),
        )
    if item.status == "DEVIATION":
        return ReconciliationFinding(
            **base,
            category="SALES_CLARIFICATION_REQUIRED",
            severity="RED",
            explanation_de=L["f_deviation"] + note,
            recommended_action_de=L["f_action_deviation"].format(topic=item.topic),
        )
    # OPEN
    text = L["f_open_due"].format(due=item.due_date) if item.due_date else L["f_open"]
    due, award = parse_date(item.due_date), parse_date(offer.award_date)
    if due and award and due <= award:
        text += " " + L["f_open_due_before_award"].format(award=offer.award_date)
    return ReconciliationFinding(
        **base,
        category="SALES_CLARIFICATION_REQUIRED",
        severity="YELLOW",
        explanation_de=text + note,
        recommended_action_de=L["f_action_open"].format(topic=item.topic),
    )


def review_offer_findings(
    offer: OfferReview, documents_in_scope: list[str], lang: Language, inspection_available: bool = True
) -> list[ReconciliationFinding]:
    """Findings for an offer / tender folder: value comparison first, then one finding per requirement item."""
    L = LABELS[lang]
    findings: list[ReconciliationFinding] = []

    if offer.award_value_eur is not None and offer.offer_value_eur is not None:
        if abs(offer.award_value_eur - offer.offer_value_eur) < 0.005:
            findings.append(
                ReconciliationFinding(
                    field_or_position=L["f_value_topic"],
                    po_value=f"{format_eur(offer.award_value_eur, lang)} EUR",
                    ab_value=f"{format_eur(offer.offer_value_eur, lang)} EUR",
                    category="MATCH",
                    severity="GREEN",
                    explanation_de=L["f_value_match"].format(value=format_eur(offer.offer_value_eur, lang)),
                    recommended_action_de="",
                )
            )
        else:
            findings.append(
                ReconciliationFinding(
                    field_or_position=L["f_value_topic"],
                    po_value=f"{format_eur(offer.award_value_eur, lang)} EUR",
                    ab_value=f"{format_eur(offer.offer_value_eur, lang)} EUR",
                    category="SALES_CLARIFICATION_REQUIRED",
                    severity="RED",
                    explanation_de=L["f_value_diff"].format(
                        award=format_eur(offer.award_value_eur, lang), offer=format_eur(offer.offer_value_eur, lang)
                    ),
                    recommended_action_de=L["f_value_action"],
                )
            )
    else:
        findings.append(
            ReconciliationFinding(
                field_or_position=L["f_value_topic"],
                po_value=f"{format_eur(offer.award_value_eur, lang)} EUR" if offer.award_value_eur is not None else "—",
                ab_value=f"{format_eur(offer.offer_value_eur, lang)} EUR" if offer.offer_value_eur is not None else "—",
                category="SALES_CLARIFICATION_REQUIRED",
                severity="YELLOW",
                explanation_de=L["f_value_missing"],
                recommended_action_de=L["f_value_action"],
            )
        )

    findings.extend(_item_finding(item, offer, documents_in_scope, L, inspection_available) for item in offer.items)
    return findings
