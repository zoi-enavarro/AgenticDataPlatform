# Technical Specification: Generic Content-Driven Document Classification & Type Inference Engine

| Metadata | Specification Details |
|---|---|
| **Agent** | `sgb_order_confirmation_agent` (BU Distribution Transformers, Neumark) |
| **Document ID** | `SPEC-DOC-INFER-001` |
| **Status** | Approved Architectural Specification |
| **Author** | Principal Cloud & Agent Architect |
| **Target Implementation Subagent** | Flash Implementation Subagent |
| **Related Epics / Tickets** | `AB#55295` (DT Order Confirmation PoC), ADR-016 |
| **Target Code Path** | `sgb-dp-agents/agents/sgb_order_confirmation_agent/` |

---

## 1. Executive Summary & Problem Statement

### 1.1 Context
The SGB Order Confirmation Agent (`sgb_order_confirmation_agent`) audits Distribution Transformer (DT) orders at SGB Neumark. It deterministically compares customer purchase orders (PO), SAP-generated order confirmations (AB), email correspondence, and internal control sheets across heterogeneous document formats (`.pdf`, `.msg`, `.docx`, `.odt`).

### 1.2 The Defect in the Current Implementation
The current document ingestion and classification logic in:
- `sgb_order_confirmation_agent/rules/contamination_guard.py` (`_determine_role`),
- `sgb_order_confirmation_agent/tools/m365_order_tool.py` (`_inspect_onedrive_order_folder_impl`), and
- `sgb_order_confirmation_agent/tools/document_parser_tool.py` (`parse_local_order_folder`)

relies almost exclusively on rigid numeric folder prefixes:
- `01_Bestellung` $\rightarrow$ `initial_po`, `po_amendment`, `internal_sales_release`
- `03_Auftragsbestätigung` $\rightarrow$ `initial_ab`, `ab_amendment`
- `06_Schriftverkehr` $\rightarrow$ `schriftverkehr_override`
- `00_Kontrollblatt` or root `.docx` $\rightarrow$ `control_sheet`
- `02_Werksaufträge`, `04_Dokumentationen`, `05_Lieferscheine und Rechnungen` $\rightarrow$ hard-coded skips / `ignored_out_of_scope`

### 1.3 Real-World Failure Scenarios
In operational reality across customer OneDrive folders, SharePoint portals, email inbox dumps, and local staging directories, folders frequently deviate from this convention:
1. **Flat Root Storage**: All order documents (PO, AB, emails, control sheets, drawings) reside directly in the root of the order folder (e.g., `OC_Sales_Tino_DT_Data/212074122/`). Currently, any non-AB PDF in the root is erroneously classified as `control_sheet`, while customer POs without the word `ab_` fail to be recognized as active PO baselines.
2. **Arbitrary or Missing Folder Names**: Folders are named `Kunde`, `Customer_PO`, `Bestellunterlagen`, `Auftrag`, `Scans`, or `Attachments`. In the current implementation, every file inside such folders defaults to `ignored_out_of_scope` because the folder name does not start with `01_`, `03_`, or `06_`.
3. **Cryptic PO Filenames**: Customer purchase orders often bear numeric names without the word `Bestellung` (e.g. `20929309_22500289.pdf` in order `212074266`). In a non-standard folder, this document is completely lost to the reconciliation engine.
4. **Out-of-Scope Files in Root**: Loose factory orders (`212074122+10_Rev1.pdf`), test protocols (`Prüfprotokoll 2860798_ADR282.pdf`), dimension sheets (`Maßbild ADR282.pdf`), or invoices (`281134184.pdf`) placed in the root folder are not pruned and pollute the audit scope.

### 1.4 Architectural Objectives
1. **Generic, Content-Driven Classification**: Classify documents based primarily on intrinsic text, layout fingerprinting, and structural markers.
2. **Multi-Layered Inference Pipeline**:
   - **Layer 1**: Deterministic layout and content fingerprinting (fast regex/token scoring).
   - **Layer 2**: Structural and filename heuristics (secondary hints and extension filters).
   - **Layer 3**: Lightweight LLM / Multimodal vision fallback (for scanned PDFs, broken CMap subset fonts, or borderline confidence scores).
3. **Location-Agnostic Contamination Guard**: Detect and quarantine foreign SAP orders, mismatched POs, and temporary lock files regardless of where they reside.
4. **100% Backwards Compatibility**: Retain folder prefix recognition as a secondary positive weight (+0.15 prior boost) without making it mandatory. Ensure all 15 existing ground-truth corpus cases continue to pass with zero regressions.

---

## 2. Document Taxonomy & Pydantic Data Model Additions

### 2.1 Complete Document Taxonomy
The engine classifies every file into one of the following roles:

```mermaid
flowchart TD
    Doc[Raw Document File] --> LockCheck{Temporary Lock File?}
    LockCheck -- Yes: ~$*, .~lock.* --> Lock[quarantined_temp_lock]
    LockCheck -- No --> ForeignCheck{Foreign SAP ID / PO Contamination?}
    ForeignCheck -- Yes: Foreign 212xxxxxx --> Foreign[quarantined_foreign]
    ForeignCheck -- No --> OutOfScopeCheck{Shop Floor / Quality / Invoice / CAD?}
    OutOfScopeCheck -- Yes --> OutOfScope[ignored_out_of_scope]
    OutOfScopeCheck -- No --> AuditCheck{Prior Audit Report?}
    AuditCheck -- Yes --> AuditReport[existing_audit_report]
    AuditCheck -- No --> CoreClassify[Core Order Classification]

    CoreClassify --> AB[SGB Auftragsbestätigung]
    CoreClassify --> PO[Customer Purchase Order]
    CoreClassify --> Email[Email Correspondence]
    CoreClassify --> Control[Internal Control Sheet]

    AB --> ABInit[initial_ab]
    AB --> ABAmend[ab_amendment]

    PO --> POInit[initial_po]
    PO --> POAmend[po_amendment]
    PO --> POSales[internal_sales_release]

    Email --> Override[schriftverkehr_override]
    Control --> Sheet[control_sheet]
```

