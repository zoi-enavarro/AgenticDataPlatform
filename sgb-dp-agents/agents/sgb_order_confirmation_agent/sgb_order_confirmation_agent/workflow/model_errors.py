"""Gemini capacity errors: retry with backoff, then answer the user instead of ending the turn without a message."""

from __future__ import annotations

import logging
from typing import Any

from google.adk.models.llm_response import LlmResponse
from google.genai import errors, types

logger = logging.getLogger(__name__)

GEMINI_RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=4,
    initial_delay=2.0,
    max_delay=30.0,
    exp_base=2.0,
    jitter=1.0,
    http_status_codes=[408, 429, 500, 502, 503, 504],
)

# Folder inspection calls Gemini once per unclear file: retry capacity errors only, never a timed-out call.
CLASSIFIER_RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=3, initial_delay=2.0, max_delay=15.0, exp_base=2.0, jitter=1.0, http_status_codes=[429, 503]
)

_BUSY_STATUS_CODES = {429, 503}
_BUSY_MESSAGE = (
    "Der KI-Dienst ist gerade ausgelastet, deshalb konnte ich deine letzte Nachricht nicht bearbeiten. "
    "Bitte sende sie in ein bis zwei Minuten noch einmal; bisherige Ergebnisse bleiben erhalten.\n\n"
    "The AI service is busy right now, so I could not process your last message. "
    "Please send it again in a minute or two; earlier results are kept."
)


def reply_when_model_busy(callback_context: Any, llm_request: Any, error: Exception) -> LlmResponse | None:
    """After the retries are used up, a 429/503 becomes a short answer; other errors are raised as before."""
    if not isinstance(error, errors.APIError) or error.code not in _BUSY_STATUS_CODES:
        return None
    logger.warning("Gemini still busy after retries (%s %s); answering the user", error.code, error.status)
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=_BUSY_MESSAGE)]))
