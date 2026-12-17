"""Deterministic fallback for the header data of a PO / AB: read customer, order number, date, terms from the text.

The model normally fills `po_header` / `ab_header`; when it leaves fields empty the report showed "k. A." although the
documents state them (customer name in the letterhead of the award letter, the Incoterm in the offer). The values
found here only fill fields that are empty; anything the model passed is kept.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from .contamination_guard import extract_po_numbers, normalize_nfc
from .models import OrderDocumentArtifact
from .readability import is_unreadable

_PO_SIDE_ROLES = {"initial_po", "po_amendment"}
_PO_SIDE_NAME_ROLES = _PO_SIDE_ROLES | {"offer_clarification"}  # customer letters: letterhead names the customer
_AB_SIDE_ROLES = {"initial_ab", "ab_amendment", "offer_letter"}

_COMPANY_RE = re.compile(
    r"([A-ZÄÖÜ][\w&.\-ÄÖÜäöüß]*(?:[ \t]+[\w&.\-ÄÖÜäöüß]+){0,4}[ \t]+(?:GmbH(?:[ \t]*&[ \t]*Co\.?[ \t]*KG)?|AG|SE|KG|mbH|e\.\s?V\.))"
)
_OWN_COMPANY_MARKERS = ("starkstrom", "sgb", "smit")
_CUSTOMER_PO_RE = re.compile(r"\b(45\d{8})\b")
_DATE_RE = re.compile(r"\b(\d{1,2}\.\d{1,2}\.\d{4})\b")
_PAYMENT_RE = re.compile(
    r"(?:Zahlungsbedingungen?|Zahlungsziel)[ \t]*:[ \t]*(?:\n[ \t]*)?((?=[^\n]*\d)[^\n]{3,80})"
    r"|(\d{1,3}\s*Tage\s*netto[^\n.;]{0,40})",
    re.IGNORECASE,
)
_PAYMENT_DAYS_RE = re.compile(r"\b(\d{1,3})\s*(?:Tage(?:n)?|days?)\b", re.IGNORECASE)
_AB_ORDER_DATE_RE = re.compile(r"Ihre\s+Bestellung\s+\S+\s+vom\s+(\d{1,2}\.\d{1,2}\.\d{4})", re.IGNORECASE)
_PO_ADDRESS_LABEL_RE = re.compile(r"Lieferad\s*resse[ \t]*:", re.IGNORECASE)
_AB_ADDRESS_LABEL_RE = re.compile(r"Warenempf[aä]nger[ \t]*:", re.IGNORECASE)
_POSTCODE_LINE_RE = re.compile(r"^(?:[A-Z]{1,2}-)?(\d{5})\b")
_OFFER_NUMBER_RE = re.compile(r"(?<!\d)(1100\d{5})(?!\d)")
_OFFER_LINE_RE = re.compile(r"(Ihr\s+Angebot\b[^\n]{0,40}?vom:?[ \t]*\d{1,2}\.\d{1,2}\.\d{4})", re.IGNORECASE)
_ADDRESS_MAX_LINES = 6
_INCOTERM_RE = re.compile(
    r"\b(EXW|FCA|FAS|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)\b((?:[ \t]+[A-ZÄÖÜ][\wäöüß.\-]+){0,3})"
)
_WARRANTY_RE = re.compile(r"Gew[aä]hrleistung\w*[^\n]{0,80}?(\d{1,3})\s*Monate", re.IGNORECASE)


def _customer_name(text: str) -> str | None:
    for m in _COMPANY_RE.finditer(text[:800]):
        name = re.sub(r"\s+", " ", m.group(1)).strip()
        if not any(marker in name.lower() for marker in _OWN_COMPANY_MARKERS):
            return name
    return None


def _first(pattern: re.Pattern[str], text: str, group: int = 1) -> str | None:
    m = pattern.search(text)
    return re.sub(r"\s+", " ", m.group(group)).strip() if m else None


def _payment_terms(text: str) -> str | None:
    m = _PAYMENT_RE.search(text)
    return re.sub(r"\s+", " ", m.group(1) or m.group(2)).strip() if m else None


def _delivery_address(label: re.Pattern[str], text: str) -> tuple[str, str] | None:
    """Address block after `label` up to and including the line that starts with a 5-digit postcode."""
    m = label.search(text)
    if m is None:
        return None
    lines: list[str] = []
    for raw in text[m.end():].split("\n"):
        line = re.sub(r"\s+", " ", raw).strip()
        if not line or (not lines and line.lower() == "firma"):
            continue
        lines.append(line)
        if (pc := _POSTCODE_LINE_RE.match(line)) is not None:
            return ", ".join(lines), pc.group(1)
        if len(lines) >= _ADDRESS_MAX_LINES:
            return None
    return None


def _offer_reference(text: str) -> str | None:
    return _first(_OFFER_NUMBER_RE, text) or _first(_OFFER_LINE_RE, text)


def _customer_po_number(filename: str, text: str) -> str | None:
    return _first(_CUSTOMER_PO_RE, filename) or _first(_CUSTOMER_PO_RE, text) or next(iter(extract_po_numbers(text)), None)


def extract_header_hints(artifacts: Iterable[OrderDocumentArtifact]) -> dict[str, dict[str, Any]]:
    """Header values found in the text of the in-scope documents, per side (`po` = customer, `ab` = SGB)."""
    hints: dict[str, dict[str, Any]] = {"po": {}, "ab": {}}

    def put(side: str, key: str, value: Any) -> None:
        if value not in (None, "") and key not in hints[side]:
            hints[side][key] = value

    for art in artifacts:
        if not art.is_in_scope or art.is_quarantined:
            continue
        text = normalize_nfc(art.extracted_text)
        if not text.strip():
            continue
        name = normalize_nfc(art.filename)
        role = art.document_role
        if role in _PO_SIDE_NAME_ROLES:
            put("po", "customer_name", _customer_name(text))
            put("po", "customer_po_number", _customer_po_number(name, text))
        if role in _PO_SIDE_ROLES:
            put("po", "order_date", _first(_DATE_RE, text[:1500]))
            put("po", "payment_terms", _payment_terms(text))
            put("po", "quote_reference", _offer_reference(text))
            if (addr := _delivery_address(_PO_ADDRESS_LABEL_RE, text)) is not None:
                put("po", "delivery_address", addr[0])
                put("po", "delivery_postal_code", addr[1])
            if (m := _INCOTERM_RE.search(text)) is not None:
                put("po", "incoterms", f"{m.group(1)}{m.group(2)}".strip())
            put("po", "source_filename", art.relative_path)
        if role in _AB_SIDE_ROLES:
            put("ab", "payment_terms", _payment_terms(text))
            put("ab", "order_date", _first(_AB_ORDER_DATE_RE, text))
            put("ab", "quote_reference", _offer_reference(text))
            if (addr := _delivery_address(_AB_ADDRESS_LABEL_RE, text)) is not None:
                put("ab", "delivery_address", addr[0])
                put("ab", "delivery_postal_code", addr[1])
            if (m := _INCOTERM_RE.search(text)) is not None:
                put("ab", "incoterms", f"{m.group(1)}{m.group(2)}".strip())
            if (w := _first(_WARRANTY_RE, text)) is not None:
                put("ab", "warranty_months", int(w))
            put("ab", "source_filename", art.relative_path)
    return hints


def apply_header_hints(raw_header: dict[str, Any], hints: dict[str, Any]) -> dict[str, Any]:
    """Fill the empty fields of a header dict from `hints`; fields the model supplied are never overwritten."""
    out = dict(raw_header)
    for key, value in (hints or {}).items():
        if out.get(key) in (None, "", 0) and value not in (None, ""):
            out[key] = value
    return out


def merge_hints(primary: dict[str, dict[str, Any]], fallback: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per side: values of `primary`, missing keys taken from `fallback`."""
    return {
        side: {**(fallback.get(side) or {}), **(primary.get(side) or {})} for side in ("po", "ab")
    }


