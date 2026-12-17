from sgb_deal_desk_agent.tools import risk_tool

URL = "https://vertexaisearch.example/redirect/abc"


class Ctx:
    def __init__(self, state):
        self.state = state


def item(url=URL, topic="sanctions"):
    return {"title": "t", "url": url, "date": "2026-10-01", "topic": topic, "impact": "raises_price", "why": "w"}


def test_only_grounded_items_count_and_the_rest_are_reported():
    meta = {"grounding_chunks": [{"web": {"uri": URL}}]}
    r = risk_tool.assess_risk_level([item(), item(url="https://www.pwc.ch")], Ctx({risk_tool.GROUNDING_KEY: meta}))
    assert r["level"] == "high" and r["relevant_items"] == 1 and r["dropped_unverified_items"] == 1


def test_without_search_results_nothing_is_counted():
    r = risk_tool.assess_risk_level([item(url="https://www.pwc.ch")], Ctx({}))
    assert r["level"] == "low" and r["dropped_unverified_items"] == 1


def test_malformed_item_returns_an_error_not_a_crash():
    meta = {"grounding_chunks": [{"web": {"uri": URL}}]}
    bad = {"url": URL, "title": "t"}
    assert "error" in risk_tool.assess_risk_level([bad], Ctx({risk_tool.GROUNDING_KEY: meta}))


def test_search_service_links_are_trusted_without_metadata():
    link = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AbC123"
    r = risk_tool.assess_risk_level([item(url=link)], Ctx({}))
    assert r["level"] == "high" and r["dropped_unverified_items"] == 0