### 2.2 Schema Additions in `rules/models.py`

The following types and fields must be added to `sgb_order_confirmation_agent/rules/models.py`:

```python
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
    "generic_document",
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
```

In `OrderDocumentArtifact`, update and expand the fields:

```python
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
```

---

## 3. Multi-Layered Inference Engine Architecture

The inference engine runs in a strict pipeline:

```mermaid
sequenceDiagram
    autonumber
    participant Parser as document_parser_tool
    participant Guard as contamination_guard
    participant Layer1 as Layer 1: Fingerprint
    participant Layer2 as Layer 2: Heuristics
    participant Layer3 as Layer 3: LLM Fallback
    participant Resolver as precedence_resolver

    Parser->>Guard: raw parsed OrderDocumentArtifact
    Guard->>Guard: Check lock files & foreign SAP/PO IDs
    alt Is Quarantined
        Guard-->>Resolver: OrderDocumentArtifact (quarantined)
    else Clean
        Guard->>Layer1: score_content_fingerprint(artifact)
        Layer1-->>Guard: Fingerprint Score & Role Candidate
        Guard->>Layer2: score_filename_heuristics(artifact, candidate)
        Layer2-->>Guard: Combined Confidence Score
        alt Confidence >= 0.75 AND extraction_status == "OK"
            Guard-->>Resolver: OrderDocumentArtifact (classified via rules)
        else Confidence < 0.75 OR needs_multimodal_vision == True
            Guard->>Layer3: classify_document_llm_fallback(artifact)
            Layer3-->>Guard: Strict JSON Classification Result
            Guard-->>Resolver: OrderDocumentArtifact (classified via LLM)
        end
    end
    Resolver->>Resolver: Resolve Precedence & Active PO/AB
```

---

## 4. Layer 1: Deterministic Content & Layout Fingerprinting

Layer 1 operates on normalized text extracted from `.pdf`, `.msg`, `.docx`, and `.odt` files. It evaluates the first 4,000 characters (header/meta) and the last 1,500 characters (closing/clauses), as well as table structures.

### 4.1 Corporate Header & Entity Recognition
Document roles depend fundamentally on *who issued the document*:
- **SGB Corporate Issuer**:
  - Tokens: `Sächsisch-Bayerische Starkstrom-Gerätebau`, `Starkstrom-Gerätebau GmbH`, `SGB-SMIT`, `Ohmstraße 1`, `08496 Neumark`, `Regensburg`, `SGB Starkstrom`.
  - Significance: Indicates internal documents (`initial_ab`, `ab_amendment`, `control_sheet`, `shop_floor_order`, `test_protocol`).
- **External Customer Issuer**:
  - Tokens: Customer headers (e.g. `UESA GmbH`, `enercity Netz`, `Stadtwerke Cham`, `MITNETZ STROM`, `Pfalzwerke`, `EWR Netz`, `KEW`, `Siemens`, `EnBW`, etc.) without SGB header.
  - Significance: Indicates commercial purchase orders (`initial_po`, `po_amendment`).

### 4.2 Comprehensive Marker & Token Catalogs

