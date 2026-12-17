import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from ensure_ge_authorization import build_authorization_url, build_oauth_payload, main


def test_build_authorization_url_uses_eu_regional_endpoint():
    url = build_authorization_url(project="ssg-prj-agent-apps-prod", location="eu")
    assert url == (
        "https://eu-discoveryengine.googleapis.com/v1alpha/projects/ssg-prj-agent-apps-prod"
        "/locations/eu/authorizations"
    )


def test_build_oauth_payload_includes_canonical_params():
    payload = build_oauth_payload(client_id="client-123", client_secret="secret-456")
    auth_uri = payload["serverSideOauth2"]["authorizationUri"]
    assert "access_type=offline" in auth_uri
    assert "prompt=consent" in auth_uri
    assert "response_type=code" in auth_uri
    assert payload["serverSideOauth2"]["clientId"] == "client-123"
    assert payload["serverSideOauth2"]["clientSecret"] == "secret-456"


@patch("ensure_ge_authorization._fetch_secret", return_value="dummy-value")
@patch("ensure_ge_authorization._gcloud_access_token", return_value="fake-token")
@patch("ensure_ge_authorization._http_patch")
def test_main_is_idempotent_and_calls_patch_once(mock_patch, mock_token, mock_secret):
    mock_patch.return_value = (200, "{}")
    exit_code = main(
        [
            "--project", "ssg-prj-agent-apps-prod",
            "--location", "eu",
            "--client-id-secret", "ge-oauth-client-id",
            "--client-secret-name", "ge-oauth-client-secret",
        ]
    )
    assert exit_code == 0
    assert mock_patch.call_count == 1


from urllib.parse import parse_qs, urlsplit
from ensure_ge_authorization import ensure_authorization, flat_oauth_client


def test_build_oauth_payload_requests_storage_and_cloud_platform_scopes():
    payload = build_oauth_payload(client_id="client-123", client_secret="secret-456")
    query = parse_qs(urlsplit(payload["serverSideOauth2"]["authorizationUri"]).query)
    scopes = query["scope"][0].split()
    assert "openid" in scopes
    assert "email" in scopes
    assert "profile" in scopes
    assert "https://www.googleapis.com/auth/cloud-platform" in scopes
    assert "https://www.googleapis.com/auth/devstorage.read_write" in scopes
    assert query["redirect_uri"] == ["https://vertexaisearch.cloud.google.com/oauth-redirect"]


def test_flat_oauth_client_parses_web_secret_json():
    raw = {"web": {"client_id": "111908506219-abc.apps.googleusercontent.com", "client_secret": "GOCSPX-xyz"}}
    flattened = flat_oauth_client(raw)
    assert flattened["client_id"] == "111908506219-abc.apps.googleusercontent.com"
    assert flattened["client_secret"] == "GOCSPX-xyz"


@patch("ensure_ge_authorization._http_request")
def test_ensure_authorization_creates_on_404_and_patches_on_200(mock_req):
    payload = build_oauth_payload(client_id="cid", client_secret="csec")
    mock_req.side_effect = [(404, "not found"), (200, '{"name":"auth"}')]
    code, body = ensure_authorization(
        project="ssg-prj-agent-apps-prod",
        location="eu",
        auth_id="sgb-ge-user-auth",
        token="tok",
        payload=payload,
    )
    assert code == 200
    assert mock_req.call_args_list[1][0][0] == "POST"
    assert "authorizationId=sgb-ge-user-auth" in mock_req.call_args_list[1][0][1]

    mock_req.reset_mock()
    mock_req.side_effect = [(200, '{"name":"auth"}'), (200, '{"name":"auth"}')]
    code2, body2 = ensure_authorization(
        project="ssg-prj-agent-apps-prod",
        location="eu",
        auth_id="sgb-ge-user-auth",
        token="tok",
        payload=payload,
    )
    assert code2 == 200
    assert mock_req.call_args_list[1][0][0] == "PATCH"
    assert "updateMask=serverSideOauth2" in mock_req.call_args_list[1][0][1]


