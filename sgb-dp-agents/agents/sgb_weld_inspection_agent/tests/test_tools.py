"""Tools: evaluate_findings, PDF with embedded photo, OneDrive staging (mocked), upload callback."""

from __future__ import annotations

import asyncio
import io
import re
from types import SimpleNamespace

import pytest
from google.genai import types
from PIL import Image

from sgb_weld_inspection_agent.tools import images as images_mod
from sgb_weld_inspection_agent.tools import inspection as insp
from sgb_weld_inspection_agent.tools.pdf import build_pdf, fit_under, shrink_image


def _jpeg(size=(1200, 900), color=(120, 40, 200)) -> bytes:
    buf = io.BytesIO()
    Image.effect_noise(size, 80).convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


class FakeCtx:
    """Minimal ToolContext/CallbackContext: state dict + in-memory artifacts."""

    def __init__(self, state=None):
        self.state = dict(state or {})
        self.artifacts: dict[str, types.Part] = {}
        self.session = SimpleNamespace(id="s1")

    async def save_artifact(self, name, part):
        self.artifacts[name] = part
        return 0

    async def load_artifact(self, name):
        return self.artifacts.get(name)


def run(coro):
    return asyncio.run(coro)


def _photo(**kw):
    base = {"image_id": "weld_img_1", "file_label": "U1.JPG", "surface": "painted", "openings": [],
            "quality_blocks_check": False, "features": [], "intro": "Geprüft wurde eine Ecke.", "fazit": "Siehe Befund."}
    base.update(kw)
    return base


def _pdf_images(pdf: bytes) -> list[tuple[int, int]]:
    """(width, height) of every image XObject in the PDF."""
    out = []
    for m in re.finditer(rb"<<[^>]*?/Subtype /Image[^>]*?>>", pdf, re.S):
        d = m.group(0)
        w, h = re.search(rb"/Width (\d+)", d), re.search(rb"/Height (\d+)", d)
        if w and h:
            out.append((int(w.group(1)), int(h.group(1))))
    return out


def test_u1_painted_hole_is_not_acceptable_with_coating_title():
    ctx = FakeCtx({"weld_images": {"weld_img_1": {"name": "U1.JPG", "sha1": "x", "mime": "image/jpeg"}}})
    res = insp.evaluate_findings([_photo(openings=[{"kind": "hole", "location": "Mitte der Ecke", "size": "ca. 5 mm"}])], tool_context=ctx)
    r = res["results"][0]
    assert r["verdict_key"] == "not_acceptable" and r["email_needed"]
    assert r["title"].startswith("Bewertung der Oberflächenbeschichtung")
    assert r["rows"][0]["rating"] == "Nicht zulässig"
    assert r["intro"].endswith("Prüfbild: U1.JPG.")


def test_u5_painted_gap_is_not_acceptable():
    res = insp.evaluate_findings([_photo(file_label="U5.JPG", openings=[{"kind": "gap", "location": "Nahtkante", "size": "durchgehend"}])])
    assert res["results"][0]["verdict_key"] == "not_acceptable"


def test_clean_photo_acceptable_has_no_iso_and_keeps_hint():
    res = insp.evaluate_findings([_photo(surface="bare", improvement_hint="Spritzer entfernen.")])
    r = res["results"][0]
    assert r["verdict_key"] == "acceptable" and r["iso_lines"] == [] and not r["email_needed"]
    assert r["improvement_hint"] == "Spritzer entfernen."


def test_hint_dropped_when_not_acceptable():
    res = insp.evaluate_findings([_photo(openings=[{"kind": "crack"}], improvement_hint="lob")])
    assert res["results"][0]["improvement_hint"] == ""


def test_blurry_photo_is_human_review_with_reason():
    res = insp.evaluate_findings([_photo(quality_blocks_check=True, quality_reason="Naht links unscharf")])
    r = res["results"][0]
    assert r["verdict_key"] == "human_review"
    assert r["rows"][-1]["rating"] == "Nicht beurteilbar" and "unscharf" in r["rows"][-1]["einordnung"]