| Document Role | Primary German Tokens | Primary English Tokens | Structural / Layout Markers |
|---|---|---|---|
| `initial_ab` | `Auftragsbestätigung`, `Auftragsbestaetigung`, `Auftrags-Nr.`, `Auftragsnummer`, `SBG Auftrag`, `SGB-Auftrag` | `Order Confirmation`, `Sales Order Confirmation` | SGB corporate header, SAP table headers (`Pos.`, `Material-Nr.`, `Bezeichnung`, `Gesamtpreis Netto`), Orgalime S clause, CBAM clause. Must NOT contain amendment markers. |
| `ab_amendment` | `Änderung zur Auftragsbestätigung`, `Änderung zur AB`, `Auftragsänderung SGB`, `Korrektur zur Auftragsbestätigung`, `Nachtrag zur Auftragsbestätigung` | `Amendment to Order Confirmation`, `Revised Order Confirmation` | SGB header, references prior AB date/number, contains `STORNO` or modified position quantities/prices. |
| `initial_po` | `Bestellung`, `Kaufauftrag`, `Auftragserteilung`, `Bestellschein`, `Bestell-Nr.`, `Bestellnummer`, `Wir bestellen`, `Lieferanten-Nr.`, `Ihre Angebots-Nr.` | `Purchase Order`, `PO Number`, `We hereby order`, `Vendor No.`, `Order No.` | Customer issuer header, supplier named as SGB / Starkstrom-Gerätebau, delivery address, commercial payment terms. |
| `po_amendment` | `Bestelländerung`, `Bestellaenderung`, `Änderung zur Bestellung`, `Änderung der Bestellung`, `Korrektur zur Bestellung`, `Auftragsänderung`, `stornieren und ersetzen` | `PO Amendment`, `Purchase Order Revision`, `Change Order`, `Revised Purchase Order` | Customer issuer header, references original PO number, explicitly specifies amended line item or scope change. |
| `internal_sales_release` | `Angebot aktualisieren`, `Trafodummy`, `Messekessel`, `Vertriebsfreigabe`, `Vorabfreigabe`, `Kalkulationsblatt`, `susen_gritec` | `Internal Sales Release`, `Pre-calculation sheet` | Internal SGB sales annotations, draft order pricing calculation without customer sign-off. |
| `control_sheet` | `Kontrollblatt zur Auftragsprüfung`, `Kontrollblatt`, `Vertriebsauftrag`, `Trafo-Typ`, `SGB-Auftrags-Nr`, `Kunden-Auftrags-Nr`, `Prüfdatum`, `Geprüft von`, `Übersicht` | `Order Control Sheet`, `Verification Checklist` | Word table structure (`.docx`, `.odt`), fields for transformer electrical specs (kVA, kV, V, Uk%, Dyn5). |
| `existing_audit_report` | `Prüfbericht`, `Prufbericht`, `Abweichungsbericht`, `Reconciliation Report`, `SGB Order Confirmation Audit`, `Gesamtstatus: GREEN`, `Gesamtstatus: RED` | `Audit Report`, `Discrepancy Report` | Markdown or HTML structure, section headers matching agent report template. |
| `schriftverkehr_override` | `Von:`, `Gesendet:`, `An:`, `Betreff:`, `Lieferterminverschiebung`, `Preisanpassung`, `Terminverschiebung`, `Kompensation`, `Stornierung bestätigt` | `From:`, `Sent:`, `To:`, `Subject:`, `Delivery reschedule`, `Price adjustment` | Email headers (`.msg` text or PDF printout), conversational exchange between SGB sales and customer buyer. |
| `ignored_out_of_scope` (Invoice) | `Rechnung`, `Gutschrift`, `Rechnungs-Nr.`, `Rechnungsdatum`, `Steuer-Nr.`, `USt-IdNr.`, `Zahlungsziel`, `281134` | `Invoice`, `Credit Note`, `Tax Invoice`, `VAT ID` | SGB accounting header, invoice number format (`281134xxx`), bank details, tax breakdown. |
| `ignored_out_of_scope` (Delivery Note) | `Lieferschein`, `Warenbegleitschein`, `Versandanzeige`, `Lieferschein-Nr.`, `271118` | `Delivery Note`, `Packing Slip`, `Shipping Advice` | SGB shipping department header, delivery note number (`271118xxx`), package count, carrier name. |
| `ignored_out_of_scope` (Shop Order) | `Werksauftrag`, `Fertigungsauftrag`, `Arbeitsplan`, `Stückliste`, `Laufkarte` | `Shop Floor Order`, `Production Order`, `Manufacturing Routing` | Factory shop floor codes, format `<order_id>+<pos>_Rev<x>`, routing operations, assembly steps. |
| `ignored_out_of_scope` (Quality Test) | `Prüfprotokoll`, `Prufprotokoll`, `Werksprüfzeugnis`, `Routine Test Report`, `Abnahmeprotokoll`, `Messprotokoll`, `EN 10204` | `Test Certificate`, `Inspection Protocol`, `Routine Test Certificate` | Test bay measurements, winding resistance, no-load losses (P0), load losses (Pk), dielectric tests. |
| `ignored_out_of_scope` (Drawing / CAD) | `Maßbild`, `Massbild`, `Spezifikation`, `Zeichnung`, `Aufstellungsplan`, `Klemmenbelegung`, `CAD` | `Dimension Drawing`, `General Arrangement`, `Terminal Diagram`, `Specification Sheet` | Drawing numbers (`ADR...`, `VE...`), scale indicators, CAD title blocks. |

### 4.2a Titles, not mentions
Out-of-scope tokens (invoice, delivery note, shop order, test protocol, drawing) and the AB title count only as the document's title: a line among the first 15 lines that starts with the token, or a line that holds the token alone (optionally `Kopie`/`Original`/`Duplikat`), as the SGB print layout puts the title after the body text. A mention inside a sentence (`Dokumentation: Prüfprotokoll 1x am Trafo`, `E-Rechnungsverordnung`) is not a title. E-mails (`.msg`, or a document that opens with a mail header) are still searched in full. The drawing check runs after the AB check, because an AB lists `Technische Spezifikation` and `Maßbild` as attachments.
- A customer e-mail (sender outside SGB) that asks for a change is a `po_amendment`, and a customer e-mail is never an `initial_ab`, even when its subject quotes the AB.
- `Ersatz für unsere Auftragsbestätigung` marks an `ab_amendment`.
- Issuer names match whole words only (`RWE` does not match `Mehrwertsteuer`).
- A filename that names a PO or AB (`AB_212…`, `Änderung zur AB_212…`, `Bestellung…`, `Bestelländerung…`) wins over an out-of-scope content verdict, unless the filename also matches an out-of-scope pattern (`Rechnung…`, `Prüfprotokoll…`). Uploads carry no `01_`/`03_` folder hint, so this rule keeps uploaded POs and ABs in the review.

### 4.3 Content Fingerprinting Scoring Algorithm
Each candidate role computes a normalized score $S_{content} \in [0.0, 1.0]$ based on keyword density, title presence, and structural markers:

$$\text{Score}(R) = w_{title} \cdot \mathbb{I}_{title}(R) + w_{issuer} \cdot \mathbb{I}_{issuer}(R) + w_{tokens} \cdot \min\left(1.0, \frac{\sum \text{token\_hits}}{N_{required}}\right)$$

Where:
- $w_{title} = 0.50$ (Exact match on document title / main header)
- $w_{issuer} = 0.25$ (Matching corporate identity / issuer)
- $w_{tokens} = 0.25$ (Presence of supporting domain tokens)

