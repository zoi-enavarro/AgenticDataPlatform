"""Configuration and endpoints for Gemini Enterprise M365 connectors."""

from __future__ import annotations
from dataclasses import dataclass, field
import os
from typing import Dict, List, Mapping

DEFAULT_PROJECT_ID = "ssg-prj-agent-apps-prod"
DEFAULT_PROJECT_NUMBER = "111908506219"
DEFAULT_LOCATION = "eu"
DEFAULT_DEV_ENGINE_ID = "gemini-enterprise-app-dev_1789459096736"
# Note: Production Gemini Enterprise engine ID is provisional/unfinalized; prod deployments
# must specify GE_ENGINE_ID or pass engine_id explicitly (fail-closed in resolve_engine_id).
DEFAULT_PROD_ENGINE_ID = "gemini-enterprise-app-prod"


@dataclass(frozen=True)
class ConnectorConfig:
    name: str
    collection_id: str
    data_stores: Mapping[str, str] = field(default_factory=dict)
    description: str = ""


_OUTLOOK_DEFAULT = "outlook-connector_1792748018767"
_ONEDRIVE_DEFAULT = "onedrive-connector_1792747866053"
_SHAREPOINT_DEFAULT = "sharepoint-connector-allactions_1792747490375"


def _resolve_connector_id(env_var: str, default: str) -> str:
    return (os.getenv(env_var) or "").strip() or default


def _build_outlook_config() -> ConnectorConfig:
    cid = _resolve_connector_id("OUTLOOK_CONNECTOR_ID", _OUTLOOK_DEFAULT)
    return ConnectorConfig(
        name="outlook",
        collection_id=cid,
        data_stores={
            "mail": f"{cid}_mail",
            "mail-attachment": f"{cid}_mail-attachment",
            "calendar": f"{cid}_calendar",
            "contact": f"{cid}_contact",
        },
        description="Microsoft Outlook email, calendar, and contacts connector",
    )


def _build_onedrive_config() -> ConnectorConfig:
    cid = _resolve_connector_id("ONEDRIVE_CONNECTOR_ID", _ONEDRIVE_DEFAULT)
    return ConnectorConfig(
        name="onedrive",
        collection_id=cid,
        data_stores={"file": f"{cid}_file"},
        description="Microsoft OneDrive personal file storage connector",
    )


def _build_sharepoint_config() -> ConnectorConfig:
    cid = _resolve_connector_id("SHAREPOINT_CONNECTOR_ID", _SHAREPOINT_DEFAULT)
    return ConnectorConfig(
        name="sharepoint",
        collection_id=cid,
        data_stores={
            "file": f"{cid}_file",
            "page": f"{cid}_page",
            "attachment": f"{cid}_attachment",
            "event": f"{cid}_event",
            "comment": f"{cid}_comment",
        },
        description="Microsoft SharePoint document libraries and site contents connector",
    )


# Retained for backwards compatibility if anyone imports them directly,
# though they capture the environment at import time.
OUTLOOK_CONNECTOR = _build_outlook_config()
ONEDRIVE_CONNECTOR = _build_onedrive_config()
SHAREPOINT_CONNECTOR = _build_sharepoint_config()

KNOWN_CONNECTORS: Dict[str, ConnectorConfig] = {
    "outlook": OUTLOOK_CONNECTOR,
    "onedrive": ONEDRIVE_CONNECTOR,
    "sharepoint": SHAREPOINT_CONNECTOR,
}


def get_connector_by_name(name: str) -> ConnectorConfig:
    """Returns the connector configuration by name.

    Note: Module-level constants (OUTLOOK_CONNECTOR, etc.) are evaluated at import time.
    This function dynamically resolves environment overrides at call time, ensuring
    late-binding of environment variables.
    """
    normalized = name.strip().lower()
    if normalized == "outlook":
        return _build_outlook_config()
    elif normalized == "onedrive":
        return _build_onedrive_config()
    elif normalized == "sharepoint":
        return _build_sharepoint_config()
    raise ValueError(
        f"Unknown connector '{name}'. Allowed connectors: {list(KNOWN_CONNECTORS.keys())}"
    )


