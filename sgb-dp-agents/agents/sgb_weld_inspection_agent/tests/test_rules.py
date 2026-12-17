from datetime import datetime, timezone

import pytest

from sgb_weld_inspection_agent.rules import verdict as v


def test_hole_in_painted_part_is_not_acceptable():
    assert v.decide([{"kind": "hole"}], False) == "not_acceptable"


def test_gap_beats_poor_image_quality():
    assert v.decide([{"kind": "gap"}], True) == "not_acceptable"


@pytest.mark.parametrize("kind", ["hole", "gap", "crack", "burn_through"])
def test_every_blocking_kind_is_not_acceptable(kind):
    assert v.decide([{"kind": kind}], False) == "not_acceptable"


def test_no_opening_blurry_is_human_review():
    assert v.decide([], True) == "human_review"


def test_no_opening_sharp_is_acceptable():
    assert v.decide(None, False) == "acceptable"


def test_unknown_kind_rejected():
    with pytest.raises(ValueError):
        v.decide([{"kind": "porosity"}], False)


def test_title_by_surface():
    assert v.title("painted", "U1.JPG") == "Bewertung der Oberflächenbeschichtung (U1.JPG)"
    assert v.title("bare", "A1.jpeg") == "Bewertung der Schweißnahtqualität (A1.jpeg)"
    with pytest.raises(ValueError):
        v.title("shiny", "x")


def test_feature_rating_words():
    assert v.feature_rating("hole") == "Nicht zulässig"
    assert v.feature_rating(None) == "Zulässig"
    assert v.feature_rating(None, assessable=False) == "Nicht beurteilbar"


def test_iso_block_crack_and_burn_through_use_knowledge_numbers():
    text = " ".join(v.iso_block([{"kind": "crack"}, {"kind": "burn_through"}]))
    assert "100" in text and "510" in text and "nicht zulässig" in text


def test_iso_block_hole_has_no_number():
    text = " ".join(v.iso_block([{"kind": "hole"}]))
    assert "Nr." not in text and "keine passende Position" in text


def test_iso_block_dedupes_kinds():
    assert len(v.iso_block([{"kind": "gap"}, {"kind": "gap"}])) == 1


def test_material_number_from_label():
    got = v.material_number([{"label": "Material-Nr.", "value": "4711-XY"}])
    assert got == "4711-XY"


def test_werkstoffnummer_and_order_number_are_not_material_numbers():
    cands = [{"label": "Werkstoffnummer", "value": "1.4301"}, {"label": "Bestell-Nr.", "value": "B-9"}]
    assert v.material_number(cands) == "—"


def test_drawing_number_counts_when_no_material_field():
    assert v.material_number([{"label": "Zeich.-Nr.", "value": "VT800-Q5E1"}]) == "VT800-Q5E1"


def test_real_material_field_wins_over_drawing_number():
    cands = [{"label": "Zeich.-Nr.", "value": "VT800-Q5E1"}, {"label": "Material-Nr.", "value": "4711-XY"}]
    assert v.material_number(cands) == "4711-XY"


def test_material_number_falls_back_to_user_text_then_dash():
    assert v.material_number([], "9999") == "9999"
    assert v.material_number([], "") == "—"


def test_date_is_berlin():
    late_utc = datetime(2026, 11, 16, 23, 30, tzinfo=timezone.utc)
    assert v.today_berlin(late_utc) == "17.11.2026"


def test_pdf_name_single_and_batch_are_timestamped():
    now = datetime(2026, 11, 16, 12, 0, 5, tzinfo=timezone.utc)
    assert v.pdf_name(["U1.JPG"], now) == "Pruefbericht_Schweissnaht_U1_20261116-130005.pdf"
    assert v.pdf_name(["a.jpg", "b.jpg"], now) == "Pruefbericht_Schweissnaht_Batch_20261116-130005.pdf"


def test_pdf_name_sanitises():
    now = datetime(2026, 11, 16, 12, 0, 5, tzinfo=timezone.utc)
    assert "/" not in v.pdf_name(["../ev il.jpg"], now)


def test_drawing_number_label_spellings_all_match():
    for label in ("Zeichnungs-Nummer", "Zeichnungsnummer", "Zeichnungs-Nr.", "ZEICH.-NR", "Zeich Nr"):
        assert v.material_number([{"label": label, "value": "VT800-Q5E1"}]) == "VT800-Q5E1", label


def test_label_spelling_variants_do_not_turn_werkstoff_or_order_numbers_into_material_numbers():
    cands = [{"label": "Werkstoff-Nummer", "value": "1.4301"}, {"label": "Bestell Nr", "value": "PO-1"}]
    assert v.material_number(cands) == "—"