Negative veto rules immediately zero out conflicting roles:
- If document contains `Änderung zur Auftragsbestätigung`, $\text{Score}(initial\_ab) \leftarrow 0.0$.
- If document contains `Rechnung` or SGB invoice layout, all PO and AB scores $\leftarrow 0.0$.
- If document contains `Werksauftrag` or `\d{9}\+\d{2}`, all PO and AB scores $\leftarrow 0.0$.

---

## 5. Layer 2: Structural & Filename Heuristics

Layer 2 evaluates external metadata: filename patterns, file extensions, and subfolder hints.

### 5.1 Filename Regex Patterns & Prior Weights

```python
FILENAME_RULES: list[tuple[re.Pattern, DocumentRole, DocumentSubCategory, float]] = [
    # Existing audit reports
    (re.compile(r"^00_pr[uü]fbericht.*\.md$", re.I), "existing_audit_report", "generic_document", 0.99),
    (re.compile(r".*pr[uü]fbericht_212\d{6}\.(md|html)$", re.I), "existing_audit_report", "generic_document", 0.95),

    # SGB AB Amendments
    (re.compile(r".*([aä]nderung.*zur.*ab|aenderung.*ab).*212\d{6}.*\.pdf$", re.I), "ab_amendment", "sgb_ab", 0.95),
    (re.compile(r".*ab.*rev\d+.*\.pdf$", re.I), "ab_amendment", "sgb_ab", 0.85),

    # SGB Initial AB
    (re.compile(r"^ab[_\s-]?212\d{6}.*\.pdf$", re.I), "initial_ab", "sgb_ab", 0.95),
    (re.compile(r".*auftragsbest[aä]tigung.*212\d{6}.*\.pdf$", re.I), "initial_ab", "sgb_ab", 0.90),

    # Customer PO Amendments
    (re.compile(r".*(bestell[aä]nderung|[aä]nderung.*auftrag|change.*order).*\.pdf$", re.I), "po_amendment", "customer_po", 0.90),

    # Customer Initial PO
    (re.compile(r".*(bestellung|purchase.*order|kunde.*po).*\.pdf$", re.I), "initial_po", "customer_po", 0.85),
    (re.compile(r"^kw[_\s-]?\d+.*bestellung.*\.pdf$", re.I), "initial_po", "customer_po", 0.90),
    (re.compile(r"^\d{7,10}_\d{7,10}\.pdf$", re.I), "initial_po", "customer_po", 0.40),  # Ambiguous numeric filename like 20929309_22500289.pdf

    # Control sheets
    (re.compile(r"^(übersicht|uebersicht|kontrollblatt|212\d{6})\.(docx|odt)$", re.I), "control_sheet", "control_sheet", 0.95),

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
    (re.compile(r".*(lieferterminverschiebung|preisanpassung|storno|kl[aä]rung).*\.msg$", re.I), "schriftverkehr_override", "email_correspondence", 0.90),
]
```

### 5.2 Folder Prefix Boosts (Backwards Compatibility)
If the document is located in a prefixed subfolder, Layer 2 adds an additive boost $\Delta_{folder} = +0.15$ to the matching role:
- `subfolder.startswith("01_")` $\rightarrow$ boost `initial_po`, `po_amendment`, `internal_sales_release`
- `subfolder.startswith("03_")` $\rightarrow$ boost `initial_ab`, `ab_amendment`
- `subfolder.startswith("06_")` $\rightarrow$ boost `schriftverkehr_override`
- `subfolder.startswith(("02_", "04_", "05_"))` $\rightarrow$ boost `ignored_out_of_scope`

**Crucial Invariant**: If no prefix exists (`subfolder == ""` or arbitrary name like `Customer`), the boost is simply $0.0$. The document is successfully classified solely on Layer 1 and filename patterns without penalty.

---

## 6. Layer 3: Lightweight Few-Shot LLM / Multimodal Classifier Fallback

> **Runtime limits (current):** Layer 3 runs concurrently (10 workers, 25 s per call) and at most 40 times per folder inspection. Files that wanted a model check after the budget was used up keep the rule-based result, carry `metadata.classification_capped = true` and are listed in the report and in `readability.classified_by_rules_only_after_ai_limit`. Parsers cover `.pdf`, `.msg`, `.docx`/`.dotx`/`.odt`, `.xlsx`/`.xlsm` and text; unreadable files are reported with a reason and never dropped silently.

When deterministic layers cannot achieve high confidence or when the document cannot be parsed into clear text, the engine falls back to `AGENT_MODEL` (default `gemini-3.8-flash`) multimodal vision.

### 6.1 Trigger Conditions
Layer 3 is invoked if and only if any of the following conditions hold:
1. **Extraction Quality Issue**:
   - `extraction_status == "SCANNED_IMAGE_ONLY"` (scanned image PDF with no text layer).
   - `extraction_status == "BROKEN_CMAP_SUBSET_FONT"` (raw subset symbol soup like `!"# $ "#%&`).
2. **Ambiguous Score**:
   - $\max(\text{Confidence}) < 0.70$.
3. **Borderline Conflict**:
   - Difference between the top two candidate role scores is $< 0.15$ (e.g. an email forwarding a PO amendment where both PO and correspondence scores are high).

### 6.2 Model & Parameter Configuration
- **Model**: `AGENT_MODEL` (default `gemini-3.8-flash`) via Google GenAI SDK (Vertex AI EU endpoint `https://aiplatform.eu.rep.googleapis.com`).
- **Temperature**: `0.0` (strictly deterministic).
- **Thinking Budget**: `0` (classification task, reasoning tokens disabled for maximum speed).
- **Timeout**: `6.0` seconds with graceful fallback to top heuristic.
- **Multimodal Payload**: For scanned PDFs, pass first 2 pages as inline images / PDF bytes. For text documents, pass first 3,000 characters.

