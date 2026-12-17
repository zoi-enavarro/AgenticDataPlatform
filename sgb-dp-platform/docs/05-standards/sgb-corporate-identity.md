---
type: Standard
title: SGB-SMIT Corporate Identity Colors for Diagrams and Visual Assets
description: Mandatory color palette for all diagrams, images, and visual deliverables of the SGB Agentic Data and AI Platform.
resource: https://www.sgb-smit.com
status: draft
generated:
  by: nithinkumara.narayanaswamyteekaramanaa
  at: 2026-11-02T10:00:00Z
sources:
  - id: sgb-web-css
    resource: https://www.sgb-smit.com
    title: sgb-smit.com stylesheet, CSS custom properties on :root (read 2026-11-02)
tags:
  - standards
  - corporate-identity
  - diagrams
---

# SGB-SMIT Corporate Identity Colors

All diagrams, images, and visual deliverables of the platform use the SGB-SMIT corporate identity colors below. No other palettes are used. The values are the CSS custom properties of the official [SGB-SMIT website](https://www.sgb-smit.com) (`:root` stylesheet, read 2026-11-02).

## Palette

| Name (CSS variable) | Hex | Use |
| :--- | :--- | :--- |
| Blue (`--blau`) | `#004899` | Primary color: main headers, primary elements |
| Dark blue (`--governance-dunkel`) | `#00316C` | Title bands, arrows, headings |
| Teal (`--environment`) | `#007695` | Secondary elements |
| Dark teal (`--environment-dunkel`) | `#004558` | Tertiary elements |
| Orange (`--orange`) | `#EB6209` | Accent only: highlights, call-outs; use sparingly |
| Dark grey (`--dunkelgrau`) | `#555555` | Body text and secondary text |
| Mid grey (`--mittelgrau`) | `#888888` | Muted text, inactive elements |
| Grey background (`--graubg`) | `#E9E9E9` | Borders and dividers |
| Light grey (`--hellgrau`) | `#F6F6F6` | Box and panel backgrounds |
| White | `#FFFFFF` | Page background, text on dark colors |

## Rules for diagrams

- Prefer inline Mermaid diagrams (` ```mermaid `) styled with `classDef` using the SGB-SMIT corporate identity hex palette above so diagrams render directly in Markdown previews.
- When a static image asset is needed, author the diagram as SVG and commit a PNG rendering next to it (2x scale) in an `assets/` folder beside the concept that uses it.
- Use a sans-serif font (Helvetica Neue, Helvetica, Arial). No emojis or icons.
