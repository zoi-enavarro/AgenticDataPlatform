import pytest
from sgb_ge_connectors.config import (
    ConnectorConfig,
    DEFAULT_DEV_ENGINE_ID,
    DEFAULT_PROD_ENGINE_ID,
    OUTLOOK_CONNECTOR,
    ONEDRIVE_CONNECTOR,
    SHAREPOINT_CONNECTOR,
    get_connector_by_name,
    resolve_engine_id,
)
from sgb_ge_connectors.policy import (
    ConnectorPolicy,
    BLOCKED_TOOLS,
    default_readonly_policy,
    has_read_capability,
    is_tool_allowed,
    resolve_allowed_tools,
    resolve_search_data_store,
)


def test_connector_config_defaults():
    assert OUTLOOK_CONNECTOR.name == "outlook"
    assert OUTLOOK_CONNECTOR.collection_id == "outlook-connector_1792748018767"
    assert "mail" in OUTLOOK_CONNECTOR.data_stores

    assert ONEDRIVE_CONNECTOR.name == "onedrive"
    assert ONEDRIVE_CONNECTOR.collection_id == "onedrive-connector_1792747866053"

    assert SHAREPOINT_CONNECTOR.name == "sharepoint"
    assert SHAREPOINT_CONNECTOR.collection_id == "sharepoint-connector-allactions_1792747490375"


def test_get_connector_by_name():
    c = get_connector_by_name("outlook")
    assert c.collection_id == OUTLOOK_CONNECTOR.collection_id
    with pytest.raises(ValueError, match="Unknown connector"):
        get_connector_by_name("salesforce")


def test_blocked_tools_cannot_be_allowed():
    assert "send_mail" in BLOCKED_TOOLS
    assert "reply_to_my_message" in BLOCKED_TOOLS
    assert "delete_file" in BLOCKED_TOOLS
    assert "share_file_folder" in BLOCKED_TOOLS
    assert "delete_site" in BLOCKED_TOOLS

    policy = ConnectorPolicy(
        connector_name="outlook",
        capabilities=["read_mail", "stage_draft"],
    )
    assert not is_tool_allowed("send_mail", policy)
    assert not is_tool_allowed("delete_message", policy)
    with pytest.raises(PermissionError, match="permanently blocked"):
        policy.assert_tool_allowed("send_mail")


def test_capability_resolution():
    policy = ConnectorPolicy(
        connector_name="outlook",
        capabilities=["read_mail", "download_attachments"],
    )
    tools = resolve_allowed_tools(policy)
    assert "search_messages" in tools
    assert "get_message" in tools
    assert "download_attachments" in tools
    assert "create_message" not in tools
    assert "send_mail" not in tools


def test_policy_invalid_capability():
    with pytest.raises(ValueError, match="Invalid capability"):
        ConnectorPolicy(connector_name="outlook", capabilities=["super_admin"])


def test_stage_files_opt_in_and_readonly_helpers():
    readonly = default_readonly_policy("onedrive")
    assert has_read_capability(readonly)
    assert is_tool_allowed("list_files", readonly)
    assert not is_tool_allowed("upload_file", readonly)

    stage_only = ConnectorPolicy(connector_name="onedrive", capabilities=["stage_files"])
    assert not has_read_capability(stage_only)
    assert is_tool_allowed("upload_file", stage_only)
    assert not is_tool_allowed("delete_file", stage_only)


def test_calendar_staging_blocks_attendee_invitations():
    policy = ConnectorPolicy(
        connector_name="outlook",
        capabilities=["read_calendar", "stage_calendar_event"],
    )
    # Organizer-only block without attendees is permitted
    policy.assert_tool_arguments_allowed(
        "create_calendar_event",
        {"subject": "Focus time", "start": "2026-10-30T10:00:00Z"},
    )
    policy.assert_tool_arguments_allowed(
        "create_calendar_event",
        {"subject": "Focus time", "attendees": []},
    )
    policy.assert_tool_arguments_allowed(
        "create_calendar_event",
        {"event": {"subject": "Focus time", "attendees": []}},
    )

    # Event with attendees must be rejected to prevent outbound email invitations (flat arguments)
    for field_name in ("attendees", "requiredAttendees", "optionalAttendees"):
        with pytest.raises(PermissionError, match="sends email invitations"):
            policy.assert_tool_arguments_allowed(
                "create_calendar_event",
                {"subject": "External Meeting", field_name: ["user@example.com"]},
            )
        with pytest.raises(PermissionError, match="sends email invitations"):
            policy.assert_tool_arguments_allowed(
                "update_calendar_event",
                {"eventId": "123", field_name: ["user@example.com"]},
            )

    # Nested envelopes must also be rejected
    with pytest.raises(PermissionError, match="sends email invitations"):
        policy.assert_tool_arguments_allowed(
            "create_calendar_event",
            {"event": {"subject": "Nested Meeting", "attendees": ["user@example.com"]}},
        )

    with pytest.raises(PermissionError, match="sends email invitations"):
        policy.assert_tool_arguments_allowed(
            "update_calendar_event",
            {"body": {"properties": {"requiredAttendees": [{"email": "user@example.com"}]}}},
        )

    with pytest.raises(PermissionError, match="sends email invitations"):
        policy.assert_tool_arguments_allowed(
            "create_calendar_event",
            {"events": [{"optionalAttendees": ["user@example.com"]}]},
        )