def get_discovery_engine_base_url(location: str | None = None) -> str:
    loc = location or os.getenv("GE_LOCATION", DEFAULT_LOCATION)
    return f"https://{loc}-discoveryengine.googleapis.com/v1alpha"


def get_parent_path(
    project_number: str | None = None,
    location: str | None = None,
) -> str:
    p_num = project_number or os.getenv("GE_PROJECT_NUMBER", DEFAULT_PROJECT_NUMBER)
    loc = location or os.getenv("GE_LOCATION", DEFAULT_LOCATION)
    return f"projects/{p_num}/locations/{loc}"


def resolve_engine_id(
    engine_id: str | None = None,
    env: str | None = None,
    project_id: str | None = None,
) -> str:
    """Resolves the Gemini Enterprise Engine ID from explicit args or environment.

    Resolution order:
    1. Explicit ``engine_id`` argument.
    2. ``GE_ENGINE_ID`` environment variable.
    3. ``env`` argument or ``ENVIRONMENT`` / ``SGB_ENV`` environment variable:
       - ``dev`` / ``development`` / ``local`` / ``test`` -> ``DEFAULT_DEV_ENGINE_ID``.
       - ``prod`` / ``production`` -> raises ``ValueError`` (production engine ID is not finalized;
         must be supplied explicitly via ``engine_id`` or ``GE_ENGINE_ID``).
    4. ``project_id`` argument or ``GOOGLE_CLOUD_PROJECT`` / ``GCP_PROJECT``:
       - ``*-dev`` -> ``DEFAULT_DEV_ENGINE_ID``.
       - ``*-prod`` -> raises ``ValueError`` (production engine ID is not finalized).
    5. In local non-Cloud-Run execution (``K_SERVICE`` unset), defaults to ``DEFAULT_DEV_ENGINE_ID``.
       In Cloud Run or when an unrecognized environment is configured, raises ``ValueError``.
    """
    if engine_id and engine_id.strip():
        return engine_id.strip()

    env_engine = os.getenv("GE_ENGINE_ID", "").strip()
    if env_engine:
        return env_engine

    resolved_env = (env or os.getenv("ENVIRONMENT") or os.getenv("SGB_ENV") or "").strip().lower()
    if resolved_env:
        if resolved_env in ("prod", "production"):
            raise ValueError(
                "Gemini Enterprise production engine ID is not finalized yet. "
                "Specify 'engine_id' explicitly or set the GE_ENGINE_ID environment variable for production deployments."
            )
        if resolved_env in ("dev", "development", "local", "test"):
            return DEFAULT_DEV_ENGINE_ID
        raise ValueError(
            f"Cannot resolve Gemini Enterprise engine ID for unknown ENVIRONMENT='{resolved_env}'. "
            "Set GE_ENGINE_ID explicitly or use ENVIRONMENT='dev'|'prod'."
        )

    runtime_project = (
        project_id or os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCP_PROJECT") or ""
    ).strip().lower()
    if runtime_project:
        if runtime_project == "ssg-prj-agents-prod" or runtime_project.endswith("-agents-prod"):
            raise ValueError(
                f"Gemini Enterprise production engine ID for project '{runtime_project}' is not finalized yet. "
                "Specify 'engine_id' explicitly or set the GE_ENGINE_ID environment variable."
            )
        if runtime_project == "ssg-prj-agents-dev" or runtime_project.endswith("-dev"):
            return DEFAULT_DEV_ENGINE_ID
        if runtime_project != DEFAULT_PROJECT_ID:
            raise ValueError(
                f"Cannot resolve Gemini Enterprise engine ID from project '{runtime_project}'. "
                "Set GE_ENGINE_ID or ENVIRONMENT ('dev'|'prod') explicitly."
            )

    if os.getenv("K_SERVICE") or os.getenv("CLOUD_RUN_JOB"):
        raise ValueError(
            "Cannot resolve Gemini Enterprise engine ID in Cloud Run without GE_ENGINE_ID, "
            "ENVIRONMENT ('dev'|'prod'), or GOOGLE_CLOUD_PROJECT."
        )

    return DEFAULT_DEV_ENGINE_ID