### 6.3 Prompt Contract & Few-Shot Examples

```text
You are an expert SGB Distribution Transformer (DT) document classifier.
Classify the given document into exactly ONE role from this taxonomy:
- initial_po: Customer Purchase Order establishing original commercial terms.
- po_amendment: Customer change order / revision modifying an existing PO.
- internal_sales_release: Internal SGB pre-calculation, offer update, or sales release.
- initial_ab: Official SGB Auftragsbestätigung (order confirmation) issued to customer.
- ab_amendment: SGB Änderung zur Auftragsbestätigung revising order terms or storno.
- schriftverkehr_override: Email correspondence confirming price, delivery week, or scope change.
- control_sheet: Internal SGB Kontrollblatt zur Auftragsprüfung (.docx / .odt checklist).
- existing_audit_report: Prior agent reconciliation report (Prüfbericht).
- ignored_out_of_scope: Factory order (Werksauftrag), test protocol (Prüfprotokoll), dimension drawing (Maßbild), invoice (Rechnung), or delivery note (Lieferschein).
- quarantined_foreign: Belongs entirely to a different SAP order ID.

Return a JSON object conforming exactly to this schema:
{
  "role": "<DocumentRole>",
  "sub_category": "<customer_po|sgb_ab|control_sheet|email_correspondence|invoice|delivery_note|shop_floor_order|test_protocol|technical_drawing|spec_sheet|generic_document>",
  "confidence": <float between 0.0 and 1.0>,
  "detected_issuer": "<Entity name, e.g. UESA GmbH or SGB Neumark>",
  "detected_doc_type_raw": "<Original heading, e.g. Bestellung or Auftragsbestätigung>",
  "detected_sap_order_ids": ["<9-digit IDs>"],
  "detected_customer_pos": ["<PO numbers>"],
  "rationale": "<Concise 1-sentence explanation>"
}
```

---

## 7. Contamination Guard & Quarantine Architecture

Contamination checks run independently of folder location. A file in the root directory or inside `My_Files/` is quarantined just as strictly as a file in `05_Lieferscheine und Rechnungen/`.

### 7.1 Deterministic Quarantine Rules
1. **Temporary Office Lock Files**:
   - Files matching `~$*`, `.~lock.*`, `._*` are immediately marked:
     `document_role = "quarantined_temp_lock"`, `is_in_scope = False`, `is_quarantined = True`.
2. **Foreign SAP Order Contamination**:
   - Any document mentioning one or more foreign SGB SAP order IDs (`212xxxxxx` $\neq$ `target_order_id`) where the `target_order_id` is **absent** from the document is immediately marked:
     `document_role = "quarantined_foreign"`, `is_in_scope = False`, `is_quarantined = True`.
   - *Exception*: Legitimate multi-order schedules or framework contract tables that explicitly include the `target_order_id` alongside other orders are NOT quarantined.
3. **Mismatched Customer PO Contamination**:
   - If an `expected_customer_po` is provided (e.g. from the root control sheet or initial query) and a document references a customer PO number that conflicts with `expected_customer_po` while omitting the `target_order_id`, it is quarantined:
     `document_role = "quarantined_foreign"`, `is_in_scope = False`, `is_quarantined = True`.

### 7.2 Out-of-Scope vs. Quarantined Distinction
It is critical to distinguish between *contaminated* documents and *out-of-scope* documents:
- **`quarantined_foreign`**: Represents a risk of data leakage or cross-order corruption (e.g. an invoice or AB from order `212074267` accidentally saved into `212074266`). These trigger RED traffic light warnings in the final `Prüfbericht`.
- **`ignored_out_of_scope`**: Legitimate documents belonging to the **same** order that are simply not part of commercial PO/AB reconciliation (e.g. `212074266+10_Rev1.pdf` shop floor order, or `Maßbild ADR282.pdf`). These are silently ignored without raising false alarms (`is_in_scope = False`, `is_quarantined = False`).

---

## 8. Exact Component Signatures & Pseudocode

### 8.1 Dedicated Module: `rules/document_classifier.py`

Create a new dedicated module `sgb_order_confirmation_agent/rules/document_classifier.py`:

