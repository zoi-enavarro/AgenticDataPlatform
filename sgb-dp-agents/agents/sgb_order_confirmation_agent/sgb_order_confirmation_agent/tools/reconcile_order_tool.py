"""ADK tool wrapping the deterministic DT order reconciliation engine (`rules/`)."""

from __future__ import annotations

import datetime

import json
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from ..rules.corpus_fixtures import get_order_fixture
from ..rules.header_hints import (
    apply_header_hints,
    drop_unread_payment_terms,
    extract_header_hints,
    merge_hints,
    payment_days_in_documents,
)
from ..rules.i18n import LABELS, normalize_language
from ..rules.models import ExtractedOrderHeader, OfferReview, OrderDocumentArtifact
from ..rules.reconciliation_engine import reconcile_order_package
from .inspection_cache import merge_with_snapshot, recall_inspection
from .m365_order_tool import _should_load_fixtures
from .report_pdf import markdown_to_pdf_bytes

try:
    from sgb_agent_auth import is_adk_local_dev
except ImportError:
    def is_adk_local_dev() -> bool:
        return os.environ.get("ADK_LOCAL_DEV", "").strip().lower() in ("1", "true", "yes")

logger = logging.getLogger(__name__)
_SAFE_ORDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")


def _normalize_position_dict(pos: dict[str, Any]) -> dict[str, Any]:
    """Normalize common LLM field aliases for an ExtractedOrderPosition dict."""
    norm = dict(pos)
    if "position_number" not in norm:
        for alias in ("pos", "position", "item_number", "line_item"):
            if alias in norm and norm[alias] is not None:
                norm["position_number"] = str(norm[alias])
                break
    elif norm["position_number"] is not None:
        norm["position_number"] = str(norm["position_number"])

    if "type_model" not in norm:
        for alias in ("model", "type", "transformer_type"):
            if alias in norm and norm[alias] is not None:
                norm["type_model"] = str(norm[alias])
                break

    if "unit_price_eur" not in norm:
        for alias in ("unit_price", "single_price", "price_eur"):
            if alias in norm and norm[alias] is not None:
                norm["unit_price_eur"] = norm[alias]
                break

    if "total_price_eur" not in norm:
        for alias in ("total_price", "net_price", "amount_eur"):
            if alias in norm and norm[alias] is not None:
                norm["total_price_eur"] = norm[alias]
                break

    if "delivery_date_raw" not in norm and "delivery_calendar_week" not in norm:
        for alias in ("delivery_date", "delivery_week", "calendar_week", "kw"):
            if alias in norm and norm[alias] is not None:
                norm["delivery_date_raw"] = str(norm[alias])
                norm["delivery_calendar_week"] = str(norm[alias])
                break

    return norm


def _normalize_header_dict(data: dict[str, Any], default_sap_order_id: str) -> dict[str, Any]:
    """Normalize common LLM field aliases for an ExtractedOrderHeader dict."""
    norm = dict(data)
    if not norm.get("sap_order_id"):
        norm["sap_order_id"] = default_sap_order_id

    if not norm.get("customer_po_number"):
        for alias in ("order_number", "po_number", "bestellnummer"):
            if alias in norm and norm[alias]:
                norm["customer_po_number"] = str(norm[alias])
                break

    if isinstance(norm.get("terms_and_conditions"), str):
        norm["terms_and_conditions"] = [norm["terms_and_conditions"]]

    if isinstance(norm.get("positions"), list):
        norm["positions"] = [
            _normalize_position_dict(p) if isinstance(p, dict) else p
            for p in norm["positions"]
        ]
    return norm


_REPORT_LINK_TTL = datetime.timedelta(hours=4)


def _gcs_report_link(blob: Any, bucket_name: str, object_name: str) -> str:
    """Return a time-limited V4 signed URL signed by the report signer service account.

    The runtime identity is an Agent Identity without a service account of its own, so it signs through
    IAM signBlob as `GCS_REPORT_SIGNER_SA` (token creator on that account). Without a working signer the
    console URL is returned, which opens only for users with a bucket grant (the agent's listing_users).
    """
    console_url = f"https://storage.cloud.google.com/{bucket_name}/{quote(object_name)}"
    signer = os.environ.get("GCS_REPORT_SIGNER_SA", "").strip()
    if not signer:
        return console_url
    try:
        import google.auth
        from google.auth.transport.requests import Request

        creds, _ = google.auth.default()
        creds.refresh(Request())
        return blob.generate_signed_url(
            version="v4",
            expiration=_REPORT_LINK_TTL,
            method="GET",
            service_account_email=signer,
            access_token=creds.token,
        )
    except Exception as exc:
        logger.warning("Could not sign GCS URL for gs://%s/%s as %s: %s", bucket_name, object_name, signer, exc)
        return console_url


