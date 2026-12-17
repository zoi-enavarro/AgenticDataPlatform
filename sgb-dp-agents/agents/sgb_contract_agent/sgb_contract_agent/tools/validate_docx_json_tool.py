"""Pre-flight check for MCP fill_docx_json payloads."""

from __future__ import annotations

import json
import re


def validate_contract_review_data(data_json: str) -> str:
    """Validate JSON before calling report generation tool."""
    raw = (data_json or "").strip()
    if not raw:
        return (
            "Error: data_json is empty.\n"
            "Build the JSON payload now (project_info + document_comments) "
            "and call validate_docx_json_tool again."
        )

    # ------------------------------------------------------------------
    # Detect double-escaping: model passed `{\n  \"key\"` (literal backslashes)
    # instead of the actual JSON string.  The giveaway is that the string
    # starts with `{` but position 1 is a backslash-n or backslash-quote.
    # ------------------------------------------------------------------
    if raw.startswith("{") and len(raw) > 2 and raw[1] == "\\":
        return (
            "Invalid JSON: double-escaped string detected.\n"
            "You passed Python string-literal escapes (literal \\n, \\\") as the "
            "value — but data_json must be the actual JSON text, not a Python literal.\n\n"
            "FIX: Rebuild the JSON string. The outer structure must use REAL "
            "newlines (or none) and REAL '{', '}', '\"' characters. Only "
            "double-quote characters INSIDE string values need escaping as \\\". "
            "Do not escape the structural braces or property-name quotes.\n\n"
            "Correct shape:\n"
            '{"project_info": {...}, "document_comments": [...]}\n\n'
            "Call validate_docx_json_tool again with the corrected string."
        )

    if "'''" in raw:
        return (
            "Invalid JSON: Python triple-quoted strings are not valid JSON.\n"
            "FIX: Replace '''-delimited strings with regular double-quoted strings. "
            "Escape any double quote inside a string value as \\\"."
        )

    # ------------------------------------------------------------------
    # Try to parse and report a precise, actionable error
    # ------------------------------------------------------------------
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        line_no = exc.lineno
        col_no = exc.colno
        char_pos = exc.pos

        # Extract a short snippet around the error position for context
        snippet = ""
        if char_pos is not None:
            start = max(0, char_pos - 60)
            end = min(len(raw), char_pos + 60)
            snippet = repr(raw[start:end])

        hint = (
            f"Invalid JSON at line {line_no}, column {col_no} (char {char_pos}).\n"
            f"Context around the error: {snippet}\n\n"
            "Most likely cause: an unescaped double-quote (\") inside a string value "
            "(e.g. contract quote text like: the \"In/Out Costs\" clause).\n\n"
            "FIX (targeted — do NOT re-escape the whole string):\n"
            "1. Find the string value near that position.\n"
            "2. Escape ONLY the inner double-quotes in that value: \" → \\\"\n"
            "   Example: \"content\": \"...the \\\"In/Out Costs\\\" clause...\"\n"
            "3. Leave all structural quotes and braces unchanged.\n"
            "4. Call validate_docx_json_tool again."
        )
        return hint

    if not isinstance(payload, dict):
        return "Error: JSON root must be an object { ... }."

    pi = payload.get("project_info")
    if not isinstance(pi, dict):
        return (
            "Validation FAILED: missing 'project_info' object.\n"
            "Add: \"project_info\": {\"topic\": ..., \"introduction\": ..., \"footer\": ...}"
        )

    groups = payload.get("document_comments")
    n_comments = 0
    if isinstance(groups, list):
        for g in groups:
            if isinstance(g, dict) and isinstance(g.get("comments"), list):
                n_comments += len(g["comments"])

    return (
        f"Validation OK: JSON parses; {n_comments} DOCX comment(s).\n"
        "NEXT (same turn, required): call MCP fill_docx_json with this exact "
        "data_json string. The review is NOT complete until fill_docx_json "
        "returns a file path."
    )


def validate_docx_json_tool(data_json: str) -> str:
    """Alias for validate_contract_review_data."""
    return validate_contract_review_data(data_json)
