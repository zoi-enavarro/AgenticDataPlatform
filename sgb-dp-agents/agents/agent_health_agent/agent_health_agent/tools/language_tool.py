"""Tool: select_output_language."""

from __future__ import annotations

from ..rules.output_language import output_language


def select_output_language(requested_language: str = "") -> dict:
    """Return the language to answer in.

    CRITICAL: Never use this tool if you already called it in this conversation, or to look up any data.

    Args:
        requested_language: Language the user asked for or wrote in, for example "de".
            Leave empty if unknown.

    Returns:
        {"language": "<two-letter code>"}
    """
    return {"language": output_language(requested_language)}
