import json
import re
import sys
import os
import copy
from collections import defaultdict

# Ensure the package is in the path when run as a script
package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if package_root not in sys.path:
    sys.path.insert(0, package_root)

import tempfile
from datetime import datetime
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from sgb_mcp_core.auth import (
    AuthenticationRequiredError,
    ToolDisabledEmergencyError,
    check_emergency_killswitch,
    extract_security_context,
    get_delegated_user_token,
    is_emergency_killswitch_active,
)
from sgb_mcp_core.exceptions import RateLimitExceededError
from sgb_mcp_core.rate_limiter import TokenBucketLimiter
from sgb_mcp_core.telemetry import emit_mcp_tool_invocation
from docx_templater_mcp.engine import DocxEngine, _resolve_output_language

_TRAFFIC_EMOJI = ("\U0001f7e2", "\U0001f7e1", "\U0001f534", "\U0001f7e0", "\u26aa", "\U0001f7e0")


def _sanitize_filename_token(raw: str) -> str:
    """Strip customer name to a safe filename token."""
    token = re.sub(r"[^A-Za-z0-9_-]+", "_", str(raw or "").strip())
    token = re.sub(r"_+", "_", token).strip("_")
    return token[:30]


def _normalize_stage_token(raw: object) -> str:
    """Return '1'/'2'/'3' from model or tool input; empty if absent/invalid."""
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    m = re.match(r"(?i)^(?:stage\s*)?([123])$", s)
    return m.group(1) if m else ""


def _apply_filename_stage(project_info: dict | None, stage: str) -> dict:
    """Force a stage token so filenames always include Stage1/2/3.

    Tools know their stage deterministically; the model often omits
    project_info.stage even though the prompt asks for it.
    """
    pi = dict(project_info) if isinstance(project_info, dict) else {}
    normalized = _normalize_stage_token(stage) or _normalize_stage_token(pi.get("stage"))
    if normalized:
        pi["stage"] = normalized
    return pi


