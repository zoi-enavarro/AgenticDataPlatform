"""Deterministic document precedence resolution and STORNO position filtering."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .contamination_guard import load_reconciliation_policy, normalize_nfc
from .models import ExtractedOrderHeader, ExtractedOrderPosition, OrderDocumentArtifact


def _score_artifact_version(art: OrderDocumentArtifact) -> int:
    """Calculate version rank for disambiguating multiple versions of the same document role."""
    name = normalize_nfc(art.filename).lower()
    score = 100

    # Draft / template / incomplete penalties
    if any(k in name for k in ("entwurf", "draft", "vorlage", "template", "vorab")):
        score -= 50

    # Explicit final / signed / approved boosts
    if any(k in name for k in ("final", "endfassung", "unterschrieben", "signed", "freigegeben", "freigabe")):
        score += 30

    # Version numbers: e.g. _v2, -v3, rev2, etc.
    v_match = re.search(r"[_\s-](?:v|ver|version|rev|revision)[_\s-]?(\d+)", name)
    if v_match:
        score += int(v_match.group(1)) * 10

    return score


@dataclass
class ResolvedOrderPackage:
    """Result of applying document precedence and STORNO filtering to an order package."""

    active_po_source: str = ""
    active_ab_source: str = ""
    superseded_sources: list[str] = field(default_factory=list)
    quarantined_files: list[str] = field(default_factory=list)
    multimodal_vision_files: list[str] = field(default_factory=list)
    storno_positions: list[str] = field(default_factory=list)
    effective_po: ExtractedOrderHeader | None = None
    effective_ab: ExtractedOrderHeader | None = None


def is_storno_position(pos: ExtractedOrderPosition) -> bool:
    """Return True if an order confirmation position is a cancelled STORNO line item."""
    if pos.is_storno:
        return True
    policy = load_reconciliation_policy()
    markers: list[str] = policy.get("precedence_hierarchy", {}).get(
        "storno_markers", ["STORNO", "Stornierung", "storniert"]
    )
    desc_norm = normalize_nfc(pos.description).lower()
    if any(m.lower() in desc_norm for m in markers):
        return True
    if pos.total_price_eur is not None and abs(pos.total_price_eur) < 1e-6 and pos.unit_price_eur in (None, 0.0):
        if "0,00" in desc_norm or "storno" in desc_norm:
            return True
    return False


def filter_storno_positions(
    header: ExtractedOrderHeader,
) -> tuple[ExtractedOrderHeader, list[str]]:
    """Separate active positions from cancelled STORNO positions on an ExtractedOrderHeader."""
    active: list[ExtractedOrderPosition] = []
    storno_labels: list[str] = []
    for pos in header.positions:
        if is_storno_position(pos):
            label = f"Pos. {pos.position_number or '?'}: {pos.description or 'STORNO'} (0,00 EUR — storniert)"
            storno_labels.append(label)
        else:
            active.append(pos)
    updated_header = header.model_copy(update={"positions": active})
    return updated_header, storno_labels


def merge_po_override(
    base_po: ExtractedOrderHeader,
    override_po: ExtractedOrderHeader,
) -> ExtractedOrderHeader:
    """Apply an amendment or Schriftverkehr email override on top of an initial PO baseline."""
    merged_emails = dict(base_po.contact_emails)
    merged_emails.update({k: v for k, v in override_po.contact_emails.items() if v})

    merged_tcs = list(base_po.terms_and_conditions)
    for tc in override_po.terms_and_conditions:
        if tc not in merged_tcs:
            merged_tcs.append(tc)

    positions = override_po.positions if override_po.positions else base_po.positions

    return base_po.model_copy(
        update={
            "customer_name": override_po.customer_name or base_po.customer_name,
            "customer_po_number": override_po.customer_po_number or base_po.customer_po_number,
            "order_date": override_po.order_date or base_po.order_date,
            "quote_reference": override_po.quote_reference or base_po.quote_reference,
            "payment_terms": override_po.payment_terms or base_po.payment_terms,
            "incoterms": override_po.incoterms or base_po.incoterms,
            "delivery_address": override_po.delivery_address or base_po.delivery_address,
            "delivery_postal_code": override_po.delivery_postal_code or base_po.delivery_postal_code,
            "warranty_months": (
                override_po.warranty_months
                if override_po.warranty_months is not None
                else base_po.warranty_months
            ),
            "price_escalation_clause": (
                override_po.price_escalation_clause or base_po.price_escalation_clause
            ),
            "terms_and_conditions": merged_tcs,
            "contact_emails": merged_emails,
            "positions": positions,
            "source_filename": (
                f"{base_po.source_filename} + {override_po.source_filename}"
                if base_po.source_filename and override_po.source_filename
                else (override_po.source_filename or base_po.source_filename)
            ),
        }
    )


def resolve_document_precedence(
    artifacts: list[OrderDocumentArtifact],
    po_header: ExtractedOrderHeader | None = None,
    ab_header: ExtractedOrderHeader | None = None,
    po_overrides: list[ExtractedOrderHeader] | None = None,
    ab_amendments: list[ExtractedOrderHeader] | None = None,
) -> ResolvedOrderPackage:
    """Resolve active vs. superseded documents and filter STORNO positions deterministically.

    Precedence rules:
    - AB: `ab_amendment` (`Änderung zur AB_<id>.pdf`) supersedes `initial_ab` (`AB_<id>.pdf`).
    - PO: `initial_po` < `internal_sales_release` < `po_amendment` (`Bestelländerung`) < `schriftverkehr_override`.
    - STORNO: Cancelled positions (`is_storno=True` or `STORNO` marker) are removed from active comparison.
    """
    result = ResolvedOrderPackage()

    for art in artifacts:
        if art.is_quarantined:
            reason_suffix = f" ({art.quarantine_reason})" if art.quarantine_reason else ""
            result.quarantined_files.append(f"{art.relative_path}{reason_suffix}")
        if art.needs_multimodal_vision and art.is_in_scope:
            result.multimodal_vision_files.append(
                f"{art.relative_path} [{art.extraction_status}]"
            )

    in_scope = [a for a in artifacts if a.is_in_scope and not a.is_quarantined]
    all_ab_pdfs = [
        a
        for a in in_scope
        if a.document_role == "initial_ab"
        and a.filename.lower().endswith(".pdf")
        and not a.filename.lower().startswith(("maßbild", "massbild", "spezifikation"))
    ]
    initial_abs = all_ab_pdfs or [
        a for a in in_scope if a.document_role == "initial_ab" and a.filename.lower().endswith(".pdf")
    ]
    amended_abs = [a for a in in_scope if a.document_role == "ab_amendment" and a.filename.lower().endswith(".pdf")]

    # Files without any readable content (archives, unsupported formats) are reported as unreadable, not as the PO basis.
    initial_pos = [
        a
        for a in in_scope
        if a.document_role in ("initial_po", "internal_sales_release") and a.extraction_status != "BINARY_UNREADABLE"
    ]
    amended_pos = [a for a in in_scope if a.document_role == "po_amendment"]
    schriftverkehr = [a for a in in_scope if a.document_role == "schriftverkehr_override"]

    # Resolve AB file precedence
    if amended_abs:
        result.active_ab_source = amended_abs[-1].relative_path
        for old_ab in initial_abs:
            result.superseded_sources.append(f"{old_ab.relative_path} (ersetzt durch {result.active_ab_source})")
        for prev_amend in amended_abs[:-1]:
            result.superseded_sources.append(f"{prev_amend.relative_path} (ersetzt durch {result.active_ab_source})")
    elif initial_abs:
        if len(initial_abs) > 1:
            initial_abs.sort(key=_score_artifact_version)
            best_ab = initial_abs[-1]
            best_score = _score_artifact_version(best_ab)
            surviving_abs: list[OrderDocumentArtifact] = []
            for ab_art in initial_abs[:-1]:
                if _score_artifact_version(ab_art) < best_score and (
                    any(k in ab_art.filename.lower() for k in ("entwurf", "draft", "vorlage", "vorab"))
                    or re.search(r"[_\s-](?:v|ver|version|rev|revision)[_\s-]?\d+", ab_art.filename.lower())
                    or "final" in best_ab.filename.lower()
                ):
                    result.superseded_sources.append(
                        f"{ab_art.relative_path} (Entwurf/ältere Version — ersetzt durch {best_ab.relative_path})"
                    )
                else:
                    surviving_abs.append(ab_art)
            surviving_abs.append(best_ab)
            initial_abs = surviving_abs
        result.active_ab_source = initial_abs[-1].relative_path

    # Version disambiguation among initial POs (e.g. Draft vs Final, or v1 vs v2)
    po_pdfs = [a for a in initial_pos if a.filename.lower().endswith(".pdf")]
    if len(po_pdfs) > 1:
        po_pdfs.sort(key=_score_artifact_version)
        best_po = po_pdfs[-1]
        best_score = _score_artifact_version(best_po)
        active_initial_pos: list[OrderDocumentArtifact] = []
        for a in initial_pos:
            if a in po_pdfs[:-1] and _score_artifact_version(a) < best_score and (
                any(k in a.filename.lower() for k in ("entwurf", "draft", "vorlage", "vorab"))
                or re.search(r"[_\s-](?:v|ver|version|rev|revision)[_\s-]?\d+", a.filename.lower())
                or any(k in best_po.filename.lower() for k in ("final", "unterschrieben", "signed"))
            ):
                result.superseded_sources.append(
                    f"{a.relative_path} (Entwurf/ältere Version — ersetzt durch {best_po.relative_path})"
                )
            else:
                active_initial_pos.append(a)
        initial_pos = active_initial_pos

    # Resolve PO file precedence
    po_chain_names: list[str] = []
    if initial_pos:
        po_chain_names.extend(a.relative_path for a in initial_pos)
    if amended_pos:
        for old_po in initial_pos:
            if old_po.filename.lower().endswith(".pdf"):
                result.superseded_sources.append(
                    f"{old_po.relative_path} (aktualisiert durch {amended_pos[-1].relative_path})"
                )
        po_chain_names.extend(a.relative_path for a in amended_pos)
    if schriftverkehr:
        po_chain_names.extend(a.relative_path for a in schriftverkehr)
    result.active_po_source = " + ".join(po_chain_names) if po_chain_names else ""

    # Apply header-level overrides & STORNO filtering
    effective_po = po_header
    if effective_po and po_overrides:
        for ov in po_overrides:
            effective_po = merge_po_override(effective_po, ov)
    if effective_po:
        effective_po, po_stornos = filter_storno_positions(effective_po)
        result.storno_positions.extend(po_stornos)
        if not result.active_po_source and effective_po.source_filename and effective_po.positions:
            result.active_po_source = effective_po.source_filename

    effective_ab = ab_header
    if ab_amendments:
        if effective_ab and effective_ab.source_filename:
            result.superseded_sources.append(
                f"{effective_ab.source_filename} (ersetzt durch {ab_amendments[-1].source_filename or 'Änderung zur AB'})"
            )
        effective_ab = ab_amendments[-1]
    if effective_ab:
        effective_ab, ab_stornos = filter_storno_positions(effective_ab)
        result.storno_positions.extend(ab_stornos)
        if not result.active_ab_source and effective_ab.source_filename and effective_ab.positions:
            result.active_ab_source = effective_ab.source_filename

    result.effective_po = effective_po
    result.effective_ab = effective_ab
    return result
