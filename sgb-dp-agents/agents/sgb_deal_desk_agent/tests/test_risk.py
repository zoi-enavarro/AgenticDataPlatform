import pytest

from sgb_deal_desk_agent.rules import risk

CFG = {
    "min_items_medium": 2,
    "min_items_high": 4,
    "high_impact_topics": ["sanctions", "trade_tariff"],
    "topics": ["sanctions", "trade_tariff", "energy_cost"],
}


def item(topic="energy_cost", impact="raises_price"):
    return {"title": "t", "url": "https://x", "date": "2026-10-01", "topic": topic, "impact": impact}


def test_no_items_is_low():
    assert risk.risk_level([], CFG)["level"] == "low"


def test_items_without_impact_are_ignored():
    assert risk.risk_level([item(impact="none")] * 5, CFG)["level"] == "low"


def test_two_relevant_items_is_medium():
    assert risk.risk_level([item(), item()], CFG)["level"] == "medium"


def test_four_relevant_items_is_high():
    assert risk.risk_level([item()] * 4, CFG)["level"] == "high"


def test_one_high_impact_topic_is_high_on_its_own():
    assert risk.risk_level([item(topic="sanctions")], CFG)["level"] == "high"


def test_unknown_topic_is_ignored():
    assert risk.risk_level([item(topic="weather")] * 5, CFG)["level"] == "low"


def test_result_lists_counted_items():
    r = risk.risk_level([item(), item(impact="none")], CFG)
    assert r["relevant_items"] == 1 and len(r["items"]) == 1


def test_malformed_item_is_an_error():
    with pytest.raises(ValueError):
        risk.risk_level([{"title": "no topic"}], CFG)


def test_keep_grounded_keeps_only_links_from_the_search_results():
    good, bad = item(), dict(item(), url="https://www.pwc.ch")
    good["url"] = "https://vertexaisearch.example/redirect/abc"
    kept, dropped = risk.keep_grounded([good, bad], {"https://vertexaisearch.example/redirect/abc"})
    assert kept == [good] and dropped == [bad]


def test_keep_grounded_without_any_search_results_drops_everything():
    kept, dropped = risk.keep_grounded([item()], set())
    assert kept == [] and len(dropped) == 1


def test_grounded_uris_from_metadata_objects_and_dicts():
    class Web:
        uri = "https://a.example/1"

    class Chunk:
        web = Web()

    class Meta:
        grounding_chunks = [Chunk()]

    assert risk.grounded_uris(Meta()) == {"https://a.example/1"}
    assert risk.grounded_uris({"grounding_chunks": [{"web": {"uri": "https://b.example/2"}}, {"web": None}]}) == {"https://b.example/2"}
    assert risk.grounded_uris(None) == set()


def test_grounded_uris_accepts_camel_case_metadata_as_adk_serialises_it():
    meta = {"retrievalMetadata": {}, "groundingChunks": [{"web": {"uri": "https://c.example/3", "title": "x", "domain": "c.example"}}]}
    assert risk.grounded_uris(meta) == {"https://c.example/3"}


def test_keep_grounded_accepts_search_service_links_by_prefix_but_not_bare_domains():
    p = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"
    ok, bare, prefix_only = dict(item(), url=p + "AbC123"), dict(item(), url="https://www.pwc.ch"), dict(item(), url=p)
    kept, dropped = risk.keep_grounded([ok, bare, prefix_only], set(), [p])
    assert kept == [ok] and dropped == [bare, prefix_only]