def _report_filename(prefix: str, project_info: dict, *, draft: bool = False) -> str:
    """Build output filename with stage, customer token, and timestamp."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    customer = _sanitize_filename_token(str(project_info.get("customer") or ""))
    stage = _normalize_stage_token(project_info.get("stage"))
    suffix = "_draft.docx" if draft else ".docx"

    # Build filename: prefix_Stage#_customer_timestamp
    parts = [prefix]
    if stage:
        parts.append(f"Stage{stage}")
    if customer:
        parts.append(customer)
    parts.append(timestamp)

    return "_".join(parts) + suffix


_MARKDOWN_URL_RE = re.compile(r"\[.*?\]\((https?://[^\)]+)\)", re.IGNORECASE)
_URL_RE = re.compile(r"(https?://[^\s\n]+)", re.IGNORECASE)
_DOCX_PATH_RE = re.compile(
    r"((?:[A-Za-z]:[\\/]|\\\\|/)[^\n]*?\.docx)",
    re.IGNORECASE,
)


def _extract_docx_path(text: str) -> str:
    """Pull the first URL or absolute .docx path out of a tool success message (Win or Unix)."""
    md_match = _MARKDOWN_URL_RE.search(text or "")
    if md_match:
        return md_match.group(1).strip()
    url_match = _URL_RE.search(text or "")
    if url_match:
        return url_match.group(1).strip()
    m = _DOCX_PATH_RE.search(text or "")
    return m.group(1).strip() if m else ""


USE_AUTHENTICATED_URLS = os.environ.get("USE_AUTHENTICATED_URLS", "false").lower() in ("true", "1", "yes")


def _format_dual_report_link(
    action_label: str,
    target_or_signed_url: str,
    bucket_name: str,
    blob_name: str,
    lang: str = "en",
) -> str:
    """Format a download link: Option A short authenticated URL by default, or dual link if opted out."""
    clean_blob = blob_name.lstrip("/")
    if bucket_name:
        auth_url = f"https://storage.cloud.google.com/{bucket_name}/{clean_blob}"
        if USE_AUTHENTICATED_URLS:
            return f"[{action_label}]({auth_url})"
        if not target_or_signed_url.startswith("https://storage.cloud.google.com/"):
            is_de = str(lang or "").lower().startswith("de")
            direct_label = "Direktlink" if is_de else "Direct Link"
            return f"[{action_label}]({auth_url}) ([{direct_label}]({target_or_signed_url}))"
    return f"[{action_label}]({target_or_signed_url})"


def _extract_report_link_line(result_text: str) -> str:
    """Extract the markdown link line from a report generation result."""
    for line in (result_text or "").splitlines():
        line = line.strip()
        if line.startswith("[") and ("Download" in line or "herunterladen" in line):
            return line
    return ""


def _strip_traffic(text: str) -> str:
    s = str(text)
    for em in _TRAFFIC_EMOJI:
        s = s.replace(em, "")
    return " ".join(s.split()).strip()


def _clean_text(value: object) -> str:
    text = _strip_traffic(str(value or ""))
    if text.upper() in {"N/A", "NA", "NONE", "NULL"}:
        return ""
    return text.strip(" ,.")


def _clean_comment_content(value: object) -> str:
    text = _clean_text(value)
    if not text:
        return ""
    parts = []
    for part in text.split("|"):
        cleaned = _clean_text(part)
        if cleaned and cleaned not in {"()", "( )"}:
            parts.append(cleaned)
    return " | ".join(parts)


def _comment_id(c: dict, index: int) -> str:
    for key in ("id", "nr", "Nr", "Nr.", "evaluation_nr", "evaluation_number"):
        raw = c.get(key)
        if raw is not None and str(raw).strip():
            return _clean_text(raw)
    return f"{index}."


def _normalize_source_documents(pi: dict, data: dict) -> None:
    """Ensure project_info.source_documents is a deduplicated list of filenames."""
    raw = pi.get("source_documents")
    docs: list[str] = []
    if isinstance(raw, str) and raw.strip():
        docs = [s.strip() for s in raw.split(",") if s.strip()]
    elif isinstance(raw, list):
        docs = [str(s).strip() for s in raw if str(s).strip()]

    if not docs:
        for item in data.get("document_comments") or []:
            if isinstance(item, dict):
                ref = str(item.get("reference_document") or "").strip()
                if ref and ref not in docs:
                    docs.append(ref)
        for row in data.get("section_b") or []:
            if isinstance(row, dict):
                ref = str(row.get("dokument") or "").strip()
                if ref and ref not in docs:
                    docs.append(ref)

    pi["source_documents"] = list(dict.fromkeys(docs))


def _normalize_payload(raw: object) -> dict:
    """Coerce common LLM payload mistakes into the shape DocxEngine expects."""
    if not isinstance(raw, dict):
        return {
            "output_language": "en",
            "project_info": {"topic": "Contract Review", "introduction": "", "footer": "SGB-SMIT"},
            "document_comments": [],
        }
    d = copy.deepcopy(raw)
    # Unwrap nested {"data": {...}}
    if "data" in d and isinstance(d.get("data"), dict):
        d = copy.deepcopy(d["data"])

    if not d.get("output_language"):
        d["output_language"] = "en"
    is_en = _resolve_output_language(d) == "en"

    pi = d.get("project_info") or {}
    if not str(pi.get("topic", "")).strip():
        default_topic = "Contract Review" if is_en else "Vertragsprüfung"
        pi["topic"] = str(pi.get("project_name") or pi.get("title") or default_topic).strip()
    if not str(pi.get("introduction", "")).strip():
        pi["introduction"] = "SGB-SMIT contract review." if is_en else "Interner Prüfbericht SGB-SMIT."
    if not str(pi.get("footer", "")).strip():
        pi["footer"] = (
            "SGB-SMIT · internal review report (confidential)"
            if is_en
            else "SGB-SMIT · interner Prüfbericht (vertraulich)"
        )
    d["project_info"] = pi
    _normalize_source_documents(pi, d)

    groups = d.get("document_comments")
    if not isinstance(groups, list):
        d["document_comments"] = []
        return d

    out_groups: list[dict] = []
    n = 0
    for item in groups:
        if not isinstance(item, dict):
            continue
        ref_doc = str(item.get("reference_document") or item.get("document") or "Dokument")
        comments_raw = item.get("comments")
        if isinstance(comments_raw, list):
            normed: list[dict] = []
            for c in comments_raw:
                n += 1
                if isinstance(c, dict):
                    normed.append({
                        "id": _comment_id(c, n),
                        "reference": _clean_text(c.get("reference", "")),
                        "content": _clean_comment_content(c.get("content", "")),
                    })
                elif isinstance(c, str):
                    # String format: "reference | content" or just content
                    parts = c.split(" | ", 1)
                    ref = parts[0].strip() if len(parts) == 2 else ""
                    content = parts[1].strip() if len(parts) == 2 else c.strip()
                    normed.append({
                        "id": f"{n}.",
                        "reference": _clean_text(ref),
                        "content": _clean_comment_content(content),
                    })
            if normed:
                out_groups.append({"reference_document": ref_doc, "comments": normed})
    d["document_comments"] = out_groups
    return d


def _normalize_internal_payload(payload: dict) -> dict:
    """Normalize internal report payload (Section A/B) before rendering."""
    d = copy.deepcopy(payload)
    if not d.get("output_language"):
        d["output_language"] = "en"
    pi = d.get("project_info") or {}
    _normalize_source_documents(pi, d)
    d["project_info"] = pi

    if _resolve_output_language(d) == "en":
        for sec_name in ["section_a", "section_b", "section_c"]:
            sec_list = d.get(sec_name)
            if isinstance(sec_list, list):
                for row in sec_list:
                    if isinstance(row, dict):
                        if row.get("grundlage") == "Checkliste":
                            row["grundlage"] = "Checklist"
                        elif row.get("grundlage") == "Checkliste + Law":
                            row["grundlage"] = "Checklist + Law"

    return d


# Create a FastMCP app.
#
# DNS-rebinding Host-header protection is explicitly disabled: FastMCP
# auto-enables it (locking allowed_hosts to 127.0.0.1/localhost) whenever it's
# constructed without a `host` arg, which broke every real request once this
# was deployed behind its actual Cloud Run hostname (POST /mcp -> 421
# Misdirected Request, "Invalid Host header"). Access is already restricted
# by Cloud Run's own `roles/run.invoker` IAM binding, so the extra app-layer
# check adds nothing here — see .okf/log.md (2026-09-15) for the incident.
#
# stateless_http=True: the default stateful mode tracks each MCP session
# in the process's own memory, keyed by session ID. On Cloud Run that
# breaks in two ways — a redeploy restarts the process and forgets every
# session, and even without a redeploy, autoscaling can route a session's
# later requests to a *different* instance that never saw its "initialize"
# call — either way the follow-up call hits an unknown session ID and gets
# a hard 404 ("Session not found") per the MCP spec, which the agent then
# surfaces to the user as an unrelated-looking error. Stateless mode builds
# a fresh transport per request instead of relying on that shared memory,
# which is the correct shape for a horizontally-scaled, restart-prone
# service. See .okf/log.md (2026-09-15) for the incident.
mcp = FastMCP(
    "DocxTemplater",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    stateless_http=True,
)

SERVICE_NAME = os.environ.get("SGB_SERVICE_NAME", "sgb-docx-templater-mcp")
SERVER_NAME = os.environ.get("SGB_SERVER_NAME", "sgb-docx-templater-mcp")
LEANIX_APP_ID = os.environ.get("SGB_LEANIX_APP_ID", "LX-SGB-DOCX-001")
RATE_LIMIT_RPM = int(os.environ.get("SGB_RATE_LIMIT_RPM", "60"))
RATE_LIMIT_BURST = int(os.environ.get("SGB_RATE_LIMIT_BURST", "10"))
limiter = TokenBucketLimiter(rpm=RATE_LIMIT_RPM, burst=RATE_LIMIT_BURST)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request) -> JSONResponse:
    """Liveness probe for Cloud Run and monitoring checks.

    Returns HTTP 503 if the emergency kill-switch is active.
    Returns HTTP 200 with service metadata when healthy.
    """
    if is_emergency_killswitch_active(SERVICE_NAME):
        return JSONResponse(
            {
                "status": "disabled",
                "service": SERVICE_NAME,
                "error": "TOOL_DISABLED_EMERGENCY",
            },
            status_code=503,
        )

    return JSONResponse(
        {
            "status": "healthy",
            "service": SERVICE_NAME,
            "version": "1.0.0",
            "leanix_app_id": LEANIX_APP_ID,
        },
        status_code=200,
    )


def _guard_request(ctx: Context | None = None) -> None:
    """ADR-010 §10 fail-closed emergency killswitch and context extraction."""
    check_emergency_killswitch(SERVICE_NAME)
    if ctx is not None:
        try:
            req_ctx = getattr(ctx, "request_context", None)
            if req_ctx is not None:
                req = getattr(req_ctx, "request", None)
                if req is not None and hasattr(req, "headers"):
                    sec_ctx = extract_security_context(dict(req.headers))
                    if sec_ctx.caller_identity:
                        limiter.check(sec_ctx.caller_identity)
        except (AttributeError, KeyError, TypeError):
            # Missing header attributes or non-HTTP mock Context in unit test harness
            pass


# Configuration via environment variables
def _bundled_template_path() -> str:
    """Path to the Word template shipped inside this package. Always present
    as long as the package itself is intact — both deploy targets (the
    Cloud Run Dockerfile's `COPY src` and Agent Engine's
    `--extra_packages=.../docx_templater_mcp` folder copy) carry this file
    along automatically because it lives inside the package tree, unlike
    the external MISC/ directory this used to depend on."""
    return os.path.join(os.path.dirname(__file__), "assets", "Kommentierung XXXX_KI Template.docx")


DEFAULT_TEMPLATE = os.environ.get("DOCX_TEMPLATE_PATH") or _bundled_template_path()
BUCKET_NAME = os.environ.get("GCS_BUCKET")

from contextvars import ContextVar

# HTTP headers of the tool call being handled; uploads take the caller's token from here.
_REQUEST_HEADERS: ContextVar[dict[str, str] | None] = ContextVar("_REQUEST_HEADERS", default=None)


def _bind_request(ctx: Context | None) -> None:
    """Remember this call's HTTP headers for the upload helpers.

    A tool called by another tool (an alias) passes no ctx and keeps the headers
    its caller bound.
    """
    req = getattr(getattr(ctx, "request_context", None), "request", None)
    headers = getattr(req, "headers", None)
    if headers is not None:
        _REQUEST_HEADERS.set(dict(headers))


def _report_storage():
    from docx_templater_mcp.storage import delegated_storage

    return delegated_storage(BUCKET_NAME, _REQUEST_HEADERS.get())



def _generate_report(data: dict, template_path: str | None = None) -> str:
    """Shared implementation for fill_docx and fill_docx_json."""
    check_emergency_killswitch(SERVICE_NAME)
    current_template = template_path or DEFAULT_TEMPLATE
    if not os.path.exists(current_template):
        current_template = _bundled_template_path()
        if not os.path.exists(current_template):
            return f"Error: Template not found at {current_template}. Set DOCX_TEMPLATE_PATH."

    engine = DocxEngine(current_template)
    # Customer report tool is Stage 1 only — stamp Stage1 even if model omits it.
    data = dict(data)
    data["project_info"] = _apply_filename_stage(data.get("project_info"), "1")
    pi = data["project_info"]
    output_name = _report_filename("SGB_Report", pi)

    if not BUCKET_NAME:
        template_dir = os.path.dirname(os.path.abspath(current_template))
        output_path = os.path.join(template_dir, output_name)
        should_cleanup = False
    else:
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            output_path = tmp.name
        should_cleanup = True

    try:
        engine.generate_report(_normalize_payload(data), output_path)

        if not BUCKET_NAME:
            return f"Successfully generated report. Local file saved at:\n{output_path}"

        blob_name = f"reports/{output_name}"
        storage = _report_storage()
        storage.upload_file(output_path, blob_name)
        signed_url = storage.get_authenticated_url(blob_name)
        lang = str(data.get("output_language") or "en").lower()
        clean_file = output_name.split("/")[-1]
        action_label = (
            f"📄 Kundenbericht herunterladen ({clean_file})"
            if lang.startswith("de")
            else f"📄 Download Customer Word Report ({clean_file})"
        )
        link_markdown = _format_dual_report_link(
            action_label=action_label,
            target_or_signed_url=signed_url,
            bucket_name=BUCKET_NAME,
            blob_name=blob_name,
            lang=lang,
        )
        return f"Successfully generated report.\n\n{link_markdown}"
    finally:
        if should_cleanup and os.path.exists(output_path):
            os.remove(output_path)


@mcp.tool()
def fill_customer_docx_template(data: dict, template_path: str | None = None, ctx: Context = None) -> str:
    """Generates a branded Word document from JSON data and returns a path or GCS signed URL.

    The data should follow the structure:
    {
        "output_language": "en or de (optional, default en)",
        "project_info": {
            "topic": "...",
            "introduction": "...",
            "footer": "...",
            "source_documents": ["file1.pdf", "file2.pdf"]
        },
        "document_comments": [{"reference_document": "...", "comments": [...]}]
    }

    Args:
        data: The JSON data structure to inject.
        template_path: Optional path override for the template file.
    """
    _bind_request(ctx)
    try:
        return _generate_report(data, template_path)
    except Exception as e:
        import traceback
        return f"Error generating document: {str(e)}\n{traceback.format_exc()}"


@mcp.tool()
def fill_docx(data: dict, template_path: str | None = None, ctx: Context = None) -> str:
    """Alias for fill_customer_docx_template."""
    _bind_request(ctx)
    return fill_customer_docx_template(data, template_path)


@mcp.tool()
def generate_customer_word_report(data_json: str, template_path: str | None = None, ctx: Context = None) -> str:
    """Generates the customer-facing Word report from structured review data.

    Use when nested MCP objects fail or the model would otherwise emit invalid JSON.
    Pass valid JSON only (escape inner double quotes as backslash-quote).

    Args:
        data_json: JSON string with project_info and document_comments.
        template_path: Optional path override for the template file.
    """
    _bind_request(ctx)
    payload, err = _parse_json_robust(data_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."
    try:
        return _generate_report(payload, template_path)
    except Exception as e:
        import traceback
        return f"Error generating document from JSON: {str(e)}\n{traceback.format_exc()}"


@mcp.tool()
def fill_docx_json(data_json: str, template_path: str | None = None, ctx: Context = None) -> str:
    """Alias for generate_customer_word_report."""
    _bind_request(ctx)
    return generate_customer_word_report(data_json, template_path)


def _parse_json_robust(raw: str) -> tuple[dict | None, str | None]:
    """Parse a JSON string with automatic recovery for common model-generated errors.

    Attempts (in order):
    0. Strip markdown code block fences (```json ... ```)
    1. Direct parse with strict=False (handles unescaped newlines/tabs)
    1b. Extra data raw_decode with strict=False
    1c. Trailing comma recovery (e.g. {"key": "val",})
    1d. Python single-quoted dict representation recovery
    2. Double-escape recovery: model turned \" into \\" accidentally
    3. Unescaped-quote recovery: model left bare double-quotes inside string values
    """
    import ast
    import re

    raw = (raw or "").strip()
    if not raw:
        return None, "data_json is empty."

    # 0. Strip markdown code fences if model wrapped payload in ```json ... ``` or ``` ... ```
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        raw = "\n".join(lines).strip()

    orig_msg = "JSON root must be an object, not an array or scalar."

    # 1. Direct parse (happy path, strict=False allows unescaped control chars like \n inside strings)
    try:
        result = json.loads(raw, strict=False)
        if isinstance(result, dict):
            return result, None
    except json.JSONDecodeError as exc:
        orig_msg = str(exc)

    # 1b. Extra data — valid object followed by trailing garbage (e.g. ",draft_path:" echo)
    try:
        result, _idx = json.JSONDecoder(strict=False).raw_decode(raw.strip())
        if isinstance(result, dict):
            return result, None
    except json.JSONDecodeError:
        pass

    # 1c. Trailing comma recovery: e.g. {"a": 1,} or [1, 2,]
    try:
        clean_raw = re.sub(r',\s*([}\]])', r'\1', raw)
        result = json.loads(clean_raw, strict=False)
        if isinstance(result, dict):
            return result, None
    except json.JSONDecodeError:
        pass

    # 1d. Python literal dict recovery (e.g. model used single quotes: {'output_language': 'en'})
    if raw.startswith("{") and "'" in raw:
        try:
            res = ast.literal_eval(raw)
            if isinstance(res, dict):
                return res, None
        except Exception:
            pass

    # 2. Double-escape recovery: model turned \" into \\" and \n into \\n
    if '\\"' in raw or raw.startswith("\\"):
        try:
            unescaped = raw.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
            result = json.loads(unescaped.strip(), strict=False)
            if isinstance(result, dict):
                return result, None  # recovered silently
        except json.JSONDecodeError:
            pass

    # 3. Unescaped bare-quote recovery ("Extra data" class of error).
    try:
        fixed = _escape_bare_quotes(raw)
        if fixed != raw:
            result = json.loads(fixed, strict=False)
            if isinstance(result, dict):
                return result, None
    except (json.JSONDecodeError, Exception):
        pass

    return None, f"invalid JSON ({orig_msg}). Escape inner double quotes as backslash-quote."


def _escape_bare_quotes(s: str) -> str:
    """Walk a JSON string and escape bare (unescaped) double quotes inside string values."""
    out = []
    in_string = False
    i = 0
    while i < len(s):
        ch = s[i]
        if in_string:
            if ch == '\\':
                # Keep escape sequence intact
                out.append(ch)
                i += 1
                if i < len(s):
                    out.append(s[i])
                    i += 1
                continue
            elif ch == '"':
                # This might be the closing quote or a bare unescaped quote inside the value.
                # Peek ahead: if what follows (skipping whitespace) is one of ,:}] it's
                # likely the closing quote; otherwise it's a bare quote inside the value.
                j = i + 1
                while j < len(s) and s[j] in ' \t\r\n':
                    j += 1
                next_ch = s[j] if j < len(s) else ''
                if next_ch in (':', ',', '}', ']', ''):
                    # Treat as closing quote
                    out.append(ch)
                    in_string = False
                else:
                    # Bare quote inside string value — escape it
                    out.append('\\"')
                i += 1
                continue
        else:
            if ch == '"':
                in_string = True
        out.append(ch)
        i += 1
    return ''.join(out)


def _get_template_path() -> str:
    """Resolve the template path: DOCX_TEMPLATE_PATH override if set and
    present, else the package-bundled template (always present)."""
    if os.path.exists(DEFAULT_TEMPLATE):
        return DEFAULT_TEMPLATE
    return _bundled_template_path()


def _finalize_internal_draft(draft_path: str) -> str:
    """Rename *_draft.docx to final .docx path."""
    final_path = draft_path.replace("_draft.docx", ".docx")
    if final_path != draft_path:
        os.replace(draft_path, final_path)
    return final_path


def _internal_report_success_message(final_path: str, project_info: dict | None = None) -> str:
    if not BUCKET_NAME:
        return f"Successfully generated internal report. Local file saved at:\n{final_path}"

    pi = project_info or {}
    blob_name = f"reports/{_report_filename('SGB_Internal', pi)}"
    storage = _report_storage()
    storage.upload_file(final_path, blob_name)
    signed_url = storage.get_authenticated_url(blob_name)
    lang = str((pi or {}).get("output_language") or "en").lower()
    clean_file = blob_name.split("/")[-1]
    action_label = (
        f"📥 Internen Prüfbericht herunterladen ({clean_file})"
        if lang.startswith("de")
        else f"📥 Download Internal Legal Report ({clean_file})"
    )
    link_markdown = _format_dual_report_link(
        action_label=action_label,
        target_or_signed_url=signed_url,
        bucket_name=BUCKET_NAME,
        blob_name=blob_name,
        lang=lang,
    )
    return f"Successfully generated internal report.\n\n{link_markdown}"


def _validate_negotiation_change_evidence(section_a: list) -> str | None:
    """Return an error message if any Stage 2 status flip lacks a distinct
    change_evidence citation, else None. A flip is any row where
    status_initial != status; change_evidence must be non-empty and must
    not just repeat the row's own fundstelle (i.e. must point at something
    new in the re-checked document rather than the old citation)."""
    problems: list[str] = []
    for row in section_a:
        if not isinstance(row, dict):
            continue
        status_initial = row.get("status_initial")
        status = row.get("status")
        if not status_initial or status_initial == status:
            continue
        nr = str(row.get("nr") or "").strip()
        evidence = str(row.get("change_evidence") or "").strip()
        fundstelle = str(row.get("fundstelle") or "").strip()
        if not evidence:
            problems.append(
                f"{nr}: status changed ({status_initial} -> {status}) but change_evidence is missing"
            )
        elif evidence == fundstelle:
            problems.append(
                f"{nr}: change_evidence repeats fundstelle verbatim -- cite the specific new document text instead"
            )
    if not problems:
        return None
    return (
        "Error: Stage 2 status flip(s) missing valid change_evidence -- "
        "re-check the newly uploaded document and cite the specific new "
        "wording that justifies each flip, or leave the status unchanged:\n"
        + "\n".join(problems)
    )


@mcp.tool()
def generate_internal_legal_report(data_json: str, ctx: Context = None) -> str:
    """Create the internal review report (Section A, and Section B when provided).

    For Stage 1 or Stage 2 negotiation follow-up, pass section_a, section_b,
    and section_c as required.

    Payload shape:
    {
      "output_language": "en or de (default en)",
      "project_info": {
        "topic": "...",
        "introduction": "...",
        "footer": "...",
        "customer": "...",
        "source_documents": ["file1.pdf", "file2.pdf"]
      },
      "section_a": [...]
    }
    """
    _bind_request(ctx)
    payload, err = _parse_json_robust(data_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."

    engine = DocxEngine(_get_template_path())

    try:
        check_emergency_killswitch(SERVICE_NAME)
        payload = _normalize_internal_payload(payload)
        section_c = payload.get("section_c")
        is_negotiation = isinstance(section_c, list) and len(section_c) > 0
        # Stage 2 when section_c is present; otherwise Stage 1 fallback path.
        stage = "2" if is_negotiation else "1"
        pi = _apply_filename_stage(payload.get("project_info"), stage)
        payload["project_info"] = pi
        draft_name = _report_filename("SGB_Internal", pi, draft=True)

        if not BUCKET_NAME:
            template_dir = os.path.dirname(os.path.abspath(_get_template_path()))
            draft_path = os.path.join(template_dir, draft_name)
        else:
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                draft_path = tmp.name

        if is_negotiation:
            validation_error = _validate_negotiation_change_evidence(payload.get("section_a") or [])
            if validation_error:
                return validation_error
            engine.generate_internal_report_section_a_v2(payload, draft_path)
            section_b = payload.get("section_b")
            if isinstance(section_b, list) and section_b:
                engine.generate_internal_report_section_b_v2(draft_path, payload)
            engine.generate_internal_report_section_c(draft_path, payload)
            final_path = _finalize_internal_draft(draft_path)
            base_message = _internal_report_success_message(final_path, pi)
            section_a = payload.get("section_a") or []
            lang = str(payload.get("output_language", "en")).lower()
            summary = _final_checklist_summary(section_a, lang=lang)
            return f"{base_message}\n\n{summary}"

        engine.generate_internal_report_section_a(payload, draft_path)

        section_b = payload.get("section_b")
        if isinstance(section_b, list):
            engine.generate_internal_report_section_b(draft_path, payload)
            final_path = _finalize_internal_draft(draft_path)
            return _internal_report_success_message(final_path, pi)

        return (
            f"Section A written. draft_path: {draft_path}\n"
            "Next: call fill_internal_report_section_b_json with this draft_path and section_b data."
        )
    except Exception as e:
        import traceback
        return f"Error generating internal report: {str(e)}\n{traceback.format_exc()}"


@mcp.tool()
def fill_internal_report_json(data_json: str, ctx: Context = None) -> str:
    """Alias for generate_internal_legal_report."""
    _bind_request(ctx)
    return generate_internal_legal_report(data_json)


def _normalize_role_key(role: str) -> str:
    """Fold cosmetic phrasing variants of the same approver role together
    (e.g. "CEO or CFO" / "CEO / CFO" / "CEO oder CFO") so they group as one
    role instead of appearing as separate approvers."""
    key = role.lower().strip()
    key = re.sub(r"\s*(?:/|,|\bor\b|\boder\b)\s*", "|", key)
    key = re.sub(r"\s+", " ", key).strip()
    return key


def _final_checklist_summary(section_a: list, *, lang: str) -> str:
    """Green/red count and escalation summary for final checklist."""
    green_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "🟢")
    red_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "🔴")
    pending_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "⚪")

    groups: dict[str, list[str]] = defaultdict(list)
    display_labels: dict[str, str] = {}
    for row in section_a:
        if not isinstance(row, dict) or row.get("status") != "🔴":
            continue
        role = str(row.get("freigabe") or "").strip() or "—"
        nr = str(row.get("nr") or "").strip()
        if not nr:
            continue
        key = _normalize_role_key(role)
        display_labels.setdefault(key, role)
        groups[key].append(nr)

    if lang.startswith("de"):
        count_line = f"{green_count} grün / {red_count} rot ({len(section_a)} Punkte)"
        if pending_count:
            count_line = (
                f"{green_count} grün / {red_count} rot / {pending_count} noch nicht bewertet "
                f"({len(section_a)} Punkte)"
            )
        header = "Freigabe erforderlich:"
        none_needed = "Keine Freigabe erforderlich — alle Punkte grün."
        item_word_one, item_word_many = "Punkt", "Punkte"
    else:
        count_line = f"{green_count} green / {red_count} red ({len(section_a)} items)"
        if pending_count:
            count_line = (
                f"{green_count} green / {red_count} red / {pending_count} not yet evaluated "
                f"({len(section_a)} items)"
            )
        header = "Approval needed:"
        none_needed = "No approval needed — all items green."
        item_word_one, item_word_many = "item", "items"

    if not groups:
        breakdown = none_needed
    else:
        lines = [header, ""]
        for key, nrs in groups.items():
            word = item_word_one if len(nrs) == 1 else item_word_many
            lines.append(f"- {display_labels[key]} -- {len(nrs)} {word} ({', '.join(nrs)})")
        breakdown = "\n".join(lines)

    negotiation = _negotiation_outcome_summary(section_a, lang=lang)
    parts = [f"**{count_line}**", "", breakdown]
    if negotiation:
        parts += ["", negotiation]
    return "\n".join(parts)


def _negotiation_outcome_summary(section_a: list, *, lang: str) -> str | None:
    """Resolved vs still open breakdown comparing initial vs final status."""
    rows_with_history = [
        row for row in section_a
        if isinstance(row, dict) and row.get("status_initial")
    ]
    if not rows_with_history:
        return None

    resolved: list[str] = []
    still_open: list[str] = []
    for row in rows_with_history:
        nr = str(row.get("nr") or "").strip()
        if not nr:
            continue
        was_red = row.get("status_initial") == "🔴"
        is_red = row.get("status") == "🔴"
        if was_red and not is_red:
            resolved.append(nr)
        elif was_red and is_red:
            still_open.append(nr)

    if not resolved and not still_open:
        return None

    if lang.startswith("de"):
        header = "Verhandlungsergebnis:"
        resolved_word_one, resolved_word_many = "Punkt gelöst", "Punkte gelöst"
        open_word_one, open_word_many = "Punkt weiterhin offen", "Punkte weiterhin offen"
    else:
        header = "Negotiation outcome:"
        resolved_word_one, resolved_word_many = "item resolved", "items resolved"
        open_word_one, open_word_many = "item still open", "items still open"

    lines = [header, ""]
    if resolved:
        word = resolved_word_one if len(resolved) == 1 else resolved_word_many
        lines.append(f"- {len(resolved)} {word} ({', '.join(resolved)})")
    if still_open:
        word = open_word_one if len(still_open) == 1 else open_word_many
        lines.append(f"- {len(still_open)} {word} ({', '.join(still_open)})")
    return "\n".join(lines)


@mcp.tool()
def generate_final_signed_checklist(data_json: str, ctx: Context = None) -> str:
    """Stage 3 only: create the FINAL closing checklist (Section A, single status column).

    This is a terminal call -- the returned document is complete.

    Payload shape:
    {
      "output_language": "en or de (default en)",
      "project_info": {
        "topic": "...",
        "customer": "..."
      },
      "section_a": [...]
    }
    """
    _bind_request(ctx)
    payload, err = _parse_json_robust(data_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."

    try:
        check_emergency_killswitch(SERVICE_NAME)
        engine = DocxEngine(_get_template_path())
        payload = _normalize_internal_payload(payload)
        pi = _apply_filename_stage(payload.get("project_info"), "3")
        payload["project_info"] = pi
        final_name = _report_filename("SGB_Internal_Final", pi)

        if not BUCKET_NAME:
            template_dir = os.path.dirname(os.path.abspath(_get_template_path()))
            final_path = os.path.join(template_dir, final_name)
        else:
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
                final_path = tmp.name

        engine.generate_internal_report_section_a(payload, final_path)

        section_a = payload.get("section_a") or []
        lang = str(payload.get("output_language", "en")).lower()
        summary = _final_checklist_summary(section_a, lang=lang)

        if not BUCKET_NAME:
            return f"Final checklist created: {final_path}\n\n{summary}"

        blob_name = f"reports/{final_name}"
        storage = _report_storage()
        storage.upload_file(final_path, blob_name)
        signed_url = storage.get_authenticated_url(blob_name)
        clean_file = blob_name.split("/")[-1]
        action_label = (
            f"📥 Finale Checkliste herunterladen ({clean_file})"
            if lang.startswith("de")
            else f"📥 Download Final Checklist ({clean_file})"
        )
        link_markdown = _format_dual_report_link(
            action_label=action_label,
            target_or_signed_url=signed_url,
            bucket_name=BUCKET_NAME,
            blob_name=blob_name,
            lang=lang,
        )
        return f"Final checklist created.\n\n{link_markdown}\n\n{summary}"
    except Exception as e:
        import traceback
        return f"Error generating final checklist: {str(e)}\n{traceback.format_exc()}"


@mcp.tool()
def fill_final_checklist_json(data_json: str, ctx: Context = None) -> str:
    """Alias for generate_final_signed_checklist."""
    _bind_request(ctx)
    return generate_final_signed_checklist(data_json)


def _resolve_internal_draft_path(payload: dict, draft_path: str) -> str:
    """Accept draft_path as a tool arg or embedded in the JSON payload."""
    resolved = (draft_path or "").strip()
    if not resolved:
        resolved = str(payload.pop("draft_path", "") or "").strip()
    else:
        payload.pop("draft_path", None)
    return resolved


@mcp.tool()
def append_internal_report_section_b(data_json: str, draft_path: str = "", finalize: bool = True, ctx: Context = None) -> str:
    """Append Section B to a draft internal report and optionally finalize.

    Prefer passing section_b in fill_internal_report_json instead (single call).
    Use this only when fill_internal_report_json returned a draft_path without section_b.

    For large reviews (>10 red rows), split section_b into batches of <=8 rows:
    - First batch(es): finalize=false
    - Last batch: finalize=true

    draft_path may be passed as a separate argument OR inside data_json (not both required).
    Do NOT echo draft_path as trailing text after the JSON object.

    Payload shape:
    {
      "output_language": "en or de (optional, should match Section A)",
      "section_b": [
        {"nr":"1.1","grundlage":"...","dokument":"...","ort":"...","problem":"...",
         "aktueller_text":"...","empfehlung":"...","norm":"..."}
      ]
    }

    Args:
        data_json: JSON string with section_b array (red rows only).
        draft_path: Optional path returned by fill_internal_report_json (may also be inside data_json).
        finalize: When false, append rows but keep the draft file (for multi-batch Section B).
    """
    _bind_request(ctx)
    payload, err = _parse_json_robust(data_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."

    resolved_draft = _resolve_internal_draft_path(payload, draft_path)
    if not resolved_draft or not os.path.exists(resolved_draft):
        return (
            f"Error: draft_path not found: {resolved_draft or '(missing)'}. "
            "Call fill_internal_report_json first, or pass draft_path from its response."
        )

    section_b = payload.get("section_b")
    if not isinstance(section_b, list) or not section_b:
        return "Error: section_b must be a non-empty array of red rows."

    engine = DocxEngine(_get_template_path())

    try:
        use_v2 = _draft_is_negotiation_mode(resolved_draft)
        if use_v2:
            engine.generate_internal_report_section_b_v2(resolved_draft, payload)
        else:
            engine.generate_internal_report_section_b(resolved_draft, payload)
        if not finalize:
            return (
                f"Section B batch appended ({len(section_b)} rows). draft_path: {resolved_draft}\n"
                "Next: call again with the remaining section_b rows; set finalize=true on the last batch."
            )
        final_path = _finalize_internal_draft(resolved_draft)
        pi = payload.get("project_info") or {}
        return _internal_report_success_message(final_path, pi)
    except Exception as e:
        import traceback
        return f"Error generating Section B: {str(e)}\n{traceback.format_exc()}"


@mcp.tool()
def fill_internal_report_section_b_json(data_json: str, draft_path: str = "", finalize: bool = True, ctx: Context = None) -> str:
    """Alias for append_internal_report_section_b."""
    _bind_request(ctx)
    return append_internal_report_section_b(data_json, draft_path, finalize)


def _draft_is_negotiation_mode(draft_path: str) -> bool:
    """Detect negotiation follow-up draft by Section A v2 column headers."""
    try:
        from docx import Document
        doc = Document(draft_path)
        if not doc.tables:
            return False
        headers = [
            " ".join(p.text.strip() for p in cell.paragraphs if p.text.strip()).lower()
            for cell in doc.tables[0].rows[0].cells
        ]
        joined = " ".join(headers)
        return "status initial" in joined
    except Exception:
        return False


@mcp.tool()
def fill_internal_report_section_c_json(data_json: str, draft_path: str = "", finalize: bool = True, ctx: Context = None) -> str:
    """Append Section C (previous checklist) to a negotiation follow-up draft.

    Use when fill_internal_report_json returned a draft_path and section_c is too
    large for a single call. Split section_c into batches of <=8 rows:
    - First batch(es): finalize=false
    - Last batch: finalize=true

    Payload shape:
    {
      "output_language": "en or de (optional)",
      "project_info": {"customer": "..."},
      "section_c": [
        {"nr":"1.1","checklistenpunkt":"...","fundstelle":"...","status":"🔴",
         "grundlage":"...","norm":"...","freigabe":"..."}
      ]
    }

    Args:
        data_json: JSON string with section_c array (full previous Section A rows).
        draft_path: Path returned by fill_internal_report_json.
        finalize: When false, append rows but keep the draft file.
    """
    _bind_request(ctx)
    payload, err = _parse_json_robust(data_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."

    resolved_draft = _resolve_internal_draft_path(payload, draft_path)
    if not resolved_draft or not os.path.exists(resolved_draft):
        return (
            f"Error: draft_path not found: {resolved_draft or '(missing)'}. "
            "Call fill_internal_report_json first, or pass draft_path from its response."
        )

    section_c = payload.get("section_c")
    if not isinstance(section_c, list) or not section_c:
        return "Error: section_c must be a non-empty array of previous checklist rows."

    engine = DocxEngine(_get_template_path())

    try:
        engine.generate_internal_report_section_c(resolved_draft, payload)
        if not finalize:
            return (
                f"Section C batch appended ({len(section_c)} rows). draft_path: {resolved_draft}\n"
                "Next: call again with the remaining section_c rows; set finalize=true on the last batch."
            )
        final_path = _finalize_internal_draft(resolved_draft)
        pi = payload.get("project_info") or {}
        return _internal_report_success_message(final_path, pi)
    except Exception as e:
        import traceback
        return f"Error generating Section C: {str(e)}\n{traceback.format_exc()}"


def _section_b_to_document_comments(section_b: list[dict]) -> list[dict]:
    """Build fill_docx_json document_comments from Section B rows."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in section_b:
        if not isinstance(row, dict):
            continue
        doc = str(row.get("dokument") or "Dokument").strip()
        groups[doc].append(
            {
                "id": str(row.get("nr") or "").strip(),
                "reference": str(row.get("ort") or "").strip(),
                "content": str(row.get("empfehlung") or "").strip(),
            }
        )
    return [
        {"reference_document": doc, "comments": comments}
        for doc, comments in groups.items()
        if comments
    ]


