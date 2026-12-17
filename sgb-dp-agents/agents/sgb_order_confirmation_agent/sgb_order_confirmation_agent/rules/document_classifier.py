"""Multi-layered, content-driven document classification engine."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Callable

from sgb_agent_monitoring import get_finops_labels

from .contamination_guard import extract_po_numbers, extract_sap_order_ids, normalize_nfc
from .models import (
    ClassificationResult,
    DocumentRole,
    DocumentSubCategory,
    InferenceMethod,
    OrderDocumentArtifact,
)

logger = logging.getLogger(__name__)

FILENAME_RULES: list[tuple[re.Pattern[str], DocumentRole, DocumentSubCategory, float]] = [
    # Existing audit reports
    (re.compile(r"^00_pr[uü]fbericht.*\.md$", re.I), "existing_audit_report", "generic_document", 0.99),
    (re.compile(r".*pr[uü]fbericht_212\d{6}\.(md|html)$", re.I), "existing_audit_report", "generic_document", 0.95),

    # SGB AB Amendments
    (re.compile(r".*([aä]nderung.*zur.*ab|aenderung.*ab).*212\d{6}.*\.pdf$", re.I), "ab_amendment", "sgb_ab", 0.95),
    (re.compile(r".*ab.*rev\d+.*\.pdf$", re.I), "ab_amendment", "sgb_ab", 0.85),

    # SGB Initial AB
    (re.compile(r"^ab[_\s-]?212\d{6}.*\.pdf$", re.I), "initial_ab", "sgb_ab", 0.95),
    (re.compile(r".*auftragsbest[aä]tigung.*212\d{6}.*\.pdf$", re.I), "initial_ab", "sgb_ab", 0.90),
    (re.compile(r".*(auftragsbest[aä]tigung|order.*confirmation|\bconfirmation\b).*\.pdf$", re.I), "initial_ab", "sgb_ab", 0.85),

    # Customer PO Amendments
    (re.compile(r".*(bestell[aä]nderung|[aä]nderung.*auftrag|change.*order|revision.*po|revised.*po).*\.pdf$", re.I), "po_amendment", "customer_po", 0.90),

    # Customer Initial PO & Tender Awards
    (re.compile(r".*(zuschlagserteilung|beauftragung).*\.(pdf|msg)$", re.I), "initial_po", "customer_po", 0.90),
    (re.compile(r".*(bestellung|purchase.*order|\border[_\s-]|kunde.*po).*\.pdf$", re.I), "initial_po", "customer_po", 0.85),
    (re.compile(r"^kw[_\s-]?\d+.*bestellung.*\.pdf$", re.I), "initial_po", "customer_po", 0.90),
    (re.compile(r"^po[_\s-]?\d+.*\.pdf$", re.I), "initial_po", "customer_po", 0.85),
    (re.compile(r"^\d{7,10}_\d{7,10}\.pdf$", re.I), "initial_po", "customer_po", 0.40),  # Ambiguous numeric filename like 20929309_22500289.pdf

    # SGB Outgoing Offer & Tender Documents
    (re.compile(r".*(sgb[-_]angebot|angebotsschreiben|angebotsblatt).*\.pdf$", re.I), "internal_sales_release", "sgb_ab", 0.85),
    (re.compile(r".*vorkalkulation.*\.pdf$", re.I), "internal_sales_release", "customer_po", 0.85),

    # Control sheets & Tender Checklists
    (re.compile(r"^(übersicht|uebersicht|kontrollblatt|212\d{6})\.(docx|odt)$", re.I), "control_sheet", "control_sheet", 0.95),
    (re.compile(r".*(vertragscheckliste|abweichungsliste).*\.(docx?|xlsx?)$", re.I), "control_sheet", "control_sheet", 0.90),

    # Out of scope: Shop Floor Werksauftrag
    (re.compile(r"^212\d{6}\+\d{2}.*\.pdf$", re.I), "ignored_out_of_scope", "shop_floor_order", 0.99),
    (re.compile(r".*werksauftrag.*\.pdf$", re.I), "ignored_out_of_scope", "shop_floor_order", 0.95),

    # Out of scope: Quality Test Protocols
    (re.compile(r".*(pr[uü]fprotokoll|werkspr[uü]fzeugnis|test.*report).*\.pdf$", re.I), "ignored_out_of_scope", "test_protocol", 0.95),

    # Out of scope: Invoices and Delivery Notes
    (re.compile(r"^281134\d{3}\.pdf$", re.I), "ignored_out_of_scope", "invoice", 0.95),
    (re.compile(r".*(rechnung|invoice|gutschrift).*\.(pdf|msg)$", re.I), "ignored_out_of_scope", "invoice", 0.95),
    (re.compile(r"^271118\d{3}\.pdf$", re.I), "ignored_out_of_scope", "delivery_note", 0.95),
    (re.compile(r".*lieferschein.*\.pdf$", re.I), "ignored_out_of_scope", "delivery_note", 0.95),

    # Out of scope: Drawings and Specs
    (re.compile(r".*(ma[sß]bild|spezifikation|zeichnung|dimension).*\.pdf$", re.I), "ignored_out_of_scope", "technical_drawing", 0.95),
    (re.compile(r".*\.(dwg|dxf|step|stp|igs)$", re.I), "ignored_out_of_scope", "technical_drawing", 0.99),

    # Email overrides
    (re.compile(r".*(lieferterminverschiebung|preisanpassung|storno|kl[aä]rung|reschedule).*\.msg$", re.I), "schriftverkehr_override", "email_correspondence", 0.90),
    (re.compile(r".*\.msg$", re.I), "schriftverkehr_override", "email_correspondence", 0.70),
]


_OFFER_CLARIFICATION_NAME_RE = re.compile(r"nachforderung|aufkl[aä]rung", re.I)
_OFFER_TENDER_NAME_RE = re.compile(
    r"verfahrensbedingungen|technische[_\s]+spezifikationen?|aufforderung[_\s]+(?:zur[_\s]+)?(?:abgabe|sgb)|leistungsverzeichnis",
    re.I,
)
_OFFER_LETTER_NAME_RE = re.compile(r"standardangebot[-_\s]*1100\d{5}|angebotsschreiben|sgb[-_\s]angebot[-_\s]*1100\d{5}\.pdf", re.I)
_OFFER_CALC_NAME_RE = re.compile(r"angebotskalkulation|vorkalkulation|angebot[-_\s]*\d+[-_\s]*\d*[-_\s]*berechnung", re.I)
_OFFER_CHECKLIST_NAME_RE = re.compile(r"vertragscheckliste", re.I)
_OFFER_DOC_SUFFIXES = (".pdf", ".docx", ".doc", ".xlsx", ".xlsm")


def classify_offer_document(
    filename: str, text: str
) -> tuple[DocumentRole, DocumentSubCategory, float, str] | None:
    """Recognise documents of an offer / tender folder (`Ablage_Angebotsordner`) by name and content tokens.

    Offer letter, costing, tender requirements and the customer's clarification letter are evidence for the
    offer-versus-award review; without these rules they fell out of scope (or were mistaken for purchase orders).
    """
    name = normalize_nfc(filename)
    lower = name.lower()
    head = normalize_nfc(text)[:8000].lower()
    if not lower.endswith(_OFFER_DOC_SUFFIXES):
        return None
    if _OFFER_CLARIFICATION_NAME_RE.search(lower) or (
        "nachforderung" in head and "aufklärung" in head and "ihr angebot nr" in head
    ):
        return "offer_clarification", "clarification_letter", 0.92, "Nachforderung/Aufklärung des Kunden zum Angebot"
    if _OFFER_CHECKLIST_NAME_RE.search(lower):
        # Internal contract checklist: deviation approvals are evidence, so it is decided by rule, not by the LLM fallback.
        return "control_sheet", "control_sheet", 0.92, "Vertragscheckliste (interne Freigaben)"
    if lower.endswith((".pdf", ".docx", ".doc")) and _OFFER_TENDER_NAME_RE.search(lower):
        return "tender_requirements", "tender_requirements", 0.90, "Vergabeunterlage (Anforderungen des Kunden)"
    if lower.endswith(".pdf") and _OFFER_LETTER_NAME_RE.search(lower):
        return "offer_letter", "offer_letter", 0.92, "SGB-Angebotsschreiben"
    if _OFFER_CALC_NAME_RE.search(lower) or "gesamtverkaufspreis" in head:
        return "offer_calculation", "offer_calculation", 0.90, "Angebotskalkulation (intern)"
    return None


_DRAWING_TITLES = r"ma(?:ß|ss)bild(?:er)?|technische spezifikation(?:en)?|spezifikation(?:en)?|abmessungen und gewichte|dimension drawing|general arrangement"
_DRAWING_META = {"matched": "drawing_tokens", "detected_doc_type_raw": "Maßbild"}
_TITLE_LINES = 15
_EMAIL_HEADER_LINES = 6
_SGB_MAIL_DOMAINS = ("sgb-smit", "sgb-trafo", "starkstrom")
_EMAIL_HEADER_RE = re.compile(r"^(?:von|from|betreff|subject):", re.M)
_EMAIL_SENDER_RE = re.compile(r"^(?:von|from):[^\n]*?([\w.+-]+@[\w.-]+)", re.M)
_CHANGE_REQUEST_RE = re.compile(
    r"\b(?:ändern|aendern|änderung|aenderung|anpassen|bestelländerung|bestellaenderung|change|amend\w*)\b"
)


def _has_title(lines: list[str], tokens: str, is_email: bool) -> bool:
    """True when the document carries one of the tokens as its title.

    E-mails are searched in full, as substrings: a mail's subject and quoted thread say what it carries. Other documents
    count a token only when a line in the title area starts with it, or a line consists of it alone, as the
    SGB print layout puts the title ("Rechnung Kopie", "Auftragsbestätigung") after the body text. A token
    inside a sentence ("Dokumentation: Prüfprotokoll", "E-Rechnungsverordnung") is not a title.
    """
    if is_email:
        return bool(re.search(tokens, "\n".join(lines)))
    top = "\n".join(lines[:_TITLE_LINES])
    if re.search(rf"^(?:{tokens})(?!\w)", top, re.M):
        return True
    return bool(re.search(rf"^(?:{tokens})(?:\s+(?:kopie|original|duplikat))?$", "\n".join(lines), re.M))


def _email_sender(lines: list[str]) -> str | None:
    """The sender address when the document opens with an e-mail header, else None ("" for no address)."""
    top = "\n".join(lines[:_EMAIL_HEADER_LINES])
    if not _EMAIL_HEADER_RE.search(top):
        return None
    sender = _EMAIL_SENDER_RE.search(top)
    return sender.group(1) if sender else ""


def score_content_fingerprint(
    text: str,
    filename: str = "",
) -> tuple[DocumentRole | None, DocumentSubCategory | None, float, dict[str, Any]]:
    """Layer 1: Calculate role confidence from text headers, corporate signatures, and layout tokens."""
    norm_text = normalize_nfc(text)
    if not norm_text or len(norm_text.strip()) < 30:
        return None, None, 0.0, {"reason": "insufficient_text"}

    head = norm_text[:4000].lower()
    tail = norm_text[-1500:].lower()
    full_sample = f"{head}\n{tail}"

    # Extract detected issuer by evaluating customer vs SGB presence and role (vendor vs issuer)
    customer_candidates = (
        ("uesa", "UESA GmbH"),
        ("enercity", "enercity Netz GmbH"),
        ("stadtwerke cham", "Stadtwerke Cham GmbH"),
        ("stadtwerke musterstadt", "Stadtwerke Musterstadt GmbH"),
        ("stadtwerke neustadt", "Stadtwerke Neustadt"),
        ("nord-hafen logistik", "Nord-Hafen Logistik GmbH"),
        ("metropolnetz", "MetropolNetz Verteilnetz GmbH"),
        ("mitnetz", "MITNETZ STROM"),
        ("pfalzwerke", "Pfalzwerke Netz AG"),
        ("ewr", "EWR Netz GmbH"),
        ("kew", "KEW AG"),
        ("siemens", "Siemens Energy"),
        ("gritec", "Gritec GmbH"),
        ("westnetz", "Westnetz GmbH"),
        ("stromnetz berlin", "Stromnetz Berlin GmbH"),
        ("stromnetz hamburg", "Stromnetz Hamburg GmbH"),
        ("e.on", "E.ON SE"),
        ("eon", "E.ON SE"),
        ("syna", "Syna GmbH"),
        ("netze bw", "Netze BW GmbH"),
        ("bayernwerk", "Bayernwerk Netz GmbH"),
        ("lew", "LEW Verteilnetz GmbH"),
        ("avacon", "Avacon Netz GmbH"),
        ("tennet", "TenneT TSO GmbH"),
        ("50hertz", "50Hertz Transmission GmbH"),
        ("amprion", "Amprion GmbH"),
        ("transnetbw", "TransnetBW GmbH"),
        ("deutsche bahn", "DB Energie GmbH"),
        ("db energie", "DB Energie GmbH"),
        ("schneider electric", "Schneider Electric"),
        ("abb", "ABB"),
        ("hitachi", "Hitachi Energy"),
        ("sma solar", "SMA Solar Technology AG"),
        ("vattenfall", "Vattenfall"),
        ("rwe", "RWE"),
        ("eaton", "Eaton"),
        ("alstom", "Alstom"),
        ("infraserv", "InfraServ"),
        ("currenta", "Currenta"),
    )
    customer_hits: list[tuple[int, str]] = []
    for kw, display_name in customer_candidates:
        hit = re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", head)
        if hit:
            customer_hits.append((hit.start(), display_name))
    sgb_indices = [
        head.find(kw)
        for kw in (
            "sächsisch-bayerische starkstrom",
            "saechsisch-bayerische starkstrom",
            "starkstrom-gerätebau",
            "starkstrom-geraetebau",
            "sgb neumark",
            "sgb-smit",
        )
        if head.find(kw) != -1
    ]
    first_sgb = min(sgb_indices) if sgb_indices else None
    first_cust = min(customer_hits, key=lambda x: x[0]) if customer_hits else None

    sgb_as_vendor = bool(
        re.search(
            r"(?:lieferant|vendor|empf[aä]nger|auftragnehmer|supplier)\s*:?\s*[^\n\r]{0,40}(?:s[aä]chsisch|starkstrom|sgb)",
            head,
        )
    )

    detected_issuer: str | None = None
    if first_cust and (sgb_as_vendor or first_sgb is None or first_cust[0] < first_sgb):
        detected_issuer = first_cust[1]
    elif first_sgb is not None:
        detected_issuer = "SGB Neumark"
    elif first_cust:
        detected_issuer = first_cust[1]
    else:
        lines = [line.strip() for line in norm_text[:1000].splitlines() if line.strip()]
        for line in lines[:5]:
            line_l = line.lower()
            if any(s in line_l for s in ("gmbh", "ag", "kg", "inc", "corp", "ltd", "stadtwerke")):
                if not any(sgb_kw in line_l for sgb_kw in ("starkstrom", "sgb", "sächsisch")):
                    detected_issuer = line
                    break

    # 0. Noise & Personal/Administrative Document Filtering (Contamination Guard)
    noise_tokens = (
        "urlaubsantrag",
        "urlaubsplan",
        "urlaubsliste",
        "reisekosten",
        "reisekostenabrechnung",
        "spesenabrechnung",
        "gehaltsabrechnung",
        "entgeltabrechnung",
        "meeting minutes",
        "besprechungsnotizen",
        "weekly sync",
        "team sync",
        "speiseplan",
        "kantinenplan",
        "lunch menu",
        "persönliche notizen",
        "personal notes",
        "notizen zur besprechung",
        "lebenslauf",
        "curriculum vitae",
        "bewerbung",
    )
    if any(k in head for k in noise_tokens):
        return "ignored_out_of_scope", "generic_document", 0.95, {
            "matched": "noise_disqualification_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Allgemeines Dokument / Notiz",
        }

    # 1. Out-of-scope checks match document titles, not mentions (see _has_title).
    lines = [line.strip() for line in head.splitlines() if line.strip()]
    sender = _email_sender(lines)
    is_email = sender is not None or filename.lower().endswith(".msg")
    if _has_title(lines, r"\b(?:rechnung(?:en)?|gutschrift(?:en)?|rechnungs-?nr|rechnungsdatum|invoice|credit note|tax invoice)\b", is_email) or "281134" in head:
        return "ignored_out_of_scope", "invoice", 0.95, {
            "matched": "invoice_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Rechnung",
        }

    if (
        _has_title(lines, r"lieferschein(?:-nr\.?)?|warenbegleitschein|versandanzeige|delivery note|packing slip|shipping advice", is_email)
        or "271118" in head
    ):
        return "ignored_out_of_scope", "delivery_note", 0.95, {
            "matched": "delivery_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Lieferschein",
        }

    if (
        _has_title(lines, r"werksauftrag|fertigungsauftrag|arbeitsplan|stückliste|stueckliste|laufkarte|shop floor order|production order", is_email)
        or re.search(r"212\d{6}\+\d{2}", head)
    ):
        return "ignored_out_of_scope", "shop_floor_order", 0.95, {
            "matched": "shop_order_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Werksauftrag",
        }

    if _has_title(lines, r"(?:prüf|pruf|abnahme|mess)protokolle?|werks(?:prüf|pruef)zeugnis(?:se)?|routine test reports?|test certificates?", is_email):
        return "ignored_out_of_scope", "test_protocol", 0.95, {
            "matched": "test_protocol_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Prüfprotokoll",
        }

    # A customer e-mail asking for a change is a PO amendment, even when it mentions a drawing or specification;
    # a customer e-mail is never an SGB order confirmation, even when it quotes one in the subject.
    customer_email = bool(sender) and not any(d in sender for d in _SGB_MAIL_DOMAINS)
    if customer_email and _CHANGE_REQUEST_RE.search(head):
        return "po_amendment", "customer_po", 0.95, {
            "matched": "customer_change_email",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Bestelländerung (E-Mail des Kunden)",
        }

    if is_email and _has_title(lines, _DRAWING_TITLES, is_email):
        return "ignored_out_of_scope", "technical_drawing", 0.90, _DRAWING_META | {"detected_issuer": detected_issuer}

    # 2. Existing audit report
    if (
        "prüfbericht — auftragsbestätigungs-abgleich" in head
        or "prufbericht — auftragsbestatigungs-abgleich" in head
        or "reconciliation report" in head
        or "sgb order confirmation audit" in head
        or ("prüfbericht" in head and any(k in full_sample for k in ("gesamtstatus: green", "gesamtstatus: red", "gesamtstatus: yellow")))
    ):
        return "existing_audit_report", "generic_document", 0.99, {
            "matched": "audit_report_tokens",
            "detected_issuer": "SGB Order Confirmation Agent",
            "detected_doc_type_raw": "Prüfbericht",
        }

    # 3. Control sheet
    if any(k in head for k in ("kontrollblatt zur auftragsprüfung", "kontrollblatt zur auftragspruefung", "vertriebsauftrag", "trafo-typ")):
        return "control_sheet", "control_sheet", 0.95, {
            "matched": "control_sheet_tokens",
            "detected_issuer": "SGB Neumark",
            "detected_doc_type_raw": "Kontrollblatt",
        }

    # 4. SGB AB vs AB Amendment
    has_sgb_header = any(
        k in head
        for k in (
            "sächsisch-bayerische starkstrom",
            "saechsisch-bayerische starkstrom",
            "starkstrom-gerätebau",
            "starkstrom-geraetebau",
            "sgb",
            "neumark",
            "sgb-smit",
            "regensburg",
        )
    )
    if any(
        k in head
        for k in (
            "änderung zur auftragsbestätigung",
            "aenderung zur auftragsbestaetigung",
            "änderung zur ab",
            "aenderung zur ab",
            "auftragsänderung sgb",
            "auftragsaenderung sgb",
            "korrektur zur auftragsbestätigung",
            "ersatz für unsere auftragsbestätigung",
            "ersatz fuer unsere auftragsbestaetigung",
            "nachtrag zur auftragsbestätigung",
            "amendment to order confirmation",
            "revised order confirmation",
        )
    ):
        return "ab_amendment", "sgb_ab", 0.95, {
            "matched": "ab_amendment_tokens",
            "detected_issuer": detected_issuer or "SGB Neumark",
            "detected_doc_type_raw": "Änderung zur Auftragsbestätigung",
        }

    if not customer_email and _has_title(
        lines, r"auftragsbestätigung|auftragsbestaetigung|order confirmation|sales order confirmation", is_email
    ):
        if has_sgb_header or "ihre bestellung" in head or "orgalime" in full_sample or "auftrags-nr" in head or "auftragsnummer" in head:
            raw_title = "Auftragsbestätigung" if ("auftragsbestätigung" in head or "auftragsbestaetigung" in head) else "Order Confirmation"
            return "initial_ab", "sgb_ab", 0.95, {
                "matched": "ab_tokens",
                "detected_issuer": detected_issuer or "SGB Neumark",
                "detected_doc_type_raw": raw_title,
            }

    # An SGB AB lists "Technische Spezifikation" and "Maßbild" as attachments, so a document is
    # judged a drawing only after it was ruled out as an AB.
    if _has_title(lines, _DRAWING_TITLES, is_email):
        return "ignored_out_of_scope", "technical_drawing", 0.90, _DRAWING_META | {"detected_issuer": detected_issuer}

    # 5. Customer PO vs PO Amendment
    if any(
        k in head
        for k in (
            "bestelländerung",
            "bestellaenderung",
            "änderung zur bestellung",
            "aenderung zur bestellung",
            "änderung der bestellung",
            "korrektur zur bestellung",
            "change order",
            "po amendment",
            "purchase order revision",
            "revised purchase order",
            "stornieren und ersetzen",
        )
    ):
        return "po_amendment", "customer_po", 0.95, {
            "matched": "po_amendment_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "Bestelländerung",
        }

    if any(
        k in head
        for k in (
            "bestellung",
            "purchase order",
            "wir bestellen",
            "we hereby order",
            "bestell-nr",
            "bestellnummer",
            "kaufauftrag",
            "auftragserteilung",
            "bestellschein",
            "vendor no",
            "lieferanten-nr",
            "zuschlagserteilung",
            "beauftragung",
        )
    ):
        raw_title = "Purchase Order" if ("purchase order" in head or "we hereby order" in head) else "Bestellung"
        return "initial_po", "customer_po", 0.90, {
            "matched": "po_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": raw_title,
        }

    # 6. Email correspondence
    if any(k in head for k in ("von:", "from:", "gesendet:", "sent:", "betreff:", "subject:")) and any(
        k in full_sample
        for k in (
            "termin",
            "liefertermin",
            "verschiebung",
            "preisanpassung",
            "storno",
            "kompensation",
            "stornierung bestätigt",
            "delivery reschedule",
            "price adjustment",
            "reschedule",
        )
    ):
        return "schriftverkehr_override", "email_correspondence", 0.85, {
            "matched": "email_override_tokens",
            "detected_issuer": detected_issuer,
            "detected_doc_type_raw": "E-Mail Schriftverkehr",
        }

    # 7. Internal sales release
    if any(
        k in head
        for k in (
            "angebot aktualisieren",
            "trafodummy",
            "messekessel",
            "vertriebsfreigabe",
            "vorabfreigabe",
            "kalkulationsblatt",
            "susen_gritec",
            "angebotsschreiben",
            "vorkalkulation",
        )
    ):
        return "internal_sales_release", "customer_po", 0.85, {
            "matched": "internal_sales_tokens",
            "detected_issuer": "SGB Neumark Vertrieb",
            "detected_doc_type_raw": "Vertriebsfreigabe",
        }

    return None, None, 0.0, {"reason": "no_clear_token_match"}


def score_filename_heuristics(
    filename: str,
    subfolder: str = "",
) -> tuple[DocumentRole | None, DocumentSubCategory | None, float, str]:
    """Layer 2: Match filename patterns and apply optional folder boost."""
    norm_name = normalize_nfc(filename).strip()
    norm_sub = normalize_nfc(subfolder).strip()

    role: DocumentRole | None = None
    sub_cat: DocumentSubCategory | None = None
    confidence = 0.0
    rationale = ""

    for pattern, r, sc, conf in FILENAME_RULES:
        if pattern.match(norm_name):
            role = r
            sub_cat = sc
            confidence = conf
            rationale = f"Matched filename regex: {pattern.pattern}"
            break

    # Apply optional subtle folder hint (+0.05) if subfolder aligns with role
    if role:
        if norm_sub.startswith("01_") and role in ("initial_po", "po_amendment", "internal_sales_release"):
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("03_") and role in ("initial_ab", "ab_amendment"):
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("06_") and role == "schriftverkehr_override":
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith(("02_", "04_", "05_")) and role == "ignored_out_of_scope":
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("010") and role in ("initial_po", "control_sheet"):
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("020") and role in ("internal_sales_release", "control_sheet", "schriftverkehr_override"):
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("030") and role in ("initial_ab", "internal_sales_release"):
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith(("040", "050")) and role == "ignored_out_of_scope":
            confidence = min(1.0, confidence + 0.05)
        elif norm_sub.startswith("060") and role == "control_sheet":
            confidence = min(1.0, confidence + 0.05)

    return role, sub_cat, confidence, rationale


_LLM_FALLBACK_TIMEOUT_MS = 25_000
# Reading the full text of a PDF page by page takes longer than classifying a text sample; 25 s ended in
# DEADLINE_EXCEEDED for a three-page order with a broken font, and the order was then compared without its text.
_LLM_VISION_TIMEOUT_MS = 120_000
_LLM_FALLBACK_MAX_OUTPUT_TOKENS = 8192


def classify_document_llm_fallback(
    artifact: OrderDocumentArtifact,
    target_order_id: str,
) -> ClassificationResult | None:
    """Call lightweight Gemini 2.5 Flash / Multimodal vision to classify ambiguous or scanned files.

    Returns ClassificationResult on success, or None to fall back to heuristics on timeout/error.
    """
    try:
        from google import genai
        from google.genai import types

        from ..workflow.model_errors import CLASSIFIER_RETRY_OPTIONS

        # Hard per-call timeout: a slow model call must not stall the whole folder inspection.
        reads_pdf = bool(artifact.needs_multimodal_vision and artifact.raw_pdf_bytes)
        client = genai.Client(
            http_options=types.HttpOptions(
                timeout=_LLM_VISION_TIMEOUT_MS if reads_pdf else _LLM_FALLBACK_TIMEOUT_MS,
                retry_options=CLASSIFIER_RETRY_OPTIONS,
            )
        )

        contents = []
        prompt = (
            "You are an expert SGB Distribution Transformer (DT) document classifier.\n"
            "Classify the given document into exactly ONE role from this taxonomy:\n"
            "- initial_po: Customer Purchase Order establishing original commercial terms.\n"
            "- po_amendment: Customer change order / revision modifying an existing PO.\n"
            "- internal_sales_release: Internal SGB pre-calculation, offer update, or sales release.\n"
            "- initial_ab: Official SGB Auftragsbestätigung (order confirmation) issued to customer.\n"
            "- ab_amendment: SGB Änderung zur Auftragsbestätigung revising order terms or storno.\n"
            "- schriftverkehr_override: Email correspondence confirming price, delivery week, or scope change.\n"
            "- control_sheet: Internal SGB Kontrollblatt zur Auftragsprüfung (.docx / .odt checklist).\n"
            "- existing_audit_report: Prior agent reconciliation report (Prüfbericht).\n"
            "- ignored_out_of_scope: Factory order (Werksauftrag), test protocol (Prüfprotokoll), dimension drawing (Maßbild), invoice (Rechnung), or delivery note (Lieferschein).\n"
            "- quarantined_foreign: Belongs entirely to a different SAP order ID.\n\n"
            f"Target SAP Order ID: {target_order_id}\n"
            f"Filename: {artifact.filename}\n"
            f"Subfolder: {artifact.subfolder}\n"
        )

        schema_fields = (
            '  "role": "<DocumentRole>",\n'
            '  "sub_category": "<customer_po|sgb_ab|control_sheet|email_correspondence|invoice|delivery_note|shop_floor_order|test_protocol|technical_drawing|spec_sheet|generic_document>",\n'
            '  "confidence": <float between 0.0 and 1.0>,\n'
            '  "detected_issuer": "<Entity name, e.g. UESA GmbH or SGB Neumark>",\n'
            '  "detected_doc_type_raw": "<Original heading, e.g. Bestellung or Auftragsbestätigung>",\n'
            '  "detected_sap_order_ids": ["<9-digit IDs>"],\n'
            '  "detected_customer_pos": ["<PO numbers>"],\n'
            '  "rationale": "<Concise 1-sentence explanation>"'
        )

        if reads_pdf:
            contents.append(types.Part.from_bytes(data=artifact.raw_pdf_bytes, mime_type="application/pdf"))
            prompt += "Extract the full text of the document and provide it in the JSON output as well.\n\n"
            schema_fields += ',\n  "extracted_text": "<Full OCR text extraction>"\n'
        else:
            prompt += f"Document Text Sample:\n{artifact.extracted_text[:3000]}\n\n"
            schema_fields += '\n'

        prompt += (
            "Return a JSON object conforming exactly to this schema:\n"
            "{\n"
            + schema_fields +
            "}"
        )
        contents.append(prompt)

        config_kwargs: dict[str, Any] = {
            "temperature": 0.0,
            "response_mime_type": "application/json",
            "max_output_tokens": _LLM_FALLBACK_MAX_OUTPUT_TOKENS,
        }
        # Gemini Developer API rejects Vertex-only billing labels (400 INVALID_ARGUMENT).
        if getattr(client, "vertexai", False):
            config_kwargs["labels"] = get_finops_labels("sgb_order_confirmation_agent")

        response = client.models.generate_content(
            model=os.environ.get("AGENT_MODEL", "gemini-3.8-flash"),
            contents=contents,
            config=types.GenerateContentConfig(**config_kwargs),
        )

        if not response or not response.text:
            return None

        try:
            data = json.loads(response.text)
        except json.JSONDecodeError as exc:
            logger.warning("JSON decode failed from Gemini fallback (likely truncated on large PDF), falling back to heuristic: %s", exc)
            return None

        if artifact.needs_multimodal_vision and "extracted_text" in data:
            extracted = data.get("extracted_text") or ""
            if extracted.strip():
                artifact.extracted_text = extracted
                artifact.extraction_status = "OK"
                artifact.error_message = None

        role: DocumentRole = data.get("role", "ignored_out_of_scope")
        sub_cat: DocumentSubCategory = data.get("sub_category", "generic_document")
        conf = float(data.get("confidence", 0.85))
        is_scope = role not in (
            "existing_audit_report",
            "ignored_out_of_scope",
            "quarantined_foreign",
            "quarantined_temp_lock",
        )
        is_quar = role in ("quarantined_foreign", "quarantined_temp_lock")

        return ClassificationResult(
            role=role,
            sub_category=sub_cat,
            confidence=conf,
            inference_method="llm_multimodal_fallback",
            detected_issuer=data.get("detected_issuer"),
            detected_doc_type_raw=data.get("detected_doc_type_raw"),
            detected_sap_order_ids=data.get("detected_sap_order_ids", []),
            detected_customer_pos=data.get("detected_customer_pos", []),
            rationale=data.get("rationale", "Classified via Gemini fallback"),
            is_in_scope=is_scope,
            is_quarantined=is_quar,
            quarantine_reason=data.get("rationale") if is_quar else None,
        )
    except Exception as exc:
        logger.warning("LLM classification fallback failed for %s: %s", artifact.filename, exc)
        return None
    finally:
        artifact.raw_pdf_bytes = None


_ORDER_DOCUMENT_ROLES = ("initial_po", "po_amendment", "initial_ab", "ab_amendment")


def _matches_out_of_scope_filename(name: str) -> bool:
    return any(role == "ignored_out_of_scope" and pattern.match(name) for pattern, role, _, _ in FILENAME_RULES)


def infer_document_role(
    artifact: OrderDocumentArtifact,
    target_order_id: str,
    expected_customer_po: str | None = None,
    llm_allowed: Callable[[], bool] | None = None,
) -> ClassificationResult:
    """Orchestrate Layer 1, Layer 2, Contamination Guard, and optional Layer 3 fallback."""
    clean_target_id = re.sub(r"\D", "", target_order_id)
    name_nfc = normalize_nfc(artifact.filename)
    sub_nfc = normalize_nfc(artifact.subfolder)
    text_nfc = normalize_nfc(artifact.extracted_text)

    combined_probe = f"{name_nfc}\n{text_nfc}"
    sap_ids = extract_sap_order_ids(combined_probe)
    po_nums = extract_po_numbers(combined_probe)

    # Step 1: Check temporary lock files
    if name_nfc.startswith(("~$", ".~lock.", "._")) or name_nfc.endswith((".tmp", "~")):
        return ClassificationResult(
            role="quarantined_temp_lock",
            sub_category="generic_document",
            confidence=1.0,
            inference_method="rule_filename_heuristic",
            is_in_scope=False,
            is_quarantined=True,
            quarantine_reason=f"Temporäre Office-Sperrdatei ({name_nfc}) ignoriert.",
        )

    # Step 2: Check foreign SAP order contamination
    foreign_sap_ids = [oid for oid in sap_ids if oid != clean_target_id]
    if foreign_sap_ids and clean_target_id not in sap_ids:
        foreign_str = ", ".join(foreign_sap_ids)
        return ClassificationResult(
            role="quarantined_foreign",
            sub_category="generic_document",
            confidence=1.0,
            inference_method="rule_content_fingerprint",
            detected_sap_order_ids=sap_ids,
            detected_customer_pos=po_nums,
            is_in_scope=False,
            is_quarantined=True,
            quarantine_reason=f"Fremdbeleg isoliert: Verweist auf fremden SAP-Auftrag {foreign_str} (Ziel: {clean_target_id}).",
        )

    filename_sap_ids = extract_sap_order_ids(name_nfc)
    foreign_filename_ids = [oid for oid in filename_sap_ids if oid != clean_target_id]
    if foreign_filename_ids:
        foreign_str = ", ".join(foreign_filename_ids)
        return ClassificationResult(
            role="quarantined_foreign",
            sub_category="generic_document",
            confidence=1.0,
            inference_method="rule_filename_heuristic",
            detected_sap_order_ids=filename_sap_ids,
            detected_customer_pos=po_nums,
            is_in_scope=False,
            is_quarantined=True,
            quarantine_reason=(
                f"Fremdbeleg im Dateinamen isoliert: '{artifact.relative_path}' "
                f"gehört zu SAP-Auftrag {foreign_str} (Ziel: {clean_target_id})."
            ),
        )

    # Step 3: Check foreign customer PO contamination
    if expected_customer_po and po_nums and clean_target_id not in sap_ids:
        norm_expected = expected_customer_po.strip().lower()
        if not any(norm_expected in p.lower() or p.lower() in norm_expected for p in po_nums):
            return ClassificationResult(
                role="quarantined_foreign",
                sub_category="customer_po",
                confidence=0.95,
                inference_method="rule_content_fingerprint",
                detected_customer_pos=po_nums,
                is_in_scope=False,
                is_quarantined=True,
                quarantine_reason=f"Fremde Bestellnummer ({', '.join(po_nums)}) weicht von '{expected_customer_po}' ab.",
            )

    # Step 3b: offer / tender folder documents (award, offer letter, costing, requirements, clarification)
    offer_hit = classify_offer_document(name_nfc, text_nfc)
    if offer_hit:
        offer_role, offer_sub, offer_conf, offer_why = offer_hit
        return ClassificationResult(
            role=offer_role,
            sub_category=offer_sub,
            confidence=offer_conf,
            inference_method="rule_filename_heuristic",
            detected_sap_order_ids=sap_ids,
            detected_customer_pos=po_nums,
            rationale=offer_why,
            is_in_scope=True,
            is_quarantined=False,
        )

    # Step 4: Layer 1 Content Fingerprint
    l1_role, l1_sub, l1_conf, l1_meta = score_content_fingerprint(text_nfc, filename=name_nfc)

    # Step 5: Layer 2 Filename & Heuristics
    l2_role, l2_sub, l2_conf, l2_rationale = score_filename_heuristics(name_nfc, subfolder=sub_nfc)

    # Arbitration between Layer 1, Layer 2, and folder fallback
    final_role: DocumentRole | None = None
    final_sub: DocumentSubCategory = "generic_document"
    final_conf = 0.0
    method: InferenceMethod = "rule_content_fingerprint"

    if l1_role == "ignored_out_of_scope" and l2_role in _ORDER_DOCUMENT_ROLES and not _matches_out_of_scope_filename(name_nfc):
        l1_role, l1_sub, l1_conf = None, None, 0.0

    if l1_role and l2_role and l1_role == l2_role:
        final_role = l1_role
        final_sub = l1_sub or l2_sub or "generic_document"
        final_conf = min(1.0, max(l1_conf, l2_conf) + 0.10)
        method = "rule_content_fingerprint" if l1_conf >= l2_conf else "rule_filename_heuristic"
    elif l1_role and (l1_conf >= l2_conf or l2_role is None):
        final_role = l1_role
        final_sub = l1_sub or "generic_document"
        final_conf = l1_conf
        method = "rule_content_fingerprint"
    elif l2_role:
        final_role = l2_role
        final_sub = l2_sub or "generic_document"
        final_conf = l2_conf
        method = "rule_filename_heuristic"

    # Check if .docx/.odt is a valid control sheet or noise
    if (final_role is None or final_role == "ignored_out_of_scope") and name_nfc.lower().endswith((".docx", ".odt")):
        is_control_filename = bool(
            re.search(r"(?i)(übersicht|uebersicht|kontrollblatt|checkliste|abweichungsliste|212\d{6})", name_nfc)
        )
        has_control_content = any(
            k in text_nfc[:4000].lower()
            for k in (
                "kontrollblatt",
                "auftragsprüfung",
                "auftragspruefung",
                "vertriebsauftrag",
                "trafo-typ",
                "checkliste",
                "vertriebsfreigabe",
            )
        )
        if is_control_filename or has_control_content:
            final_role = "control_sheet"
            final_sub = "control_sheet"
            final_conf = 0.90
            method = "rule_filename_heuristic"
        else:
            final_role = "ignored_out_of_scope"
            final_sub = "generic_document"
            final_conf = 0.85
            method = "rule_content_fingerprint"

    # Backwards compatibility: Folder prefix fallback if no role determined
    if final_role is None:
        if sub_nfc.startswith("01_"):
            final_role = "initial_po"
            final_sub = "customer_po"
            final_conf = 0.45
            method = "folder_prefix_fallback"
        elif sub_nfc.startswith("03_"):
            final_role = "initial_ab"
            final_sub = "sgb_ab"
            final_conf = 0.45
            method = "folder_prefix_fallback"
        elif sub_nfc.startswith("06_"):
            final_role = "schriftverkehr_override"
            final_sub = "email_correspondence"
            final_conf = 0.45
            method = "folder_prefix_fallback"
        elif sub_nfc.startswith(("02_", "04_", "05_")):
            final_role = "ignored_out_of_scope"
            final_sub = "generic_document"
            final_conf = 0.60
            method = "folder_prefix_fallback"
        else:
            final_role = "ignored_out_of_scope"
            final_sub = "generic_document"
            final_conf = 0.20
            method = "rule_filename_heuristic"

    # Step 6: Trigger Layer 3 LLM fallback if unreadable or low confidence
    if (
        artifact.needs_multimodal_vision
        or artifact.extraction_status in ("SCANNED_IMAGE_ONLY", "BROKEN_CMAP_SUBSET_FONT")
        or final_conf < 0.70
    ) and not artifact.is_quarantined and (llm_allowed is None or llm_allowed()):
        llm_result = classify_document_llm_fallback(artifact, clean_target_id)
        if llm_result is not None:
            return llm_result

    is_scope = final_role not in (
        "existing_audit_report",
        "ignored_out_of_scope",
        "quarantined_foreign",
        "quarantined_temp_lock",
    )

    detected_issuer = l1_meta.get("detected_issuer")
    detected_doc_type_raw = l1_meta.get("detected_doc_type_raw")

    return ClassificationResult(
        role=final_role,
        sub_category=final_sub,
        confidence=final_conf,
        inference_method=method,
        detected_issuer=detected_issuer,
        detected_doc_type_raw=detected_doc_type_raw,
        detected_sap_order_ids=sap_ids,
        detected_customer_pos=po_nums,
        rationale=l2_rationale or str(l1_meta),
        is_in_scope=is_scope,
        is_quarantined=False,
    )
