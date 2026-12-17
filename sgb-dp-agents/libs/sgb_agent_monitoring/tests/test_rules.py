from sgb_agent_monitoring.rules import (
    CATEGORIES,
    RATINGS,
    SCHEMA_VERSION,
    build_feedback_payload,
    build_interaction_payload,
    scrub_pii,
)


def test_payload_hashes_are_deterministic_for_a_fixed_salt():
    first = build_feedback_payload(
        event_type="agent_feedback", rating="positive", category="other", comment="great",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
    )
    second = build_feedback_payload(
        event_type="agent_feedback", rating="positive", category="other", comment="great",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
    )
    assert first["session_hash"] == second["session_hash"]
    assert first["user_hash"] == second["user_hash"]
    assert len(first["session_hash"]) == 64


def test_different_salts_hash_differently():
    a = build_feedback_payload(
        event_type="agent_feedback", rating="positive", category="other", comment="x",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt-1",
    )
    b = build_feedback_payload(
        event_type="agent_feedback", rating="positive", category="other", comment="x",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt-2",
    )
    assert a["session_hash"] != b["session_hash"]


def test_invalid_rating_and_category_fall_back_to_defaults():
    payload = build_feedback_payload(
        event_type="agent_feedback", rating="not-a-rating", category="not-a-category", comment="x",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
    )
    assert payload["feedback"]["rating"] == "neutral"
    assert payload["feedback"]["category"] == "other"
    assert "neutral" in RATINGS
    assert "other" in CATEGORIES


def test_comment_is_truncated_and_scrubbed():
    payload = build_feedback_payload(
        event_type="agent_feedback", rating="neutral", category="other",
        comment="contact me at a@b.com or 0123 456 789",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
    )
    assert "a@b.com" not in payload["feedback"]["comment"]
    assert "0123 456 789" not in payload["feedback"]["comment"]


def test_scrub_pii_truncates_to_1000_chars():
    assert len(scrub_pii("a" * 2000)) == 1000


def test_build_interaction_payload_matches_adr011_shape():
    payload = build_interaction_payload(
        agent_name="sgb_contract_agent", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
        latency_ms=842, model="gemini-3.8-flash", input_tokens=120, output_tokens=45,
        error=False, tool_calls=[{"name": "search_contracts", "success": True, "duration_ms": 300}],
    )
    assert payload["schema_version"] == SCHEMA_VERSION == 1
    assert payload["event_type"] == "agent_interaction"
    assert payload["interaction"] == {
        "latency_ms": 842,
        "model": "gemini-3.8-flash",
        "input_tokens": 120,
        "output_tokens": 45,
        "error": False,
        "tool_calls": [{"name": "search_contracts", "success": True, "duration_ms": 300}],
    }
    assert "feedback" not in payload


def test_build_interaction_payload_hashes_match_feedback_payload_for_same_salt_and_ids():
    # Same session/user/salt must hash the same across both event types, since both
    # land in the same BigQuery table and need to join/filter consistently.
    interaction = build_interaction_payload(
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
        latency_ms=1, model="m", input_tokens=0, output_tokens=0, error=False, tool_calls=[],
    )
    feedback = build_feedback_payload(
        event_type="agent_feedback", rating="neutral", category="other", comment="",
        agent_name="a", agent_version="0.1.0", environment="dev",
        session_id="s1", user_id="u1", salt="salt",
    )
    assert interaction["session_hash"] == feedback["session_hash"]
    assert interaction["user_hash"] == feedback["user_hash"]