def _compact_table(section_b: list[dict], lang: str = "en") -> str:
    """Build the compact markdown table preview of Section B."""
    is_de = str(lang or "").lower().startswith("de")
    if is_de:
        title = "### Sektion B (Kompakte Vorschau — vollständige Details im Word-Bericht)"
        headers = ["Nr.", "Problem (kurz)"]
        more_rows_text = "weitere Zeilen nur im Word-Bericht"
        no_rows_text = "_Keine Zeilen._"
    else:
        title = "### Section B (compact preview — full details in Word report)"
        headers = ["No.", "Issue (short)"]
        more_rows_text = "more rows only in Word report"
        no_rows_text = "_No rows._"

    if not section_b:
        return f"{title}\n\n{no_rows_text}"

    lines = [
        title,
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]

    max_rows = 12
    display = section_b[:max_rows]
    for row in display:
        val_nr = str(row.get("nr") or "").strip()
        val_problem = str(row.get("problem") or "").strip()
        if len(val_problem) > 70:
            val_problem = val_problem[:67] + "..."
        lines.append(f"| {val_nr} | {val_problem} |")

    if len(section_b) > max_rows:
        lines.append(f"| … | ({len(section_b) - max_rows} {more_rows_text}) |")

    return "\n".join(lines)


def _escalation_breakdown(section_a: list[dict], lang: str = "en") -> str:
    """Group red Section A items by required approver."""
    is_de = str(lang or "").lower().startswith("de")
    groups: dict[str, list[str]] = defaultdict(list)
    display_labels: dict[str, str] = {}
    for row in section_a:
        if not isinstance(row, dict) or row.get("status") != "🔴":
            continue
        role = str(row.get("freigabe") or "").strip() or "—"
        nr = str(row.get("nr") or "").strip()
        if not nr:
            continue
        key = _normalize_role_key(role)
        display_labels.setdefault(key, role)
        groups[key].append(nr)

    if not groups:
        return "Keine Freigabe erforderlich — alle Punkte grün." if is_de else "No approval needed — all items green."

    header = "Freigabe erforderlich:" if is_de else "Approval needed:"
    lines = [header, ""]
    for key, nrs in groups.items():
        word = "Punkt(e)" if is_de else "item(s)"
        lines.append(f"- {display_labels[key]} — {len(nrs)} {word} ({', '.join(nrs)})")
    return "\n".join(lines)