def test_material_number_from_datasheet_in_every_result():
    res = insp.evaluate_findings([_photo(), _photo(image_id="weld_img_2", file_label="U2.JPG")],
                                 datasheet_values=[{"label": "Material-Nr.", "value": "4711-XY"}])
    assert res["material_number"] == "4711-XY"
    assert {r["material_number"] for r in res["results"]} == {"4711-XY"}


def test_unknown_image_id_is_rejected():
    ctx = FakeCtx({"weld_images": {"weld_img_1": {"name": "a", "sha1": "x", "mime": "image/jpeg"}}})
    assert insp.evaluate_findings([_photo(image_id="nope")], tool_context=ctx)["status"] == "ERROR"


def test_pdf_embeds_the_uploaded_photo_and_pdf_tool_saves_artifact():
    photo = _jpeg()
    ctx = FakeCtx({"weld_images": {"weld_img_1": {"name": "U1.JPG", "sha1": "x", "mime": "image/jpeg"}}})
    ctx.artifacts["weld_img_1"] = types.Part.from_bytes(data=photo, mime_type="image/jpeg")
    insp.evaluate_findings([_photo(openings=[{"kind": "hole"}])], tool_context=ctx)
    res = run(insp.build_inspection_pdf(ctx))
    assert res["status"] == "OK" and res["images_embedded"] == 1
    pdf = ctx.artifacts[insp.PDF_ARTIFACT].inline_data.data
    assert pdf.startswith(b"%PDF") and _pdf_images(pdf), "no image XObject in the PDF"
    assert re.fullmatch(r"Pruefbericht_Schweissnaht_U1_\d{8}-\d{6}\.pdf", res["file_name"])


def test_batch_pdf_is_one_file_with_all_photos():
    ctx = FakeCtx()
    for i in (1, 2):
        ctx.artifacts[f"weld_img_{i}"] = types.Part.from_bytes(data=_jpeg((800 + i, 600)), mime_type="image/jpeg")
    insp.evaluate_findings([_photo(image_id="weld_img_1", file_label="a.jpg"), _photo(image_id="weld_img_2", file_label="b.jpg")], tool_context=ctx)
    res = run(insp.build_inspection_pdf(ctx))
    assert res["images_embedded"] == 2 and "Batch" in res["file_name"]
    assert len(_pdf_images(ctx.artifacts[insp.PDF_ARTIFACT].inline_data.data)) == 2


def test_pdf_fails_loudly_when_photo_is_missing():
    ctx = FakeCtx()
    insp.evaluate_findings([_photo()], tool_context=ctx)
    assert run(insp.build_inspection_pdf(ctx))["status"] == "ERROR"


def test_build_pdf_strips_emoji_without_crashing():
    rep = {"title": "T ✅", "verdict_key": "acceptable", "verdict_text": "✅ Akzeptabel", "material_number": "—", "intro": "ä ö ü ß",
           "rows": [{"feature": "x", "einordnung": "y", "rating": "Zulässig"}], "fazit": "ok", "improvement_hint": "", "iso_lines": []}
    assert build_pdf([rep], date="16.11.2026", batch=False).startswith(b"%PDF")


def test_fit_under_shrinks_large_photo_below_limit():
    big = _jpeg((3000, 3000))
    assert len(big) > 1_000_000
    small = fit_under(big, 1_000_000, [2400, 1800, 1400, 1000, 700])
    assert len(small) <= 1_000_000 and Image.open(io.BytesIO(small)).size[0] <= 2400
    assert fit_under(b"abc", 10, [100]) == b"abc"


def _staged_ctx():
    ctx = FakeCtx({"weld_images": {"weld_img_1": {"name": "U1.JPG", "sha1": "x", "mime": "image/jpeg"}}})
    ctx.artifacts["weld_img_1"] = types.Part.from_bytes(data=_jpeg(), mime_type="image/jpeg")
    insp.evaluate_findings([_photo(openings=[{"kind": "hole"}])], tool_context=ctx)
    run(insp.build_inspection_pdf(ctx))
    return ctx


