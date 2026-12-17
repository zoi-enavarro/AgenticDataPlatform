"""Pydantic v2 data models for order confirmation extraction and reconciliation."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EscalationCategory = Literal[
    "MATCH",
    "WITHIN_TOLERANCE",
    "SGB_BASELINE_ALLOWED",
    "SAP_CORRECTION_REQUIRED",
    "SALES_CLARIFICATION_REQUIRED",
    "LEGAL_BATTLE_OF_FORMS",
    "CONTAMINATION_QUARANTINED",
]

TrafficLightStatus = Literal["GREEN", "YELLOW", "RED"]

DocumentRole = Literal[
    "initial_po",
    "po_amendment",
    "internal_sales_release",
    "initial_ab",
    "ab_amendment",
    "schriftverkehr_override",
    "control_sheet",
    # Offer / tender folders (Ablage_Angebotsordner): offer letter, costing, tender requirements, clarification letter
    "offer_letter",
    "offer_calculation",
    "tender_requirements",
    "offer_clarification",
    "existing_audit_report",
    "ignored_out_of_scope",
    "quarantined_foreign",
    "quarantined_temp_lock",
]

InferenceMethod = Literal[
    "rule_content_fingerprint",
    "rule_filename_heuristic",
    "llm_multimodal_fallback",
    "folder_prefix_fallback",
]

DocumentSubCategory = Literal[
    "customer_po",
    "sgb_ab",
    "control_sheet",
    "email_correspondence",
    "invoice",
    "delivery_note",
    "shop_floor_order",
    "test_protocol",
    "technical_drawing",
    "spec_sheet",
    "offer_letter",
    "offer_calculation",
    "tender_requirements",
    "clarification_letter",
    "generic_document",
]

ExtractionQualityStatus = Literal[
    "OK",
    "SCANNED_IMAGE_ONLY",
    "BROKEN_CMAP_SUBSET_FONT",
    "BINARY_UNREADABLE",
]


class ClassificationResult(BaseModel):
    """Result of multi-layered document classification."""

    model_config = ConfigDict(extra="ignore")

    role: DocumentRole
    sub_category: DocumentSubCategory
    confidence: float = Field(ge=0.0, le=1.0)
    inference_method: InferenceMethod
    detected_issuer: str | None = None
    detected_doc_type_raw: str | None = None
    detected_sap_order_ids: list[str] = Field(default_factory=list)
    detected_customer_pos: list[str] = Field(default_factory=list)
    rationale: str = ""
    is_in_scope: bool = True
    is_quarantined: bool = False
    quarantine_reason: str | None = None


class OrderDocumentArtifact(BaseModel):
    """Metadata and extracted text for a single file inside an order folder."""

    model_config = ConfigDict(extra="ignore")

    relative_path: str
    filename: str
    subfolder: str = ""
    document_role: DocumentRole = "initial_po"
    sub_category: DocumentSubCategory = "customer_po"
    confidence: float = 1.0
    inference_method: InferenceMethod = "rule_content_fingerprint"
    classification_rationale: str = ""
    detected_issuer: str | None = None
    detected_doc_type_raw: str | None = None
    sap_order_ids_found: list[str] = Field(default_factory=list)
    customer_po_numbers_found: list[str] = Field(default_factory=list)
    is_in_scope: bool = True
    is_quarantined: bool = False
    quarantine_reason: str | None = None
    extraction_status: ExtractionQualityStatus = "OK"
    needs_multimodal_vision: bool = False
    extracted_text: str = ""
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    raw_pdf_bytes: bytes | None = Field(default=None, exclude=True, repr=False)


class ExtractedOrderPosition(BaseModel):
    """Normalized commercial and technical line item from a PO, AB, or control sheet."""

    model_config = ConfigDict(extra="ignore")

    position_number: str = ""
    description: str = ""
    enr_code: str | None = None
    type_model: str | None = None
    power_kva: float | None = None
    primary_voltage_kv: float | None = None
    secondary_voltage_v: float | None = None
    vector_group: str | None = None
    uk_percent: float | None = None
    quantity: float = 1.0
    unit_price_eur: float | None = None
    total_price_eur: float | None = None
    delivery_date_raw: str | None = None
    delivery_calendar_week: str | None = None
    weight_kg: float | None = None
    dimensions_mm: tuple[float, float, float] | None = None
    serial_numbers: list[str] = Field(default_factory=list)
    is_storno: bool = False
    is_accessory_or_fluid: bool = False


class ExtractedOrderHeader(BaseModel):
    """Normalized header and line-item data for a PO, AB, or email override."""

    model_config = ConfigDict(extra="ignore")

    sap_order_id: str = ""
    customer_name: str = ""
    customer_po_number: str = ""
    order_date: str | None = None
    quote_reference: str | None = None
    payment_terms: str | None = None
    incoterms: str | None = None
    delivery_address: str | None = None
    delivery_postal_code: str | None = None
    warranty_months: int | None = None
    price_escalation_clause: str | None = None
    terms_and_conditions: list[str] = Field(default_factory=list)
    contact_emails: dict[str, str] = Field(default_factory=dict)
    positions: list[ExtractedOrderPosition] = Field(default_factory=list)
    source_filename: str = ""


class ReconciliationFinding(BaseModel):
    """Single deterministic comparison outcome between customer PO baseline and SGB AB."""

    model_config = ConfigDict(extra="ignore")

    field_or_position: str
    po_value: str
    ab_value: str
    category: EscalationCategory
    severity: TrafficLightStatus
    explanation_de: str
    recommended_action_de: str


OfferItemStatus = Literal["CONFIRMED", "CLARIFIED", "OPEN", "DEVIATION"]


class OfferRequirementItem(BaseModel):
    """One customer requirement of a tender and what SGB offered or confirmed (read from the documents by the model)."""

    model_config = ConfigDict(extra="ignore")

    topic: str
    requirement: str = ""
    offered: str = ""
    status: OfferItemStatus
    evidence: str = ""  # file (and page) the statement was read from; required for CONFIRMED / CLARIFIED
    due_date: str | None = None
    note: str = ""


class OfferReview(BaseModel):
    """Structured facts of an offer / tender folder: award, offer, requirements and clarification points.

    The model reads these from the documents; the report text, the evidence rule, the value comparison and the
    traffic light are computed in code (`reconciliation_engine.review_offer`).
    """

    model_config = ConfigDict(extra="ignore")

    customer_name: str = ""
    customer_po_number: str = ""  # customer's order / award reference (e.g. 4500143189)
    offer_reference: str = ""  # SGB offer number (1100xxxxx)
    offer_date: str | None = None
    award_date: str | None = None
    award_value_eur: float | None = None  # net value stated in the award letter
    offer_value_eur: float | None = None  # total price of the offer / costing
    offer_source: str = ""
    award_source: str = ""
    items: list[OfferRequirementItem] = Field(default_factory=list)


class ReconciliationReport(BaseModel):
    """Complete deterministic audit report for an SGB DT order confirmation package."""

    model_config = ConfigDict(extra="ignore")

    sap_order_id: str
    language: str = "de"
    customer_name: str = ""
    customer_po_number: str = ""
    overall_status: TrafficLightStatus
    active_po_source: str = ""
    active_ab_source: str = ""
    active_offer_source: str = ""
    superseded_sources: list[str] = Field(default_factory=list)
    quarantined_files: list[str] = Field(default_factory=list)
    multimodal_vision_files: list[str] = Field(default_factory=list)
    storno_positions: list[str] = Field(default_factory=list)
    documents_in_scope: list[str] = Field(default_factory=list)
    documents_out_of_scope_count: int = 0
    # False when no folder inspection reached the reconciliation (snapshot missing and nothing relayed). A folder that
    # was inspected and is really empty stays True. Only the offer / tender path acts on it (it replaces the
    # "no evidence" findings by "repeat the inspection"); the AB review keeps its "no evidence" findings on purpose,
    # because they are accurate there even without a snapshot. Extending it to AB reviews is a follow-up.
    inspection_available: bool = True
    unreadable_files: list[str] = Field(default_factory=list)
    classification_capped_files: list[str] = Field(default_factory=list)
    # Extracted PO/AB data shown in the report (not echoed back to the model: it is already in the Markdown).
    offer_review: OfferReview | None = Field(default=None, exclude=True)
    po_basis: ExtractedOrderHeader | None = Field(default=None, exclude=True)
    ab_basis: ExtractedOrderHeader | None = Field(default=None, exclude=True)
    findings: list[ReconciliationFinding] = Field(default_factory=list)
    action_items_de: list[str] = Field(default_factory=list)
    markdown_report_de: str = ""
    html_report_de: str = Field(default="", exclude=True)
    artifact_paths: dict[str, str] = Field(default_factory=dict)
