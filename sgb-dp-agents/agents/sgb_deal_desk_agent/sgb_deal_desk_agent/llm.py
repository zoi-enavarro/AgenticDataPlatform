"""Gemini model factory (ADR-016). Local dev / CI evals and the Gemini Enterprise runtime are separate paths."""

from __future__ import annotations

import os

from google.adk.models.google_llm import Gemini
from sgb_agent_auth import DelegatedUserCredentials, is_adk_local_dev

# Keep AGENT_MODEL and GOOGLE_CLOUD_LOCATION in sync: see .env.example.
_MODEL = os.environ.get("AGENT_MODEL", "gemini-3.8-flash")
_BASE_URL = os.environ.get(
    "GOOGLE_GENAI_BASE_URL",
    "https://aiplatform.eu.rep.googleapis.com" if os.environ.get("GOOGLE_CLOUD_LOCATION", "eu") == "eu" else None,
)


def _build_local_llm() -> Gemini:
    """ADK_LOCAL_DEV=1 (laptop, CI evals): ambient ADC credentials."""
    return Gemini(model=_MODEL, base_url=_BASE_URL)


def _build_ge_llm() -> Gemini:
    """Gemini Enterprise runtime: every model call runs under the connected user's OAuth token."""
    return Gemini(model=_MODEL, base_url=_BASE_URL, client_kwargs={"credentials": DelegatedUserCredentials()})


build_llm = _build_local_llm if is_adk_local_dev() else _build_ge_llm