def payment_days_in_documents(artifacts: Iterable[OrderDocumentArtifact]) -> dict[str, list[int]]:
    """Day counts ("21 Tage") in the readable text per side: `ab` = SGB documents, `po` = every other in-scope file."""
    days: dict[str, set[int]] = {"po": set(), "ab": set()}
    for art in artifacts:
        if not art.is_in_scope or art.is_quarantined or is_unreadable(art):
            continue
        side = "ab" if art.document_role in _AB_SIDE_ROLES else "po"
        days[side].update(int(d) for d in _PAYMENT_DAYS_RE.findall(normalize_nfc(art.extracted_text)))
    return {side: sorted(values) for side, values in days.items()}


def drop_unread_payment_terms(
    raw_header: dict[str, Any], hints: dict[str, Any], days_in_documents: list[int] | None
) -> tuple[dict[str, Any], str | None]:
    """Replace a payment term whose day count appears in no readable document of its side.

    Such a value was not read from the documents (e.g. the order PDF was unreadable) and must not become a finding.
    It is replaced by the term found in the document text, or left empty. Returns the header and the dropped value.
    `days_in_documents` None means the documents are unknown here; nothing is checked then.
    """
    value = raw_header.get("payment_terms")
    match = _PAYMENT_DAYS_RE.search(str(value or ""))
    if days_in_documents is None or match is None or int(match.group(1)) in days_in_documents:
        return raw_header, None
    return {**raw_header, "payment_terms": (hints or {}).get("payment_terms")}, str(value)