def _format_report_link(label: str, target: str, is_internal: bool = False, lang: str = "en") -> str:
    """Format a report line as a bilingual descriptive markdown hyperlink."""
    target = (target or "").strip()
    if not target.startswith(("http://", "https://")):
        return f"{label}: {target}"

    clean_filename = target.split("?")[0].split("/")[-1]
    is_de = str(lang or "").lower().startswith("de")

    if is_internal:
        action_text = (
            f"📥 Internen Prüfbericht herunterladen ({clean_filename})"
            if is_de
            else f"📥 Download Internal Legal Report ({clean_filename})"
        )
    else:
        action_text = (
            f"📄 Kundenbericht herunterladen ({clean_filename})"
            if is_de
            else f"📄 Download Customer Word Report ({clean_filename})"
        )

    bucket = BUCKET_NAME
    if not bucket and "storage.googleapis.com/" in target:
        bucket = target.split("storage.googleapis.com/")[1].split("/")[0]

    return _format_dual_report_link(
        action_label=action_text,
        target_or_signed_url=target,
        bucket_name=bucket,
        blob_name=f"reports/{clean_filename}",
        lang=lang,
    )


def _resolve_customer_name(project_info: dict) -> str:
    """Ensure customer field is non-empty by extracting from source_documents filenames if needed."""
    raw_customer = str(project_info.get("customer") or "").strip()
    if raw_customer and raw_customer.upper() not in {"N/A", "NA", "UNKNOWN", "NONE", "NULL"}:
        return raw_customer

    raw_docs = project_info.get("source_documents") or []
    if isinstance(raw_docs, str):
        raw_docs = [raw_docs]
    for doc in raw_docs:
        name = str(doc).strip()
        name_clean = re.sub(r"(?i)\.(pdf|docx|doc)$", "", name)
        name_clean = re.sub(r"(?i)^(vertrag|contract|agreement|angebot|angebotsanfrage)_+", "", name_clean)
        tokens = [t.strip("_ ") for t in re.split(r"[_\s-]+", name_clean) if t.strip("_ ")]
        for token in tokens:
            if token.upper() not in {"SGB", "SMIT", "FINAL", "DRAFT", "REV", "V1", "V2", "STAGE1", "STAGE2", "STAGE3", "REVIEW", "BU", "DIST", "LPT", "PT"}:
                if len(token) >= 2 and token[0].isupper():
                    return token
    return raw_customer or ""