def test_onedrive_saves_pdf_and_photo_as_user(monkeypatch):
    calls = []
    monkeypatch.setattr(insp, "_resolve_ge_token", lambda c: "user-token")
    monkeypatch.setattr(insp, "_upload", lambda tok, folder, name, data: calls.append((tok, folder, name, len(data))) or {"web_url": f"https://od/{name}"})
    res = run(insp.save_to_onedrive(_staged_ctx()))
    assert res["status"] == "SAVED" and res["folder"] == "/Welding_Evaluation_Reports"
    assert [c[2].rsplit(".", 1)[1] for c in calls] == ["pdf", "jpg"]
    assert all(c[0] == "user-token" and c[1] == "Welding_Evaluation_Reports" and c[3] <= 1_000_000 for c in calls)
    assert res["saved"][0]["web_url"].startswith("https://od/")


def test_onedrive_without_token_does_not_claim_saved(monkeypatch):
    monkeypatch.setattr(insp, "_resolve_ge_token", lambda c: None)
    assert run(insp.save_to_onedrive(_staged_ctx()))["status"] == "AUTH_REQUIRED"


def test_onedrive_failure_is_reported(monkeypatch):
    monkeypatch.setattr(insp, "_resolve_ge_token", lambda c: "t")

    def boom(*a):
        raise RuntimeError("itemNotFound")

    monkeypatch.setattr(insp, "_upload", boom)
    res = run(insp.save_to_onedrive(_staged_ctx()))
    assert res["status"] == "ERROR" and res["saved"] == [] and "itemNotFound" in res["failed"][0]["error"]


def test_onedrive_needs_pdf_first():
    assert run(insp.save_to_onedrive(FakeCtx()))["status"] == "ERROR"


def test_callback_stores_new_image_once_and_names_it():
    ctx = FakeCtx()
    data = _jpeg()
    part = types.Part(inline_data=types.Blob(data=data, mime_type="image/jpeg", display_name="U1.JPG"))
    req = SimpleNamespace(contents=[types.Content(role="user", parts=[types.Part(text="prüfe"), part])])
    run(images_mod.store_uploaded_images(ctx, req))
    run(images_mod.store_uploaded_images(ctx, req))  # same photo again on the next model call
    assert list(ctx.state["weld_images"]) == ["weld_img_1"] and ctx.state["weld_images"]["weld_img_1"]["name"] == "U1.JPG"
    assert ctx.artifacts["weld_img_1"].inline_data.data == data
    texts = [p.text for p in req.contents[0].parts if p.text]
    assert any("image_id=weld_img_1" in t for t in texts)


def test_callback_ignores_non_images():
    ctx = FakeCtx()
    pdf = types.Part(inline_data=types.Blob(data=b"%PDF", mime_type="application/pdf"))
    run(images_mod.store_uploaded_images(ctx, SimpleNamespace(contents=[types.Content(role="user", parts=[pdf])])))
    assert "weld_images" not in ctx.state and not ctx.artifacts


def test_pdf_over_limit_is_never_passed_through_the_image_resizer(monkeypatch):
    ctx = _staged_ctx()
    big_pdf = b"%PDF" + b"0" * 1_200_000
    ctx.artifacts[insp.PDF_ARTIFACT] = types.Part.from_bytes(data=big_pdf, mime_type="application/pdf")
    monkeypatch.setattr(insp, "_resolve_ge_token", lambda c: "t")
    uploaded = []
    monkeypatch.setattr(insp, "_upload", lambda tok, folder, name, data: uploaded.append(name) or {})
    res = run(insp.save_to_onedrive(ctx))
    assert res["status"] == "PARTIAL"
    assert "over the OneDrive upload limit" in res["failed"][0]["error"] and "UnidentifiedImage" not in res["failed"][0]["error"]
    assert uploaded and uploaded[0].endswith(".jpg")


