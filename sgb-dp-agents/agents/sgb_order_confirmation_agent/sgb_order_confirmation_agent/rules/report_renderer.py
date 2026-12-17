"""SGB-SMIT corporate theme HTML artifact renderer for DT order confirmation reports."""

from __future__ import annotations

import datetime
import html

from ..assets import logo_data_uri
from .models import ReconciliationReport


def format_pruefbericht_html(report: ReconciliationReport) -> str:
    """Render a self-contained SGB-SMIT corporate theme HTML artifact (`00_Prüfbericht_<id>.html`).

    Uses the official SGB-SMIT Corporate Blue (`#004899`), SGB-SMIT Corporate Orange (`#EB6209`),
    and traffic-light glow cards matching the SGB-SMIT Auftragsvergleich design system.
    """
    status_meta = {
        "GREEN": {
            "css_class": "gruen",
            "pill_label": "🟢 GRÜN — FREIGABE ERTEILT",
            "headline": "Freigabe möglich — Vollständige Übereinstimmung",
            "subline": "Alle kaufmännischen und technischen Prüfpunkte zwischen Kundenbestellung und SGB-Auftragsbestätigung stimmen überein.",
            "icon": "✓",
        },
        "YELLOW": {
            "css_class": "gelb",
            "pill_label": "🟡 GELB — FREIGABE MIT HINWEIS",
            "headline": "Innerhalb Toleranz / SGB-Baseline — Freigabe nach Sichtung",
            "subline": "Abweichungen liegen innerhalb der zulässigen technischen Toleranzen (±10 %) oder betreffen zulässige SGB-Standardklauseln.",
            "icon": "!",
        },
        "RED": {
            "css_class": "rot",
            "pill_label": "🔴 ROT — KLÄRUNG / KORREKTUR ERFORDERLICH",
            "headline": "Abweichung erkannt — SAP-Korrektur oder Vertriebsklärung erforderlich",
            "subline": "Mindestens ein kaufmännisches oder technisches Pflichtkriterium weicht außerhalb der zulässigen Toleranz ab.",
            "icon": "✕",
        },
    }[report.overall_status]

    total_findings = len(report.findings)
    green_count = sum(1 for f in report.findings if f.severity == "GREEN")
    yellow_count = sum(1 for f in report.findings if f.severity == "YELLOW")
    red_count = sum(1 for f in report.findings if f.severity == "RED")
    timestamp_de = datetime.datetime.now(datetime.timezone.utc).strftime("%d.%m.%Y %H:%M UTC")

    sap_id = html.escape(report.sap_order_id or "k. A.")
    customer = html.escape(report.customer_name or "k. A.")
    po_num = html.escape(report.customer_po_number or "k. A.")
    po_src = html.escape(report.active_po_source or "k. A.")
    ab_src = html.escape(report.active_ab_source or "k. A.")

    superseded_html = (
        "<ul>" + "".join(f"<li><code>{html.escape(s)}</code></li>" for s in report.superseded_sources) + "</ul>"
        if report.superseded_sources
        else "<span class='muted'>Keine überholten Vorversionen</span>"
    )
    storno_html = (
        "<ul>" + "".join(f"<li><code>{html.escape(s)}</code></li>" for s in report.storno_positions) + "</ul>"
        if report.storno_positions
        else "<span class='muted'>Keine Storno-Positionen (0,00 EUR)</span>"
    )
    quarantine_html = (
        "<ul class='quarantine-list'>"
        + "".join(f"<li>⚠️ <code>{html.escape(q)}</code></li>" for q in report.quarantined_files)
        + "</ul>"
        if report.quarantined_files
        else "<span class='ok-badge'>✓ Keine Fremdbelege erkannt (Ordner-Hygiene OK)</span>"
    )
    vision_html = (
        "<ul>" + "".join(f"<li>🔍 <code>{html.escape(m)}</code></li>" for m in report.multimodal_vision_files) + "</ul>"
        if report.multimodal_vision_files
        else "<span class='muted'>Alle Dokumente direkt maschinenlesbar (OK)</span>"
    )

    rows_html: list[str] = []
    for f in report.findings:
        sev_cls = {"GREEN": "gruen", "YELLOW": "gelb", "RED": "rot"}[f.severity]
        sev_label = {"GREEN": "🟢 GRÜN", "YELLOW": "🟡 GELB", "RED": "🔴 ROT"}[f.severity]
        row_cls = f"row-{sev_cls}"
        rows_html.append(
            f"<tr class='{row_cls}'>"
            f"<td class='col-field'><strong>{html.escape(f.field_or_position)}</strong></td>"
            f"<td class='col-val'>{html.escape(f.po_value)}</td>"
            f"<td class='col-val'>{html.escape(f.ab_value)}</td>"
            f"<td class='col-cat'><span class='cat-badge'>{html.escape(f.category)}</span></td>"
            f"<td class='col-status'><span class='status-pill {sev_cls}'>{sev_label}</span></td>"
            f"<td class='col-exp'>{html.escape(f.explanation_de)}</td>"
            f"</tr>"
        )
    table_body_html = "\n".join(rows_html) if rows_html else (
        "<tr><td colspan='6' class='muted'>Keine Einzelbefunde vorhanden.</td></tr>"
    )

    if report.action_items_de:
        actions_html = (
            "<ol class='action-list'>"
            + "".join(f"<li>{html.escape(a)}</li>" for a in report.action_items_de)
            + "</ol>"
        )
    else:
        actions_html = (
            "<div class='empfehlung-text gruen'>"
            "<strong>Freigabe erteilt:</strong> Es liegen keine offenen Abweichungen vor. "
            "Keine SAP-Korrektur und keine Rückfrage an den Vertrieb erforderlich."
            "</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>SGB-SMIT Prüfbericht — SAP-Auftrag {sap_id}</title>
  <style>
    :root {{
      --bg-primary: #f8fafc;
      --bg-card: #ffffff;
      --border-color: #e2e8f0;
      --text-primary: #0f172a;
      --text-secondary: #475569;
      --text-muted: #64748b;
      --sgb-navy: #002D62;
      --sgb-blue: #004899;
      --sgb-orange: #EB6209;
      --sgb-blue-soft: rgba(0, 45, 98, 0.05);
      --color-green: #0a5c36;
      --color-green-bg: #e2f6ea;
      --color-green-border: #86efac;
      --color-yellow: #b45309;
      --color-yellow-bg: #fef3d6;
      --color-yellow-border: #fde68a;
      --color-red: #b91c1c;
      --color-red-bg: #fee2e2;
      --color-red-border: #fecaca;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: 'Calibri', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    }}
    body {{
      background-color: var(--bg-primary);
      color: var(--text-primary);
      line-height: 1.55;
      padding-bottom: 48px;
    }}
    .sgb-header {{
      width: 100%;
      height: 76px;
      background: #ffffff;
      display: flex;
      align-items: center;
      padding: 0 40px;
      justify-content: space-between;
    }}
    .sgb-brand {{
      display: flex;
      align-items: center;
      gap: 15px;
    }}
    .sgb-brand-sub {{
      font-size: 14px;
      font-weight: 600;
      color: var(--sgb-orange);
    }}
    .sgb-header-right {{
      display: flex;
      align-items: center;
      gap: 24px;
      font-weight: 700;
      font-size: 13px;
      color: var(--sgb-blue);
      text-transform: uppercase;
    }}
    .sgb-header-right .dept {{
      color: var(--sgb-orange);
    }}
    .container {{
      max-width: 1180px;
      margin: 28px auto 0;
      padding: 0 24px;
      display: flex;
      flex-direction: column;
      gap: 22px;
    }}
    .result-glow-card {{
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 24px 28px;
      display: flex;
      gap: 22px;
      align-items: center;
      background: var(--bg-card);
    }}
    .result-glow-card.gruen {{
      background: linear-gradient(135deg, rgba(15, 118, 110, 0.08) 0%, #ffffff 100%);
      border-color: rgba(15, 118, 110, 0.3);
      box-shadow: 0 4px 20px var(--color-green-bg);
    }}
    .result-glow-card.gelb {{
      background: linear-gradient(135deg, rgba(180, 83, 9, 0.08) 0%, #ffffff 100%);
      border-color: rgba(180, 83, 9, 0.3);
      box-shadow: 0 4px 20px var(--color-yellow-bg);
    }}
    .result-glow-card.rot {{
      background: linear-gradient(135deg, rgba(190, 18, 60, 0.08) 0%, #ffffff 100%);
      border-color: rgba(190, 18, 60, 0.3);
      box-shadow: 0 4px 20px var(--color-red-bg);
    }}
    .ampel-visual {{
      width: 54px;
      height: 54px;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 24px;
      font-weight: 800;
      color: #ffffff;
      flex-shrink: 0;
    }}
    .ampel-visual.gruen {{ background: var(--color-green); box-shadow: 0 0 18px rgba(15, 118, 110, 0.45); }}
    .ampel-visual.gelb {{ background: var(--color-yellow); box-shadow: 0 0 18px rgba(180, 83, 9, 0.45); }}
    .ampel-visual.rot {{ background: var(--color-red); box-shadow: 0 0 18px rgba(190, 18, 60, 0.45); }}
    .summary-body {{ flex-grow: 1; }}
    .summary-eyebrow {{
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.8px;
      margin-bottom: 4px;
    }}
    .summary-eyebrow.gruen {{ color: var(--color-green); }}
    .summary-eyebrow.gelb {{ color: var(--color-yellow); }}
    .summary-eyebrow.rot {{ color: var(--color-red); }}
    .summary-headline {{
      font-size: 20px;
      font-weight: 800;
      color: var(--text-primary);
      margin-bottom: 4px;
    }}
    .summary-subline {{
      font-size: 14px;
      color: var(--text-secondary);
    }}
    .kpi-strip {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 14px;
    }}
    .kpi-card {{
      background: var(--bg-card);
      border: 1px solid var(--border-color);
      border-top: 3px solid var(--sgb-blue);
      border-radius: 10px;
      padding: 14px 18px;
    }}
    .kpi-label {{
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.6px;
      color: var(--text-muted);
    }}
    .kpi-value {{
      font-size: 18px;
      font-weight: 800;
      color: var(--sgb-blue);
      margin-top: 4px;
      word-break: break-word;
    }}
    .result-card {{
      background: var(--bg-card);
      border: 1px solid var(--border-color);
      border-radius: 10px;
      padding: 22px 24px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03);
    }}
    .result-card-title {{
      font-size: 16px;
      font-weight: 700;
      color: var(--sgb-blue);
      border-bottom: 2px solid var(--border-color);
      padding-bottom: 10px;
      margin-bottom: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .meta-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px 24px;
      font-size: 14px;
    }}
    .meta-item strong {{
      color: var(--text-primary);
      display: block;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      color: var(--text-muted);
      margin-bottom: 2px;
    }}
    code {{
      background: #f1f5f9;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: Consolas, monospace;
      font-size: 12.5px;
      color: var(--sgb-blue);
    }}
    .sgb-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13.5px;
    }}
    .sgb-table thead th {{
      background-color: var(--sgb-navy);
      color: #ffffff;
      text-align: left;
      padding: 10px 12px;
      font-weight: 700;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
    }}
    .sgb-table tbody td {{
      padding: 10px 12px;
      border-bottom: 1px solid var(--border-color);
      vertical-align: top;
    }}
    .sgb-table tbody tr.row-rot {{
      background-color: #fff5f5;
    }}
    .sgb-table tbody tr.row-gelb {{
      background-color: #fffdf5;
    }}
    .status-pill {{
      display: inline-block;
      font-size: 11px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: 20px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      white-space: nowrap;
    }}
    .status-pill.gruen {{
      background: var(--color-green-bg);
      color: var(--color-green);
      border: 1px solid var(--color-green-border);
    }}
    .status-pill.gelb {{
      background: var(--color-yellow-bg);
      color: var(--color-yellow);
      border: 1px solid var(--color-yellow-border);
    }}
    .status-pill.rot {{
      background: var(--color-red-bg);
      color: var(--color-red);
      border: 1px solid var(--color-red-border);
    }}
    .cat-badge {{
      display: inline-block;
      font-size: 11px;
      font-weight: 600;
      background: var(--sgb-blue-soft);
      color: var(--sgb-blue);
      padding: 2px 8px;
      border-radius: 4px;
      font-family: Consolas, monospace;
    }}
    .ok-badge {{
      color: var(--color-green);
      font-weight: 600;
    }}
    .muted {{
      color: var(--text-muted);
      font-style: italic;
    }}
    .empfehlung-text {{
      font-size: 14px;
      line-height: 1.6;
      color: var(--text-primary);
      background: var(--sgb-blue-soft);
      border-left: 4px solid var(--sgb-blue);
      padding: 14px 18px;
      border-radius: 0 8px 8px 0;
    }}
    .empfehlung-text.gruen {{
      background: var(--color-green-bg);
      border-left-color: var(--color-green);
    }}
    .action-list {{
      padding-left: 20px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      font-size: 14px;
    }}
    .sgb-footer {{
      max-width: 1180px;
      margin: 24px auto 0;
      padding: 14px 24px 0;
      border-top: 1px solid var(--border-color);
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      color: var(--text-muted);
    }}
  </style>
</head>
<body>
  <!-- SGB-SMIT GLOBAL HEADER -->
  <header class="sgb-header">
    <div class="sgb-brand">
      <img src="{logo_data_uri()}" alt="SGB-SMIT" style="height: 45px; width: auto; display: block;">
      <div>
        <div class="sgb-brand-sub">Standort Neumark (DT)</div>
      </div>
    </div>
    <div class="sgb-header-right">
      <span style="color: #002D62;">SGB-SMIT</span>
      <span class="dept">Vertrieb / Auftragsbestätigungs-Prüfbericht</span>
    </div>
  </header>
  <svg viewBox="0 0 2000 15" preserveAspectRatio="none" style="width: 100%; height: 15px; display: block; background: #ffffff;">
    <line x1="0" y1="8" x2="1300" y2="8" stroke="#002D62" stroke-width="4" />
    <line x1="1300" y1="0" x2="1300" y2="16" stroke="#EB6209" stroke-width="4" stroke-linecap="round" />
    <path d="M 1300,8 L 1900,8 Q 2000,8 2000,0" fill="none" stroke="#EB6209" stroke-width="4" />
  </svg>

  <main class="container">
    <!-- TRAFFIC LIGHT EXECUTIVE BANNER -->
    <section class="result-glow-card {status_meta['css_class']}">
      <div class="ampel-visual {status_meta['css_class']}">{status_meta['icon']}</div>
      <div class="summary-body">
        <div class="summary-eyebrow {status_meta['css_class']}">{status_meta['pill_label']}</div>
        <div class="summary-headline">Prüfbericht Auftragsbestätigung — SAP-Auftrag {sap_id}</div>
        <div class="summary-subline">{status_meta['subline']}</div>
      </div>
    </section>

    <!-- KPI STRIP -->
    <section class="kpi-strip">
      <div class="kpi-card">
        <div class="kpi-label">Kunde</div>
        <div class="kpi-value">{customer}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Kunden-Bestellnummer</div>
        <div class="kpi-value">{po_num}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Geprüfte Kriterien</div>
        <div class="kpi-value">{total_findings} ({green_count} 🟢 / {yellow_count} 🟡 / {red_count} 🔴)</div>
      </div>
      <div class="kpi-card" style="border-top-color: var(--sgb-orange);">
        <div class="kpi-label">Prüfzeitpunkt</div>
        <div class="kpi-value" style="font-size: 15px;">{timestamp_de}</div>
      </div>
    </section>

    <!-- 1. DOCUMENT HIERARCHY & HYGIENE -->
    <section class="result-card">
      <div class="result-card-title">
        <span>1. Dokumentenhierarchie, Geprüfte Quellen &amp; Ordner-Hygiene</span>
      </div>
      <div class="meta-grid">
        <div class="meta-item">
          <strong>Aktive Kundenbestellung (Soll-Basis)</strong>
          <code>{po_src}</code>
        </div>
        <div class="meta-item">
          <strong>Aktive SGB-Auftragsbestätigung (Ist-Stand)</strong>
          <code>{ab_src}</code>
        </div>
        <div class="meta-item">
          <strong>Ersetzte Vorversionen (Precedence)</strong>
          {superseded_html}
        </div>
        <div class="meta-item">
          <strong>Stornierte Positionen (STORNO — 0,00 EUR)</strong>
          {storno_html}
        </div>
        <div class="meta-item">
          <strong>Quarantäne / Fremdbelege (Contamination Guard)</strong>
          {quarantine_html}
        </div>
        <div class="meta-item">
          <strong>Dokumenten-Lesbarkeit &amp; OCR/Vision-Status</strong>
          {vision_html}
        </div>
      </div>
    </section>

    <!-- 2. DETAILED FINDINGS TABLE -->
    <section class="result-card">
      <div class="result-card-title">
        <span>2. Kaufmännischer &amp; Technischer Detailabgleich (Bestellung vs. Auftragsbestätigung)</span>
      </div>
      <table class="sgb-table">
        <thead>
          <tr>
            <th style="width: 18%;">Prüfpunkt / Position</th>
            <th style="width: 20%;">Kundenbestellung (PO)</th>
            <th style="width: 20%;">Auftragsbestätigung (AB)</th>
            <th style="width: 14%;">Kategorie</th>
            <th style="width: 10%;">Status</th>
            <th style="width: 18%;">Bewertung &amp; Erläuterung</th>
          </tr>
        </thead>
        <tbody>
          {table_body_html}
        </tbody>
      </table>
    </section>

    <!-- 3. ACTION ITEMS / HITL -->
    <section class="result-card">
      <div class="result-card-title">
        <span>3. Empfohlene Maßnahmen &amp; Freigabe-Entscheidung (Human-in-the-Loop)</span>
      </div>
      {actions_html}
    </section>
  </main>

  <footer class="sgb-footer">
    <span>SGB-SMIT Group · Sächsisch-Bayerische Starkstrom-Gerätebau GmbH (Neumark) · Interner Prüfbericht (vertraulich)</span>
    <span>SAP-Auftrag {sap_id} · Generiert durch sgb_order_confirmation_agent</span>
  </footer>
</body>
</html>"""
