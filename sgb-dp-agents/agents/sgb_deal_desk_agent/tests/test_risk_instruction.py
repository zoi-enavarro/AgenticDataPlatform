from sgb_deal_desk_agent.workflow import risk_agent


def test_the_news_search_covers_hs_codes_the_cores_market_and_the_supplier_countries():
    text = risk_agent._instruction()
    assert "7225 11" in text and "8504 90" in text and "transformer core" in text
    assert "supplier countries that the caller names" in text  # the countries come from the RFQ at call time
    for country in ("Italy", "Slovakia", "Turkiye"):  # China appears only as a producing country, as in v1
        assert country not in text, "no supplier country may be typed into the prompt"
    for placeholder in ("{hs_codes}", "{topics}", "{lookback_days}"):
        assert placeholder not in text