def test_resolve_engine_id(monkeypatch):
    monkeypatch.delenv("GE_ENGINE_ID", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("SGB_ENV", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)

    assert resolve_engine_id(engine_id="custom-engine") == "custom-engine"
    assert resolve_engine_id(env="dev") == DEFAULT_DEV_ENGINE_ID
    assert resolve_engine_id(project_id="ssg-prj-agents-dev") == DEFAULT_DEV_ENGINE_ID

    # Prod without explicit engine_id or GE_ENGINE_ID must fail-closed
    with pytest.raises(ValueError, match="production engine ID is not finalized yet"):
        resolve_engine_id(env="prod")
    with pytest.raises(ValueError, match="production engine ID is not finalized yet"):
        resolve_engine_id(env="production")
    with pytest.raises(ValueError, match="production engine ID for project 'ssg-prj-agents-prod' is not finalized yet"):
        resolve_engine_id(project_id="ssg-prj-agents-prod")

    # Prod with explicit engine_id or GE_ENGINE_ID succeeds
    assert resolve_engine_id(env="prod", engine_id="custom-prod-id") == "custom-prod-id"
    monkeypatch.setenv("GE_ENGINE_ID", "env-prod-id")
    assert resolve_engine_id(env="prod") == "env-prod-id"
    assert resolve_engine_id(project_id="ssg-prj-agents-prod") == "env-prod-id"
    monkeypatch.delenv("GE_ENGINE_ID", raising=False)

    with pytest.raises(ValueError, match="unknown ENVIRONMENT"):
        resolve_engine_id(env="staging")

    monkeypatch.setenv("K_SERVICE", "my-agent-service")
    with pytest.raises(ValueError, match="Cannot resolve Gemini Enterprise engine ID in Cloud Run"):
        resolve_engine_id()


def test_resolve_search_data_store():
    # Outlook: read_mail maps to mail store
    p_mail = ConnectorPolicy("outlook", ["read_mail"])
    assert resolve_search_data_store(p_mail) == OUTLOOK_CONNECTOR.data_stores["mail"]

    # Outlook: read_calendar maps to calendar store
    p_cal = ConnectorPolicy("outlook", ["read_calendar"])
    assert resolve_search_data_store(p_cal) == OUTLOOK_CONNECTOR.data_stores["calendar"]

    # Outlook: read_contacts maps to contact store
    p_cnt = ConnectorPolicy("outlook", ["read_contacts"])
    assert resolve_search_data_store(p_cnt) == OUTLOOK_CONNECTOR.data_stores["contact"]

    # Outlook: multi-capability prioritizes read_mail
    p_multi = ConnectorPolicy("outlook", ["read_calendar", "read_mail"])
    assert resolve_search_data_store(p_multi) == OUTLOOK_CONNECTOR.data_stores["mail"]

    # Outlook: staging only has no search data store
    p_stage = ConnectorPolicy("outlook", ["stage_draft", "stage_calendar_event"])
    assert resolve_search_data_store(p_stage) is None

    # OneDrive: read_files maps to file store
    p_od = ConnectorPolicy("onedrive", ["read_files"])
    assert resolve_search_data_store(p_od) == ONEDRIVE_CONNECTOR.data_stores["file"]

    # SharePoint: read_documents maps to file store
    p_sp = ConnectorPolicy("sharepoint", ["read_documents"])
    assert resolve_search_data_store(p_sp) == SHAREPOINT_CONNECTOR.data_stores["file"]


def test_assert_search_allowed():
    p_cal = ConnectorPolicy("outlook", ["read_calendar"])
    # Calendar data store allowed
    p_cal.assert_search_allowed(OUTLOOK_CONNECTOR.data_stores["calendar"])

    # Mail data store rejected when only read_calendar is granted
    with pytest.raises(PermissionError, match="requires capability 'read_mail'"):
        p_cal.assert_search_allowed(OUTLOOK_CONNECTOR.data_stores["mail"])

    # Contact data store rejected when only read_calendar is granted
    with pytest.raises(PermissionError, match="requires capability 'read_contacts'"):
        p_cal.assert_search_allowed(OUTLOOK_CONNECTOR.data_stores["contact"])

    # Staging-only policy completely rejects search
    p_stage = ConnectorPolicy("outlook", ["stage_calendar_event"])
    with pytest.raises(PermissionError, match="no read capabilities"):
        p_stage.assert_search_allowed()