def _persist_report_artifacts(
    sap_order_id: str,
    markdown_content: str,
    language: str = "de",
    is_offer: bool = False,
) -> dict[str, str]:
    """Render the Prüfbericht as PDF and publish it to GCS; returns the PDF location only.

    OneDrive is deliberately not written here: the agent asks the user for the target folder
    after the report (see `stage_order_report_pdf_to_onedrive`).
    """
    clean_id = sap_order_id.strip()
    if not _SAFE_ORDER_ID_RE.match(clean_id):
        clean_id = "order"
    labels = LABELS[normalize_language(language)]
    file_name = f"{labels['file_prefix']}{clean_id}.pdf"
    artifact_paths: dict[str, str] = {"pdf_file_name": file_name}

    try:
        pdf_bytes = markdown_to_pdf_bytes(
            markdown_content,
            title=labels["pdf_title"].format(id=clean_id),
            subtitle=labels["pdf_subtitle_offer" if is_offer else "pdf_subtitle"],
        )
    except Exception as exc:
        logger.warning("Could not render Prüfbericht PDF for %s: %s", clean_id, exc)
        artifact_paths["pdf_error"] = str(exc)
        return artifact_paths

    artifact_dir = os.environ.get("SGB_ORDER_ARTIFACT_DIR", "").strip()
    if artifact_dir:  # local development / tests only
        try:
            out_dir = Path(artifact_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / file_name).write_bytes(pdf_bytes)
            artifact_paths["local_pdf_artifact"] = str(out_dir / file_name)
        except Exception as exc:
            logger.warning("Could not write local Prüfbericht PDF for %s: %s", clean_id, exc)

    is_ci_eval = (
        is_adk_local_dev()
        or os.getenv("ADK_EVAL_MODE", "").strip().lower() in ("1", "true", "yes")
        or os.getenv("CI", "").strip().lower() in ("1", "true", "yes")
        or bool(os.getenv("TF_BUILD"))
    )
    gcs_bucket = os.environ.get("GCS_BUCKET", "").strip()
    if gcs_bucket and not is_ci_eval:
        # The runtime identity has objectCreator only: it cannot overwrite (that needs storage.objects.delete),
        # so every run writes a new object. A re-run for the same order must not fail with 403.
        run_stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        object_name = f"orders/{clean_id}/{run_stamp}/{file_name}"
        try:
            from google.cloud import storage

            blob = storage.Client().bucket(gcs_bucket).blob(object_name)
            blob.upload_from_string(pdf_bytes, content_type="application/pdf", if_generation_match=0)
            artifact_paths["gcs_pdf_uri"] = f"gs://{gcs_bucket}/{object_name}"
            artifact_paths["gcs_pdf_download_url"] = _gcs_report_link(blob, gcs_bucket, object_name)
        except Exception as exc:
            logger.warning("Could not persist Prüfbericht PDF to GCS bucket %s for %s: %s", gcs_bucket, clean_id, exc)
            artifact_paths["gcs_persist_warning"] = str(exc)

    return artifact_paths


def _payment_days_in_documents(
    snapshot: dict[str, Any] | None, relayed: list[OrderDocumentArtifact]
) -> dict[str, list[int] | None]:
    """Day counts per side from the inspected documents; None for a side when no document text is known."""
    stored = (snapshot or {}).get("payment_days")
    if not isinstance(stored, dict) and not any(a.extracted_text.strip() for a in relayed):
        return {"po": None, "ab": None}
    found = payment_days_in_documents(relayed)
    return {
        side: sorted(set(found[side]) | set((stored or {}).get(side) or [])) for side in ("po", "ab")
    }


