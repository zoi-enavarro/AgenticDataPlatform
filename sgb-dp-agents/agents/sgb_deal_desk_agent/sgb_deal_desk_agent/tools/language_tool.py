"""Tool: select_output_language."""

from __future__ import annotations

from ..rules.output_language import output_language


def select_output_language(requested_language: str = "") -> dict:
    """Return the language to answer in.

    Args:
        requested_language: Two-letter code of the language the user asked for or wrote in,
            for example "en" for English or "de" for German.

    Returns:
        {"language": "<two-letter code>"}

    CRITICAL: Never use this tool if you have already called it in this conversation with the same language.
    """
    return {"language": output_language(requested_language)}
