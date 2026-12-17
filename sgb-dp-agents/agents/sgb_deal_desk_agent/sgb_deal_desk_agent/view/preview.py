"""Local preview: draws the A2UI messages in a plain web page, because `adk web` only shows text.

This is a developer aid, not the product. It understands the components the view uses (basic layout, DataTable, VegaChart, MaterialExpansionPanel), so it shows
what the view contains and how it is laid out, not how Gemini Enterprise will style it.

Run with a real workbook:
    SGB_RFQ_FILE=path/to/Cores_Overview_Prices.xlsx uv run python -m sgb_deal_desk_agent.view.preview out_dir
then serve the folder (for example `python -m http.server` inside it) and open preview.html.
"""

from __future__ import annotations

import json
from pathlib import Path

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Deal Desk preview</title>
<script src="https://cdn.jsdelivr.net/npm/vega@5.30.0"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-lite@5.21.0"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-embed@6.26.0"></script>
<style>
 :root { --ink:#1f2328; --muted:#59636e; --line:#d1d9e0; --bg:#ffffff; --card:#f6f8fa; --accent:#0969da; }
 @media (prefers-color-scheme: dark) { :root { --ink:#e6edf3; --muted:#9198a1; --line:#3d444d; --bg:#0d1117; --card:#151b23; --accent:#4493f8; } }
 body { margin:0; padding:16px; background:var(--bg); color:var(--ink); font:14px/1.45 system-ui, sans-serif; }
 main { max-width:960px; margin:0 auto; }
 [hidden] { display:none !important; }
 .col { display:flex; flex-direction:column; gap:10px; } .row { display:flex; flex-wrap:wrap; gap:6px 18px; align-items:baseline; }
 .row > * { min-width:90px; } .card { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px; }
 h1,h2,h3,h4,h5 { margin:6px 0 2px; } h1 { font-size:22px; } h3 { font-size:16px; } h5 { font-size:13px; color:var(--muted); }
 p { margin:0; } .caption { color:var(--muted); font-size:12px; } img { max-width:100%; height:auto; border-radius:6px; background:#fff; }
 hr { border:0; border-top:1px solid var(--line); width:100%; }
 .tabs { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:12px; border-bottom:1px solid var(--line); padding-bottom:8px; }
 .tabs button { border:1px solid var(--line); background:var(--card); color:var(--ink); border-radius:6px; padding:6px 12px; cursor:pointer; font:inherit; }
 .tabs button[aria-selected=true] { border-color:var(--accent); color:var(--accent); font-weight:600; }
 .note { color:var(--muted); font-size:12px; margin-top:20px; }
 table { border-collapse:collapse; width:100%; font-size:13px; } caption { text-align:left; font-weight:600; padding:4px 0; }
 th, td { padding:6px 8px; border-bottom:1px solid var(--line); } th { color:var(--muted); font-weight:600; }
 .sub { display:block; color:var(--muted); font-size:12px; } details { border:1px solid var(--line); border-radius:8px; padding:8px 12px; }
 summary { cursor:pointer; font-weight:600; } ul { margin:2px 0 2px 18px; padding:0; } .vega { width:100%; }
</style></head>
<body><main><div id="root"></div>
<p class="note">Local preview of the A2UI messages (basic components, A2UI v0.9). Gemini Enterprise styles the same components its own way.</p></main>
<script>
const MESSAGES = __MESSAGES__;
const byId = {};
for (const m of MESSAGES) {
  if (m.updateComponents) for (const c of m.updateComponents.components) byId[c.id] = c;
}
const lit = v => (typeof v === 'string' ? v : '');
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
// The simple Markdown Gemini Enterprise renders in Text: **bold** and "- " bullet lines.
function md(s) {
  const out = []; let list = false;
  for (const line of esc(s).split('\\n')) {
    const item = line.match(/^- (.*)$/); const html = (item ? item[1] : line).replace(/\\*\\*(.+?)\\*\\*/g, '<b>$1</b>');
    if (item) { if (!list) { out.push('<ul>'); list = true; } out.push('<li>' + html + '</li>'); }
    else { if (list) { out.push('</ul>'); list = false; } if (html) out.push('<p>' + html + '</p>'); }
  }
  if (list) out.push('</ul>'); return out.join('');
}
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function render(id) {
  const b = byId[id], kind = b.component;
  if (kind === 'Text') {
    const hint = b.variant || 'body'; const tag = /^h[1-5]$/.test(hint) ? hint : 'div';
    const e = el(tag, hint === 'caption' ? 'caption' : ''); e.innerHTML = md(lit(b.text)); return e;
  }
  if (kind === 'DataTable') {
    const tb = el('table'); if (b.caption) tb.appendChild(el('caption', '', b.caption));
    const head = el('tr'); for (const c of b.columns) { const th = el('th', '', c.header); th.style.textAlign = c.align === 'end' ? 'right' : 'left'; head.appendChild(th); }
    tb.appendChild(head);
    for (const r of b.rows) { const tr = el('tr'); for (const c of b.columns) {
      const td = el('td', '', String(r[c.field] ?? '')); td.style.textAlign = c.align === 'end' ? 'right' : 'left';
      if (c.subtitleField && r[c.subtitleField]) td.appendChild(el('span', 'sub', r[c.subtitleField]));
      for (const a of (c.actions || [])) { const f = (a.action || {}).functionCall || {}; const link = el('a', '', ' ' + a.label);
        if (f.call === 'openUrl') { link.href = String(f.args.url).replace(/\\$row\\.(\\w+)/g, (_, k) => r[k] || ''); link.target = '_blank'; } td.appendChild(link); }
      tr.appendChild(td); } tb.appendChild(tr); }
    return tb;
  }
  if (kind === 'VegaChart') { const d = el('div', 'vega'); d._spec = b.spec; d.style.minHeight = (b.height || 290) + 'px'; return d; }
  if (kind === 'MaterialExpansionPanel') {
    const d = el('details'); const s = el('summary', '', lit(b.title) + (b.description ? ' · ' + b.description : '')); d.appendChild(s);
    if (b.expanded) d.open = true; for (const child of b.children) d.appendChild(render(child)); return d;
  }
  if (kind === 'Image') { const i = el('img'); i.src = lit(b.url); i.alt = ''; return i; }
  if (kind === 'Divider') return el('hr');
  if (kind === 'Button') { const a = el('a'); const f = (b.action || {}).functionCall || {}; if (f.call === 'openUrl') { a.href = f.args.url; a.target = '_blank'; a.rel = 'noopener'; } a.appendChild(render(b.child)); return a; }
  if (kind === 'Card') { const c = el('div', 'card'); c.appendChild(render(b.child)); return c; }
  if (kind === 'Column' || kind === 'Row') {
    const c = el('div', kind === 'Column' ? 'col' : 'row');
    for (const child of b.children) c.appendChild(render(child)); return c;
  }
  if (kind === 'Tabs') {
    const wrap = el('div'), bar = el('div', 'tabs'), panes = [];
    b.tabs.forEach((t, i) => {
      const btn = el('button', '', lit(t.title)); btn.setAttribute('role', 'tab'); bar.appendChild(btn);
      const pane = render(t.child); pane.hidden = i !== 0; panes.push(pane);
      btn.setAttribute('aria-selected', i === 0);
      btn.onclick = () => { panes.forEach((p, j) => p.hidden = j !== i); [...bar.children].forEach((x, j) => x.setAttribute('aria-selected', j === i)); drawCharts(); };
    });
    wrap.appendChild(bar); panes.forEach(p => wrap.appendChild(p)); return wrap;
  }
  return el('p', 'caption', '[unsupported component ' + kind + ']');
}
document.getElementById('root').appendChild(render('root'));
// Charts are drawn once they are visible, so a width of "container" is measured on a shown tab.
function drawCharts() { document.querySelectorAll('.vega:not(.done)').forEach(d => { if (d.offsetParent !== null) { d.classList.add('done'); vegaEmbed(d, d._spec, {actions:false}); } }); }
drawCharts();
</script></body></html>
"""


def write_preview(messages: list[dict], directory: str | Path) -> Path:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(messages).replace("</", "<\\/")
    page = out / "preview.html"
    page.write_text(_PAGE.replace("__MESSAGES__", payload), encoding="utf-8")
    (out / "a2ui_messages.json").write_text(json.dumps(messages, indent=2), encoding="utf-8")
    return page


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - developer entry point
    """Runs the real tools (live sources, no model) and writes the preview. Needs SGB_RFQ_FILE and network access."""
    import os
    import sys
    from types import SimpleNamespace

    from ..tools import negotiation_tool as nt

    args = argv if argv is not None else sys.argv[1:]
    directory = Path(args[0] if args else "preview_out")
    rfq_id = args[1] if len(args) > 1 else "DRY-SGB-DE"
    os.environ[nt.PREVIEW_ENV] = str(directory)
    ctx = SimpleNamespace(state={})
    for name, call in (
        ("analyze_rfq", lambda: nt.analyze_rfq(rfq_id, ctx)),
        ("analyze_price_drivers", lambda: nt.analyze_price_drivers(ctx)),
        ("calculate_cbam_scenario", lambda: nt.calculate_cbam_scenario(ctx)),
        ("build_negotiation_view", lambda: nt.build_negotiation_view(ctx)),
    ):
        out = call()
        failed = out.get("error") or {k: v["error"] for k, v in out.items() if isinstance(v, dict) and "error" in v}
        print(f"{name}: {'FAILED ' + str(failed) if failed else 'ok'}")
    print(f"Preview: {directory / 'preview.html'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
