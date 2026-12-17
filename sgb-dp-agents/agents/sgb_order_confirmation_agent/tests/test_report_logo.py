"""The report header carries the bundled SGB-SMIT logo in the PDF and the HTML artifact."""

from __future__ import annotations

import io

from pypdf import PdfReader

from sgb_order_confirmation_agent.assets import LOGO_PNG, logo_data_uri
from sgb_order_confirmation_agent.rules.models import ReconciliationReport
from sgb_order_confirmation_agent.rules.report_renderer import format_pruefbericht_html
from sgb_order_confirmation_agent.tools.report_pdf import markdown_to_pdf_bytes


def test_logo_is_bundled_inside_the_package() -> None:
    assert LOGO_PNG.is_file()
    assert LOGO_PNG.read_bytes().startswith(b"\x89PNG")
    assert LOGO_PNG.parent.parent.name == "sgb_order_confirmation_agent"


def test_pdf_header_draws_the_logo_on_every_page() -> None:
    markdown = "# Prüfbericht\n\n" + "\n\n".join(f"Absatz {i}" for i in range(200))
    reader = PdfReader(io.BytesIO(markdown_to_pdf_bytes(markdown, title="Prüfbericht")))
    assert len(reader.pages) > 1
    for page in reader.pages:
        images = page.images
        assert len(images) == 1
        assert images[0].image.size == (255, 66)


def test_html_header_embeds_the_logo() -> None:
    html = format_pruefbericht_html(ReconciliationReport(sap_order_id="212076223", overall_status="RED"))
    assert logo_data_uri() in html
    assert "viewBox=\"0 0 100 100\"" not in html