```python
"""Multi-layered, content-driven document classification engine."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from .contamination_guard import extract_po_numbers, extract_sap_order_ids, normalize_nfc
from .models import ClassificationResult, DocumentRole, DocumentSubCategory, OrderDocumentArtifact

logger = logging.getLogger(__name__)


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

    # 1. Out-of-scope checks
    if any(k in head for k in ("rechnung", "gutschrift", "rechnungs-nr", "rechnungsdatum")) or "281134" in head:
        return "ignored_out_of_scope", "invoice", 0.95, {"matched": "invoice_tokens"}

    if any(k in head for k in ("lieferschein", "warenbegleitschein", "271118")):
        return "ignored_out_of_scope", "delivery_note", 0.95, {"matched": "delivery_tokens"}

    if any(k in head for k in ("werksauftrag", "fertigungsauftrag")) or re.search(r"212\d{6}\+\d{2}", head):
        return "ignored_out_of_scope", "shop_floor_order", 0.95, {"matched": "shop_order_tokens"}

    if any(k in head for k in ("prüfprotokoll", "prufprotokoll", "werksprüfzeugnis", "routine test report")):
        return "ignored_out_of_scope", "test_protocol", 0.95, {"matched": "test_protocol_tokens"}

    if any(k in head for k in ("maßbild", "massbild", "spezifikation", "abmessungen und gewichte")):
        return "ignored_out_of_scope", "technical_drawing", 0.90, {"matched": "drawing_tokens"}

    # 2. Existing audit report
    if "prüfbericht — auftragsbestätigungs-abgleich" in head or "reconciliation report" in head:
        return "existing_audit_report", "generic_document", 0.99, {"matched": "audit_report_tokens"}

    # 3. Control sheet
    if any(k in head for k in ("kontrollblatt zur auftragsprüfung", "vertriebsauftrag", "trafo-typ")):
        return "control_sheet", "control_sheet", 0.95, {"matched": "control_sheet_tokens"}

    # 4. SGB AB vs AB Amendment
    has_sgb_header = any(k in head for k in ("sächsisch-bayerische starkstrom", "starkstrom-gerätebau", "sgb", "neumark"))
    if any(k in head for k in ("änderung zur auftragsbestätigung", "änderung zur ab", "auftragsänderung sgb")):
        return "ab_amendment", "sgb_ab", 0.95, {"matched": "ab_amendment_tokens"}

    if "auftragsbestätigung" in head or "auftragsbestaetigung" in head:
        if has_sgb_header or "ihre bestellung" in head or "orgalime" in full_sample:
            return "initial_ab", "sgb_ab", 0.95, {"matched": "ab_tokens"}

    # 5. Customer PO vs PO Amendment
    if any(k in head for k in ("bestelländerung", "bestellaenderung", "änderung zur bestellung", "change order")):
        return "po_amendment", "customer_po", 0.95, {"matched": "po_amendment_tokens"}

    if any(k in head for k in ("bestellung", "purchase order", "wir bestellen", "bestell-nr", "bestellnummer")):
        return "initial_po", "customer_po", 0.90, {"matched": "po_tokens"}

    # 6. Email correspondence
    if any(k in head for k in ("von:", "from:", "gesendet:", "betreff:")) and any(
        k in full_sample for k in ("termin", "liefertermin", "verschiebung", "preisanpassung", "storno")
    ):
        return "schriftverkehr_override", "email_correspondence", 0.85, {"matched": "email_override_tokens"}

    # 7. Internal sales release
    if any(k in head for k in ("angebot aktualisieren", "trafodummy", "messekessel", "vertriebsfreigabe")):
        return "internal_sales_release", "customer_po", 0.85, {"matched": "internal_sales_tokens"}

    return None, None, 0.0, {"reason": "no_clear_token_match"}


def score_filename_heuristics(
    filename: str,
    subfolder: str = "",
) -> tuple[DocumentRole | None, DocumentSubCategory | None, float, str]:
    """Layer 2: Match filename patterns and apply optional folder boost."""
    norm_name = normalize_nfc(filename).strip()
    norm_sub = normalize_nfc(subfolder).strip()

    role = None
    sub_cat = None
    confidence = 0.0
    rationale = ""

    for pattern, r, sc, conf in FILENAME_RULES:
        if pattern.match(norm_name):
            role = r
            sub_cat = sc
            confidence = conf
            rationale = f"Matched filename regex: {pattern.pattern}"
            break

    # Apply folder boost (+0.15) if subfolder aligns with role
    if role:
        if norm_sub.startswith("01_") and role in ("initial_po", "po_amendment", "internal_sales_release"):
            confidence = min(1.0, confidence + 0.15)
        elif norm_sub.startswith("03_") and role in ("initial_ab", "ab_amendment"):
            confidence = min(1.0, confidence + 0.15)
        elif norm_sub.startswith("06_") and role == "schriftverkehr_override":
            confidence = min(1.0, confidence + 0.15)

    return role, sub_cat, confidence, rationale


def infer_document_role(
    artifact: OrderDocumentArtifact,
    target_order_id: str,
    expected_customer_po: str | None = None,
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
    if name_nfc.startswith(("~$", ".~lock.", "._")):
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
            is_in_scope=False,
            is_quarantined=True,
            quarantine_reason=f"Fremdbeleg isoliert: Verweist auf fremden SAP-Auftrag {foreign_str} (Ziel: {clean_target_id}).",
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

    # Step 4: Layer 1 Content Fingerprint
    l1_role, l1_sub, l1_conf, l1_meta = score_content_fingerprint(text_nfc, filename=name_nfc)

    # Step 5: Layer 2 Filename & Heuristics
    l2_role, l2_sub, l2_conf, l2_rationale = score_filename_heuristics(name_nfc, subfolder=sub_nfc)

    # Arbitration between Layer 1 and Layer 2
    final_role = l1_role or l2_role or "ignored_out_of_scope"
    final_sub = l1_sub or l2_sub or "generic_document"
    final_conf = max(l1_conf, l2_conf)
    method = "rule_content_fingerprint" if l1_conf >= l2_conf else "rule_filename_heuristic"

    # If Layer 1 and Layer 2 agree, boost confidence
    if l1_role and l2_role and l1_role == l2_role:
        final_conf = min(1.0, max(l1_conf, l2_conf) + 0.10)

    # Fallback to control sheet if .docx/.odt with no conflicting tokens
    if final_role == "ignored_out_of_scope" and name_nfc.lower().endswith((".docx", ".odt")):
        final_role = "control_sheet"
        final_sub = "control_sheet"
        final_conf = 0.85
        method = "rule_filename_heuristic"

    # Step 6: Trigger Layer 3 LLM fallback if unreadable or low confidence
    if (artifact.needs_multimodal_vision or final_conf < 0.70) and not artifact.is_quarantined:
        # Calls classify_document_llm_fallback (see Section 8.2)
        llm_result = classify_document_llm_fallback(artifact, target_order_id)
        if llm_result is not None:
            return llm_result

    is_scope = final_role not in ("existing_audit_report", "ignored_out_of_scope", "quarantined_foreign", "quarantined_temp_lock")

    return ClassificationResult(
        role=final_role,
        sub_category=final_sub,
        confidence=final_conf,
        inference_method=method,
        detected_sap_order_ids=sap_ids,
        detected_customer_pos=po_nums,
        rationale=l2_rationale or str(l1_meta),
        is_in_scope=is_scope,
        is_quarantined=False,
    )
```