def test_many_photos_shrink_until_pdf_fits_the_upload_limit():
    ctx = FakeCtx()
    photos = []
    for i in range(1, 7):
        ctx.artifacts[f"weld_img_{i}"] = types.Part.from_bytes(data=_jpeg((2600, 2000)), mime_type="image/jpeg")
        photos.append(_photo(image_id=f"weld_img_{i}", file_label=f"p{i}.jpg"))
    insp.evaluate_findings(photos, tool_context=ctx)
    res = run(insp.build_inspection_pdf(ctx))
    assert res["status"] == "OK" and res["bytes"] <= 1_000_000
    assert len(_pdf_images(ctx.artifacts[insp.PDF_ARTIFACT].inline_data.data)) == 6


def test_local_tool_carries_the_deployed_name():
    from sgb_weld_inspection_agent.agent import save_to_onedrive_local

    assert save_to_onedrive_local.__name__ == "save_to_onedrive"


def test_deployed_onedrive_tool_receives_tool_context():
    """Regression: the shared GE wrapper calls func(**args) only, so save_to_onedrive crashed live with
    "missing 1 required positional argument: 'tool_context'". The deployed wrapper must hand the context over."""
    from sgb_weld_inspection_agent.tools.authorized import StatefulUserAuthorizedTool

    seen = []

    async def probe(tool_context):
        seen.append(tool_context)
        return {"status": "OK"}

    ctx = FakeCtx(state={"google_oauth": {"access_token": "opaque-user-token"}})
    res = run(StatefulUserAuthorizedTool(func=probe).run_async(args={}, tool_context=ctx))
    assert res == {"status": "OK"} and seen == [ctx]


def test_deployed_tool_list_uses_the_context_passing_wrapper():
    """agent.py must not wire save_to_onedrive into the plain shared wrapper again."""
    from pathlib import Path

    import sgb_weld_inspection_agent.agent as agent_mod

    src = Path(agent_mod.__file__).read_text(encoding="utf-8")
    assert "StatefulUserAuthorizedTool(func=save_to_onedrive)" in src
    assert "GeminiEnterpriseUserAuthorizedTool(func=save_to_onedrive)" not in src


def test_empty_image_id_resolves_to_the_only_stored_photo():
    ctx = FakeCtx({"weld_images": {"weld_img_1": {"name": "U1.JPG", "sha1": "x", "mime": "image/jpeg"}}})
    res = insp.evaluate_findings([_photo(image_id="")], tool_context=ctx)
    assert res["status"] == "OK" and res["results"][0]["image_id"] == "weld_img_1"


def test_empty_image_id_with_several_photos_is_matched_by_file_name_only():
    reg = {"weld_img_1": {"name": "U1.JPG", "sha1": "a", "mime": "image/jpeg"},
           "weld_img_2": {"name": "U5.jpeg", "sha1": "b", "mime": "image/jpeg"}}
    ok = insp.evaluate_findings([_photo(image_id="", file_label="U5.jpeg")], tool_context=FakeCtx({"weld_images": reg}))
    assert ok["results"][0]["image_id"] == "weld_img_2"
    # no matching file name: refuse instead of guessing
    bad = insp.evaluate_findings([_photo(image_id="", file_label="other.jpg")], tool_context=FakeCtx({"weld_images": reg}))
    assert bad["status"] == "ERROR"


def test_prompt_keeps_defects_out_of_features_and_covers_the_mirror():
    from pathlib import Path

    text = (Path(insp.__file__).parents[1] / "instructions" / "agent.md").read_text(encoding="utf-8")
    assert "Jeder Fehler gehört in `openings`, nie in `features`" in text
    assert "Inspektionsspiegel" in text and "Spiegelbild" in text
    assert "kein Gedächtnis" in text and "preload_memory" not in text
    assert "Nicht als Öffnung melden" in text and "Handschriftliche Markierungen" in text
