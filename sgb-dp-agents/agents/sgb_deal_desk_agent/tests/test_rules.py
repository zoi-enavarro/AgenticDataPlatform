from sgb_deal_desk_agent.rules.output_language import output_language
from sgb_deal_desk_agent.tools.language_tool import select_output_language


def test_supported_language_is_kept():
    assert output_language("de-DE") == "de"


def test_unknown_language_falls_back_to_default():
    assert output_language("fr") == "en"
    assert output_language(None) == "en"


def test_tool_returns_language():
    assert select_output_language("de") == {"language": "de"}