### 8.2 Layer 3 Implementation Signature

```python
def classify_document_llm_fallback(
    artifact: OrderDocumentArtifact,
    target_order_id: str,
) -> ClassificationResult | None:
    """Call lightweight Gemini 3.8 Flash / Multimodal vision to classify ambiguous or scanned files.

    Returns ClassificationResult on success, or None to fall back to heuristics on timeout/error.
    """
    try:
        from google.adk.models.google_llm import Gemini
        # Prepare lightweight structured call with timeout 6.0s
        # If artifact.needs_multimodal_vision, passes base64 page 1 image
        # Returns parsed ClassificationResult with inference_method="llm_multimodal_fallback"
        pass
    except Exception as exc:
        logger.warning("LLM classification fallback failed for %s: %s", artifact.filename, exc)
        return None
```

### 8.3 Refactoring `contamination_guard.py`

In `sgb_order_confirmation_agent/rules/contamination_guard.py`:
- Replace the legacy `_determine_role` helper with `infer_document_role` from `document_classifier.py`.
- Update `classify_and_filter_artifacts`:
  - Run `infer_document_role` for each artifact.
  - Update `art.document_role = result.role`, `art.confidence = result.confidence`, `art.inference_method = result.inference_method`, etc.
  - Set `art.is_in_scope = result.is_in_scope`, `art.is_quarantined = result.is_quarantined`, `art.quarantine_reason = result.quarantine_reason`.

### 8.4 Refactoring `m365_order_tool.py`

In `sgb_order_confirmation_agent/tools/m365_order_tool.py`:
- Modify `_inspect_onedrive_order_folder_impl`:
  - **Remove rigid folder name checks**: Replace `if item_name.startswith(("02_", "04_"))` with a generic file crawler.
  - Traverse both root files and subfolders (depth 1 and 2).
  - Fast-prune only non-order binary file extensions before downloading bytes:
    - Prune: `.dwg`, `.dxf`, `.step`, `.stp`, `.zip`, `.exe`, `.tar`, `~$*`.
    - These receive an immediate stub `OrderDocumentArtifact` with `document_role = "ignored_out_of_scope"`, saving network bandwidth.
  - Download all candidate documents (`.pdf`, `.msg`, `.docx`, `.odt`) and submit to `classify_and_filter_artifacts`.

### 8.5 Refactoring `document_parser_tool.py`

In `sgb_order_confirmation_agent/tools/document_parser_tool.py`:
- In `parse_local_order_folder`:
  - Remove `if top_sub.startswith(("02_", "04_"))` hardcoded skip.
  - Parse all non-lock files and let `classify_and_filter_artifacts` classify them generically.

### 8.6 Chat Upload Ingestion (`upload_inspection_tool.py`)

In `sgb_order_confirmation_agent/tools/upload_inspection_tool.py` (`inspect_uploaded_documents`) and `sgb_order_confirmation_agent/workflow/upload_callbacks.py`:
- Files uploaded directly in Gemini Enterprise chat are persisted as session artifacts and routed through the exact same `classify_and_filter_artifacts` and title-based classification pipeline (§4.2a), ensuring uploaded POs and ABs without `01_`/`03_` folder hints are never dropped silently.

---

## 9. Comprehensive Test & Verification Plan

The implementation must include comprehensive unit and integration tests under `tests/test_generic_document_inference.py`.

### 9.1 Test Matrix

