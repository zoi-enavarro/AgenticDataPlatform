# Zoi brand guide (docx)

## Colors (hex) — never use outside this palette

| Name | Hex | When to use |
|------|-----|-------------|
| `PRIMARY` dark blue | `#0A324E` | Body text, headings, table header fills, dark code box fill |
| `SECONDARY` turquoise | `#00A4B3` | Subtitles, H3, bullet markers, links, takeaway borders |
| `BRIGHT` bright turquoise | `#26B2BE` | Title-page accent words, text highlight shading |
| `DARK_ACCENT` | `#004772` | Notes-box borders, code-box borders, layer box borders |
| `LIME` lime green | `#C7D42E` | Footer separator line only — never anywhere else |
| `WHITE` | `#FFFFFF` | Text on dark fills |

Links must be turquoise `#00A4B3` and underlined — never default Word blue.

Constants in `scripts/zoi_docx.py`: `PRIMARY`, `SECONDARY`, `BRIGHT`, `DARK_ACCENT`, `LIME`, `WHITE`.

## Fonts

| Element | Font | Size |
|---------|------|------|
| Title | Montserrat ExtraBold | 30pt |
| H1 | Montserrat ExtraBold | 20pt |
| H2 | Montserrat ExtraBold | 14pt |
| H3 | Montserrat (regular) | 12pt — turquoise `#00A4B3` |
| H4 | Montserrat ExtraBold | 11pt |
| Body | Montserrat | 11pt |
| Table header | Montserrat ExtraBold | 10–11pt (white) |
| Table body | Montserrat | 10–11pt |

`"Montserrat ExtraBold"` is a distinct family — set `run.font.name = "Montserrat ExtraBold"`, not `run.bold = True`.

## Headings

**ALL H1/H2/H4 are ALL-CAPS.** H3 is title case (subtitle form, turquoise).

- **H1** — 20pt `#0A324E`
- **H2** — 14pt `#0A324E`
- **H3** — 12pt `#00A4B3` (title case)
- **H4** — 11pt `#0A324E`

Use `add_heading(doc, text, level=1..4)` — levels 1, 2, 4 are uppercased automatically.

## Bullets and numbered lists

- Bullets: `add_bullet(doc, text, bold_prefix="Label")` → `■  Label: text` (teal square `#00A4B3`)
- Never use `doc.add_paragraph(style='List Bullet')` or manual `•` characters
- Numbered: `add_numbered_item(doc, number, text)` — never fake with `add_bullet(..., bold_prefix="1.")`

## Page setup (A4)

Template margins are pre-set. If setting explicitly: Top 1984, Bottom 567, Left 1843, Right 1278 DXA. Page: 11906 × 16838 DXA.
