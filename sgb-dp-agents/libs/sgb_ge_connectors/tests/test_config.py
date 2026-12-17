from sgb_ge_connectors.config import (
    _build_onedrive_config,
    _build_outlook_config,
    _build_sharepoint_config,
    get_connector_by_name,
)


def test_connector_env_overrides(monkeypatch):
    monkeypatch.setenv("OUTLOOK_CONNECTOR_ID", "custom_outlook")
    monkeypatch.setenv("ONEDRIVE_CONNECTOR_ID", "custom_onedrive")
    monkeypatch.setenv("SHAREPOINT_CONNECTOR_ID", "custom_sharepoint")

    out = _build_outlook_config()
    assert out.collection_id == "custom_outlook"
    assert out.data_stores["mail"] == "custom_outlook_mail"

    one = _build_onedrive_config()
    assert one.collection_id == "custom_onedrive"
    assert one.data_stores["file"] == "custom_onedrive_file"

    sp = _build_sharepoint_config()
    assert sp.collection_id == "custom_sharepoint"
    assert sp.data_stores["event"] == "custom_sharepoint_event"


def test_connector_env_empty_fallback(monkeypatch):
    monkeypatch.setenv("OUTLOOK_CONNECTOR_ID", "   ")

    out = _build_outlook_config()
    assert out.collection_id == "outlook-connector_1792748018767"
    assert out.data_stores["mail"] == "outlook-connector_1792748018767_mail"


def test_get_connector_by_name_env_overrides(monkeypatch):
    monkeypatch.setenv("OUTLOOK_CONNECTOR_ID", "custom_outlook_dynamic")
    out = get_connector_by_name("outlook")
    assert out.collection_id == "custom_outlook_dynamic"
    assert out.data_stores["mail"] == "custom_outlook_dynamic_mail"