def reconcile_order_confirmation(reconciliation_input_json: str, tool_context: Any = None) -> str:
    """Run deterministic reconciliation between customer PO and SGB Order Confirmation (AB).

    Input `reconciliation_input_json` must be a JSON string with this structure:
    ```json
    {
      "sap_order_id": "<SAP-Auftragsnummer>",
      "po_header": {
        "sap_order_id": "<SAP-Auftragsnummer>",
        "customer_name": "<Kunde wörtlich aus der Bestellung>",
        "customer_po_number": "<Kunden-Bestellnummer>",
        "order_date": "<TT.MM.JJJJ>",
        "payment_terms": "<Zahlungsbedingung wörtlich aus dem Dokument, sonst null>",
        "incoterms": "<Lieferbedingung wörtlich, sonst null>",
        "delivery_address": "...",
        "delivery_postal_code": "<PLZ>",
        "warranty_months": "<Monate als Zahl, sonst null>",
        "price_escalation_clause": null,
        "terms_and_conditions": ["<genannte AGB/AEB>"],
        "source_filename": "<Dateiname der Bestellung>",
        "positions": [
          {
            "position_number": "<Positionsnummer>",
            "description": "<Bezeichnung wörtlich aus dem Dokument>",
            "enr_code": "<ENR-Code, sonst null>",
            "type_model": "<Typ, sonst null>",
            "power_kva": "<kVA als Zahl, sonst null>",
            "primary_voltage_kv": "<kV als Zahl, sonst null>",
            "secondary_voltage_v": "<V als Zahl, sonst null>",
            "vector_group": "<Schaltgruppe, sonst null>",
            "uk_percent": "<Uk in % als Zahl, sonst null>",
            "quantity": "<Menge als Zahl>",
            "unit_price_eur": "<Einzelpreis als Zahl, sonst null>",
            "total_price_eur": "<Gesamtpreis als Zahl, sonst null>",
            "delivery_date_raw": "<Liefertermin wörtlich, sonst null>",
            "delivery_calendar_week": "<KW/JJJJ, sonst null>",
            "weight_kg": "<kg als Zahl, sonst null>",
            "is_storno": false,
            "is_accessory_or_fluid": false
          }
        ]
      },
      "ab_header": { "... same schema as po_header ..." },
      "po_overrides": [],
      "ab_amendments": [],
      "raw_artifacts": [],
      "detected_price_escalation": {"po": null, "ab": null},
      "language": "de"
    }
    ```

    Every header value must be read from the document text; a value that is not in the document stays null. A payment
    term that appears in no readable document of its side is not compared and is reported as not readable.

    `raw_artifacts` may be omitted: the document list of `inspect_order_folder_documents` is kept in the session and
    used as is (do not copy documents between the calls).

    For an offer or tender folder (offer number `1100xxxxx`, award letter, SGB offer, clarification letter) pass
    `offer_review` instead of comparing positions of PO and AB:
    ```json
    "offer_review": {
      "customer_name": "<Kunde>", "customer_po_number": "<Bestellnummer>", "offer_reference": "<Angebotsnummer>",
      "offer_date": "<TT.MM.JJJJ>", "award_date": "<TT.MM.JJJJ>",
      "award_value_eur": "<Zuschlagswert als Zahl>", "offer_value_eur": "<Angebotswert als Zahl>",
      "award_source": "<Dateiname des Zuschlags>", "offer_source": "<Dateiname des Angebots>",
      "items": [
        {"topic": "<Thema>", "requirement": "<Anforderung wörtlich>", "offered": "<Angebot wörtlich>",
         "status": "CLARIFIED", "evidence": "<Dateiname und Fundstelle>"},
        {"topic": "<Thema>", "requirement": "<Anforderung wörtlich>",
         "offered": "<kein Nachweis im Ordner>", "status": "OPEN", "due_date": "<TT.MM.JJJJ>"}
      ]
    }
    ```
    `status` is `CONFIRMED` (offer meets the requirement), `CLARIFIED` (settled in the clarification letter),
    `OPEN` (no evidence found) or `DEVIATION`. `evidence` must name the file the statement was read from; the tool
    rejects CONFIRMED / CLARIFIED items whose evidence is not a file of the folder. Ticked boxes of the clarification
    letter are shown in the document text as `[x] Ja` / `[ ] Nein`.

    `detected_price_escalation` must be copied unchanged from the result of `inspect_order_folder_documents`:
    a price mismatch is only routed to Sales when such a clause (Preisgleitung) was found in the documents.
    `language` is `"de"` (default) or `"en"`: set it to the language the user writes in; it controls the
    report text and the PDF.

    Returns a JSON string containing the full `ReconciliationReport` including `overall_status`
    (`GREEN`, `YELLOW`, `RED`), `findings`, `action_items_de`, `markdown_report_de` (`Prüfbericht`),
    and `artifact_paths` (`gcs_pdf_download_url` = link to the PDF Prüfbericht).

    CRITICAL: Never use this tool if you have not yet extracted or received the structured PO and AB data for the order.
    """
    try:
        payload: dict[str, Any] = json.loads(reconciliation_input_json)
        sap_order_id = str(payload.get("sap_order_id") or "")
        po_raw = _normalize_header_dict(payload.get("po_header") or {}, sap_order_id)
        ab_raw = _normalize_header_dict(payload.get("ab_header") or {}, sap_order_id)

        # Ground-truth auto-population for eval / local development only (ADR-016). A deployed agent must
        # never overlay demo fixtures on a real order, even when the order number matches a fixture id.
        fixture = get_order_fixture(sap_order_id) if (sap_order_id and _should_load_fixtures()) else None
        if fixture:
            if not po_raw.get("positions") and fixture.get("po_header"):
                po_raw = _normalize_header_dict(fixture["po_header"].model_dump(), sap_order_id)
            if not ab_raw.get("positions") and fixture.get("ab_header"):
                ab_raw = _normalize_header_dict(fixture["ab_header"].model_dump(), sap_order_id)
            if not payload.get("raw_artifacts") and fixture.get("raw_artifacts"):
                payload["raw_artifacts"] = [a.model_dump() for a in fixture["raw_artifacts"]]

        # `detected_price_escalation` is the deterministic hint from `inspect_order_folder_documents`.
        snapshot = recall_inspection(tool_context, sap_order_id)
        if snapshot and not payload.get("detected_price_escalation"):
            payload["detected_price_escalation"] = snapshot.get("detected_price_escalation")
        hint = payload.get("detected_price_escalation")
        if isinstance(hint, dict):
            for side, raw in (("po", po_raw), ("ab", ab_raw)):
                if not raw.get("price_escalation_clause") and hint.get(side):
                    raw["price_escalation_clause"] = str(hint[side])

        # Header data the model left empty (customer, order number, date, terms) is read from the document text.
        relayed_for_hints = [
            OrderDocumentArtifact.model_validate(item) for item in (payload.get("raw_artifacts") or []) if isinstance(item, dict)
        ]
        header_hints = merge_hints(
            (snapshot or {}).get("header_hints") or {}, extract_header_hints(relayed_for_hints)
        )
        days_in_documents = _payment_days_in_documents(snapshot, relayed_for_hints)
        # PO / AB headers come from those documents: a payment term found in none of them was not read there.
        po_raw, po_unread_term = drop_unread_payment_terms(po_raw, header_hints["po"], days_in_documents["po"])
        ab_raw, ab_unread_term = drop_unread_payment_terms(ab_raw, header_hints["ab"], days_in_documents["ab"])
        for side, dropped in (("po", po_unread_term), ("ab", ab_unread_term)):
            if dropped:
                logger.warning("%s payment term %r of %s is in no readable document", side, dropped, sap_order_id)
        po_raw = apply_header_hints(po_raw, header_hints["po"])
        ab_raw = apply_header_hints(ab_raw, header_hints["ab"])

        po_header = ExtractedOrderHeader.model_validate(po_raw)
        ab_header = ExtractedOrderHeader.model_validate(ab_raw)

        po_overrides = [
            ExtractedOrderHeader.model_validate(_normalize_header_dict(item, sap_order_id))
            for item in (payload.get("po_overrides") or [])
            if isinstance(item, dict)
        ]
        ab_amendments = [
            ExtractedOrderHeader.model_validate(_normalize_header_dict(item, sap_order_id))
            for item in (payload.get("ab_amendments") or [])
            if isinstance(item, dict)
        ]
        relayed = [item for item in (payload.get("raw_artifacts") or []) if isinstance(item, dict)]
        raw_artifacts = [OrderDocumentArtifact.model_validate(item) for item in merge_with_snapshot(relayed, snapshot)]
        offer_raw = payload.get("offer_review")
        offer_review = None
        if isinstance(offer_raw, dict):
            po_hint, ab_hint = header_hints["po"], header_hints["ab"]
            offer_raw = apply_header_hints(
                offer_raw,
                {
                    "customer_name": po_hint.get("customer_name"),
                    "customer_po_number": po_hint.get("customer_po_number"),
                    "award_date": po_hint.get("order_date"),
                    "award_source": po_hint.get("source_filename"),
                    "offer_source": ab_hint.get("source_filename"),
                },
            )
            offer_review = OfferReview.model_validate(offer_raw)
    except (json.JSONDecodeError, ValidationError, KeyError, TypeError) as exc:
        return json.dumps(
            {
                "status": "VALIDATION_ERROR",
                "error_message": f"Invalid reconciliation_input_json: {exc}",
            },
            ensure_ascii=False,
        )

    report = reconcile_order_package(
        sap_order_id=sap_order_id,
        po_header=po_header,
        ab_header=ab_header,
        raw_artifacts=raw_artifacts,
        po_overrides=po_overrides or None,
        ab_amendments=ab_amendments or None,
        language=normalize_language(str(payload.get("language") or "de")),
        offer_review=offer_review,
        # A stored snapshot proves the folder was inspected, even if it holds no documents.
        inspection_available=snapshot is not None or bool(raw_artifacts),
        unread_payment_terms={"po": po_unread_term, "ab": ab_unread_term},
    )
    report.artifact_paths = _persist_report_artifacts(
        sap_order_id=sap_order_id,
        markdown_content=report.markdown_report_de,
        language=report.language,
        is_offer=offer_review is not None,
    )
    return json.dumps(report.model_dump(), ensure_ascii=False, indent=2)
