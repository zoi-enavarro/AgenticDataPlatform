---
title: "Agent Fleet Catalog"
type: catalog
status: active
generated: true
stale_after: "2027-02-15"
---

# Agent Fleet Catalog

## Executive Overview
This document provides a consolidated view of all active agents in the SGB platform fleet. It includes routing IDs, assigned business units, component tool registries, and predefined system interaction prompts.

## Fleet Summary
| Agent Name | Display ID | Department | BUs | Owner | Cloud Run Engine | Gateway Posture |
|---|---|---|---|---|---|---|
| agent_health_agent | GLB-GRP-IT-HealthMonitor | platform |  | Omar Safi | N/A | N/A |
| sgb_contract_agent | GLB-GRP-LEGAL-ContractReview | legal | dt, pt, lpt | Bernhard Kühn | 6302809668737564672 (dev) | False (dev) |
| sgb_deal_desk_agent | GLB-GRP-OPS-DealDeskPrice | lead-buyers |  | Omar Safi | 46313628785180672 (dev) | False (dev) |
| sgb_order_confirmation_agent | DE-SGB-SALES-OrderReconciliation | sales | dt | EXT-Rauser@sgb-trafo.de | 7037473651603537920 (dev) | False (dev) |

## Tool Inventories
### agent_health_agent
- **Native Tools**: select_output_language, get_feedback_overview, get_feedback_summary, get_feedback_comments

### sgb_contract_agent
- **Native Tools**: load_business_unit_checklist, extract_contract_text_from_pdf, extract_previous_report_from_docx, generate_contract_review_reports, validate_contract_review_data
- **MCP Servers**: sgb-docx-templater-mcp

### sgb_deal_desk_agent
- **Native Tools**: select_output_language, calculate_price_ranges, assess_risk_level

### sgb_order_confirmation_agent
- **Native Tools**: list_onedrive_order_folders, inspect_order_folder_documents, reconcile_order_confirmation, search_order_emails, stage_order_clarification_draft, stage_order_report_pdf_to_onedrive

## Starter Prompts & Placeholder Text
### agent_health_agent
**Placeholder Text**: `Agenten-Telemetrie, Feedback-Quoten und Latenzen abfragen...`
**Starter Prompts**:
- Zeige mir die aggregierte Feedback-Zusammenfassung und Sentiment-Verteilung aller Agenten der letzten 14 Tage.
- Analysiere die Fehlerraten und das negative Nutzerfeedback für den Contract Review Agenten in der Dev-Umgebung.
- Wie hoch ist das pseudonymisierte Feedback-Aufkommen über alle Business Units im aktuellen Release?

### sgb_contract_agent
**Placeholder Text**: `Vertrag oder Klauseln zur Prüfung einfügen (FIDIC, VOB/B, Haftung, Pönale)...`
**Starter Prompts**:
- Prüfe diesen Transformatoren-Liefervertrag auf Haftungsbeschränkungen und Vertragsstrafen (Pönale-Cap max. 5%).
- Führe ein Stage-1 Initial Review für dieses FIDIC Yellow Book Angebot der BU Large Power Transformers (LPT) durch.
- Gleiche die Gewährleistungsfristen und Nachverhandlungspunkte aus dem vorherigen Stage-2 Report ab.

### sgb_deal_desk_agent
**Placeholder Text**: `GOES-Benchmark, Preisspannen und EZB-Währungskurse für Verhandlungen abfragen...`
**Starter Prompts**:
- Berechne die EU vs. Non-EU Preisspannen für kornorientiertes Elektroblech (GOES) unter Berücksichtigung aktueller EZB-Referenzkurse.
- Analysiere das Rohstoff- und Länderrisiko für GOES-Lieferungen im nächsten Quartal für unsere Lead Buyer Verhandlung.
- Ermittle die historische Preisvolatilität und Währungsabsicherungsmargen für US-Dollar-Lieferanten.

### sgb_order_confirmation_agent
**Placeholder Text**: `Kundenbestellung (PO), Auftragsbestätigung (AB) oder Kontrollblatt zur Abstimmung angeben...`
**Starter Prompts**:
- Gleiche die Kundenbestellung (PO) gegen die Auftragsbestätigung (AB) und das technische Kontrollblatt für den DT-Transformator ab.
- Suche im OneDrive-Auftragsordner nach Abweichungen bei Lieferterminen und Zahlungsbedingungen für Projekt OC-48201.
- Erstelle einen Klärungsentwurf für technische Abweichungen zwischen PO und Auftragsbestätigung.

