from agent_health_agent.rules.output_language import output_language
from agent_health_agent.tools.language_tool import select_output_language


def test_supported_language_is_kept():
    assert output_language("de-DE") == "de"


def test_unknown_language_falls_back_to_default():
    assert output_language("fr") == "en"
    assert output_language(None) == "en"


def test_tool_returns_language():
    assert select_output_language("de") == {"language": "de"}


def test_environments_for_is_both_by_default_and_only_known_ones():
    from agent_health_agent.rules import queries

    assert queries.environments_for("all") == ("dev", "prod")
    assert queries.environments_for("") == ("dev", "prod")
    assert queries.environments_for(None) == ("dev", "prod")
    assert queries.environments_for(" PROD ") == ("prod",)
    assert queries.environments_for("staging") is None
    assert queries.PROJECTS == {"dev": "ssg-prj-agents-dev", "prod": "ssg-prj-agents-prod"}