| Test ID | Scenario | Input Files / Setup | Expected Outcome |
|---|---|---|---|
| `TEST-INFER-01` | Flat folder with loose PO | Root folder: `20929309_22500289.pdf` (Customer PO text without "Bestellung" in filename) and `AB_212074266.pdf`. No subfolders. | `20929309_22500289.pdf` classified as `initial_po` (`confidence >= 0.85`, `in_scope = True`). `AB_212074266.pdf` classified as `initial_ab`. |
| `TEST-INFER-02` | Flat folder with loose Kontrollblatt | Root folder: `212074122.docx` containing "Kontrollblatt zur Auftragsprüfung". No subfolder. | Classified as `control_sheet` (`confidence >= 0.90`, `in_scope = True`). |
| `TEST-INFER-03` | Non-standard arbitrary subfolder names | Subfolders: `Customer_Docs/Order_BES385510.pdf`, `SGB_Internal/Confirmation.pdf`, `Mails/Reschedule.msg`. | `Order_BES385510.pdf` $\rightarrow$ `initial_po`. `Confirmation.pdf` $\rightarrow$ `initial_ab`. `Reschedule.msg` $\rightarrow$ `schriftverkehr_override`. |
| `TEST-INFER-04` | English language Purchase Order | Root folder: `PO_987654.pdf` with "Purchase Order", "Vendor: Starkstrom-Gerätebau", "Delivery Address", "Net 30 Days". | Classified as `initial_po` (`confidence >= 0.85`, `detected_doc_type_raw = "Purchase Order"`). |
| `TEST-INFER-05` | PO Amendment vs Initial PO distinction | Two files: `PO_100.pdf` ("Wir bestellen...") and `Revision_PO_100.pdf` ("Bestelländerung zu PO_100..."). | `PO_100.pdf` $\rightarrow$ `initial_po`. `Revision_PO_100.pdf` $\rightarrow$ `po_amendment`. Resolver sets `Revision_PO_100.pdf` as active PO. |
| `TEST-INFER-06` | Out-of-scope files loose in root folder | Loose files: `212074122+10_Rev1.pdf` (Werksauftrag), `Prüfprotokoll 2860798.pdf`, `Maßbild ADR282.pdf`, `281134184.pdf` (Rechnung). | All 4 files classified as `ignored_out_of_scope` (`in_scope = False`, `is_quarantined = False`). Neither causes false positive PO/AB nor triggers foreign quarantine. |
| `TEST-INFER-07` | Loose foreign invoice contamination | Loose file: `281134329.pdf` (Invoice referencing foreign order `212074267` in folder `212074266`). | Classified as `quarantined_foreign` (`in_scope = False`, `is_quarantined = True`, quarantine reason includes `212074267`). |
| `TEST-INFER-08` | Temporary Office lock files | Loose file: `~$ersicht.docx` and `.~lock.Order.pdf#`. | Classified as `quarantined_temp_lock` (`in_scope = False`, `is_quarantined = True`). |
| `TEST-INFER-09` | Scanned image PDF triggers LLM fallback | Mock artifact with `extraction_status = "SCANNED_IMAGE_ONLY"`, `needs_multimodal_vision = True`. | Layer 3 fallback is triggered; returns mock classification with `inference_method = "llm_multimodal_fallback"`. |
| `TEST-INFER-10` | 100% Backwards Compatibility with Ground Truth Corpus | All 15 existing orders in `Personal Notes/Order Confirmation Agent/Test Data - DT/` tested via `test_corpus_ground_truth.py`. | 100% of tests in `test_corpus_ground_truth.py` pass with identical status and escalation categories. |

### 9.2 Mock Test Samples in Code
Unit test definitions should provide reproducible byte/text fixtures:

```python
MOCK_PO_TEXT = """
UESA GmbH
Gutenbergstraße 2
01968 Senftenberg

BESTELLUNG Nr. BES385510
Datum: 12.01.2026

Lieferant:
Sächsisch-Bayerische Starkstrom-Gerätebau GmbH
Ohmstraße 1
08496 Neumark

Wir bestellen hiermit gemäß Ihren Bedingungen:
Pos. 1: Drehstrom-Öl-Verteilungstransformator 630 kVA
Menge: 1 Stck.
Einzelpreis: 16.920,00 EUR
Liefertermin: KW 24/2026
Lieferanschrift: Lager UESA, Werk 2
Zahlungsbedingungen: 30 Tage netto
"""

MOCK_AB_TEXT = """
Sächsisch-Bayerische Starkstrom-Gerätebau GmbH
Ohmstraße 1, 08496 Neumark

AUFTRAGSBESTÄTIGUNG
Auftrags-Nr.: 212073561
Datum: 15.01.2026
Ihre Bestellung: BES385510 vom 12.01.2026
Kunden-Nr.: 104230

Pos. Material-Nr. Bezeichnung                       Menge     Gesamtpreis Netto
10   VE171627     Drehstrom-Öl-Transformator 630 kVA 1 ST      16.920,00 EUR

Liefertermin: KW 24/2026
Zahlungsbedingung: 30 Tage netto

Lieferung erfolgt auf Basis von Orgalime S 2014 sowie CBAM-Erklärung.
"""

MOCK_WERKSAUFTRAG_TEXT = """
SGB Neumark - Fertigung DT
WERKSAUFTRAG
Auftrag: 212073561+10_Rev1
Artikel: VE171627
Routing / Arbeitsgang 10: Wickelei
Routing / Arbeitsgang 20: Kernmontage
Routing / Arbeitsgang 30: Ofentrocknung
"""

MOCK_RECHNUNG_TEXT = """
SGB Neumark - Rechnungswesen
RECHNUNG Nr. 281134963
Rechnungsdatum: 20.06.2026
Zu SGB Auftrag: 212073561
Lieferschein: 271118230
Gesamtbetrag Netto: 16.920,00 EUR
USt (19 %): 3.214,80 EUR
Endbetrag: 20.134,80 EUR
"""
```

---

## 10. Summary & Hand-off Instructions for Implementation

### 10.1 Key Implementation Steps for the Flash Implementation Subagent
1. **Model Updates**: In `rules/models.py`, add `InferenceMethod`, `DocumentSubCategory`, `ClassificationResult`, and extend `OrderDocumentArtifact` with confidence, inference method, rationale, detected issuer, and doc type.
2. **New Classifier Module**: Create `rules/document_classifier.py` containing `score_content_fingerprint`, `score_filename_heuristics`, `classify_document_llm_fallback`, and `infer_document_role`.
3. **Contamination Guard Integration**: Refactor `rules/contamination_guard.py` to delegate role detection to `infer_document_role` while preserving strict SAP and PO contamination quarantine.
4. **Tool Crawler Updates**:
   - In `tools/m365_order_tool.py` (`_inspect_onedrive_order_folder_impl`), remove hardcoded `02_`, `04_` folder skips; prune non-document binary formats (.dwg, .dxf, .step, .zip) early, and download/classify all candidate documents.
   - In `tools/document_parser_tool.py` (`parse_local_order_folder`), traverse the entire order folder without prefix filtering.
5. **Comprehensive Tests**: Create `tests/test_generic_document_inference.py` covering all 10 scenarios in Section 9.1 and ensure `tests/test_corpus_ground_truth.py` runs 100% green.