@mcp.tool()
def generate_contract_review_reports_json(reports_json: str, ctx: Context = None) -> str:
    """Stage 1: generate BOTH Word reports (customer + internal) in one call.

    Pass one JSON string with output_language, project_info, section_a and
    section_b. document_comments for the customer report is built from
    section_b when omitted.

    Args:
        reports_json: JSON string with keys output_language, project_info,
            section_a, section_b (optional document_comments override).

    Returns:
        Report links plus the green/red count, approver breakdown and a
        compact Section B preview for the chat.
    """
    _bind_request(ctx)
    from docx_templater_mcp.engine import _internal_labels

    check_emergency_killswitch(SERVICE_NAME)
    payload, err = _parse_json_robust(reports_json)
    if err:
        return f"Error: invalid JSON ({err}). Escape inner double quotes as backslash-quote."
    if not isinstance(payload, dict):
        return "Error: JSON root must be an object."

    section_a = payload.get("section_a")
    section_b = payload.get("section_b")
    if section_b is None:
        section_b = []
    if not isinstance(section_a, list) or not section_a:
        return "Error: section_a must be a non-empty array."
    if not isinstance(section_b, list):
        return "Error: section_b must be an array (empty if no red rows)."

    labels = _internal_labels(payload)
    model_project_info = payload.get("project_info") or {}

    resolved_customer = _resolve_customer_name(model_project_info)

    internal_project_info = dict(model_project_info)
    if resolved_customer:
        internal_project_info["customer"] = resolved_customer
    internal_project_info["topic"] = labels["default_topic"]
    internal_project_info["footer"] = labels["default_footer"]
    internal_introduction = model_project_info.get("internal_introduction")
    if internal_introduction:
        internal_project_info["introduction"] = internal_introduction
    internal_project_info.pop("internal_introduction", None)
    internal_project_info = _apply_filename_stage(internal_project_info, "1")

    internal_payload = _normalize_internal_payload(
        {
            "output_language": payload.get("output_language", "en"),
            "project_info": internal_project_info,
            "section_a": section_a,
            "section_b": section_b,
        }
    )

    customer_project_info = dict(model_project_info)
    if resolved_customer:
        customer_project_info["customer"] = resolved_customer
    customer_project_info["topic"] = labels["customer_default_topic"]
    customer_project_info["footer"] = labels["customer_default_footer"]
    customer_project_info.pop("internal_introduction", None)
    customer_project_info = _apply_filename_stage(customer_project_info, "1")

    customer_payload = {
        "output_language": internal_payload.get("output_language", "en"),
        "project_info": customer_project_info,
        "document_comments": payload.get("document_comments")
        or _section_b_to_document_comments(section_b),
    }

    if not customer_payload["document_comments"]:
        if section_b:
            return "Error: could not build document_comments from section_b."
        customer_payload["document_comments"] = []

    final_path = ""
    try:
        customer_result = _generate_report(customer_payload, _get_template_path())
        if customer_result.startswith("Error"):
            return customer_result

        customer_path = _extract_docx_path(customer_result)

        engine = DocxEngine(_get_template_path())
        pi = internal_payload.get("project_info") or {}
        if BUCKET_NAME:
            with tempfile.NamedTemporaryFile(suffix="_draft.docx", delete=False) as tmp:
                draft_path = tmp.name
        else:
            draft_name = _report_filename("SGB_Internal", pi, draft=True)
            template_dir = os.path.dirname(os.path.abspath(_get_template_path()))
            draft_path = os.path.join(template_dir, draft_name)

        engine.generate_internal_report_section_a(internal_payload, draft_path)
        if section_b:
            engine.generate_internal_report_section_b(draft_path, internal_payload)
        final_path = _finalize_internal_draft(draft_path)

        internal_result = _internal_report_success_message(final_path, pi)
        internal_path = _extract_docx_path(internal_result) or final_path

        lang = payload.get("output_language", "en")
        is_de = str(lang or "").lower().startswith("de")

        escalation = _escalation_breakdown(section_a, lang=lang)
        compact_b = _compact_table(section_b, lang=lang)

        green_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "🟢")
        red_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "🔴")
        pending_count = sum(1 for row in section_a if isinstance(row, dict) and row.get("status") == "⚪")

        if is_de:
            if pending_count:
                count_line = (
                    f"{green_count} grün / {red_count} rot / {pending_count} noch nicht bewertet "
                    f"({len(section_a)} Punkte)"
                )
            else:
                count_line = f"{green_count} grün / {red_count} rot ({len(section_a)} Punkte)"
        else:
            if pending_count:
                count_line = (
                    f"{green_count} green / {red_count} red / {pending_count} not yet evaluated "
                    f"({len(section_a)} items)"
                )
            else:
                count_line = f"{green_count} green / {red_count} red ({len(section_a)} items)"

        word_line = _extract_report_link_line(customer_result) or _format_report_link("Word report created", customer_path or customer_result, is_internal=False, lang=lang)
        internal_line = _extract_report_link_line(internal_result) or _format_report_link("Internal report created", internal_path or internal_result, is_internal=True, lang=lang)

        return (
            f"{word_line}\n{internal_line}\n\n"
            f"**{count_line}**\n\n"
            f"{escalation}\n\n"
            f"{compact_b}"
        )
    except Exception as exc:
        import traceback
        return f"Error generating reports: {exc}\n{traceback.format_exc()}"
    finally:
        if BUCKET_NAME and final_path and os.path.exists(final_path):
            os.remove(final_path)


def _run_from_argv(argv: list[str]) -> None:
    """Dispatch on argv: dev --host H --port P serves Streamable HTTP
    (Cloud Run Dockerfile CMD); no args keeps the default stdio transport
    used by local ADK agent stdio subprocesses (see mcp_docx.py)."""
    if not argv or argv[0] != "dev":
        mcp.run()
        return

    import argparse

    parser = argparse.ArgumentParser(prog="server.py dev")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv[1:])

    mcp.settings.host = args.host
    mcp.settings.port = args.port
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    _run_from_argv(sys.argv[1:])
