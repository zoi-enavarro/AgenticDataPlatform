"""Extract text from local PDF files — complements chat PDF upload + path-based reads."""

from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_AGENT_FILES = _REPO_ROOT / "Agent Files"
_SEARCH_ROOTS = (_REPO_ROOT, _AGENT_FILES)


def _resolve_pdf_path(file_path: str) -> Path | None:
    """Resolve a PDF path: absolute path, relative, or basename under Agent Files."""
    raw = (file_path or "").strip().strip('"').strip("'")
    if not raw:
        return None

    candidate = Path(raw).expanduser()
    if candidate.is_file():
        return candidate.resolve()

    # Relative to cwd (where adk web was started)
    cwd_candidate = (Path.cwd() / candidate).resolve()
    if cwd_candidate.is_file():
        return cwd_candidate

    name = candidate.name
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf" if "." not in name else name

    for root in _SEARCH_ROOTS:
        if not root.is_dir():
            continue
        try:
            for hit in root.rglob(name):
                if hit.is_file():
                    return hit.resolve()
        except OSError:
            continue

    return None


def extract_contract_text_from_pdf(file_path: str) -> str:
    """
    Read plain text from a local PDF (Vertrag, AGB, unterzeichnete Checkliste, etc.).

    Use when the user provides a **full path** on the machine running ADK, or a file
  under the repo `Agent Files/` folder. For PDF **uploaded in ADK chat**, read the
    attachment in the user message instead — do not pass only the filename here.

    Args:
        file_path: Absolute path, relative path, or basename (searched under Agent Files).

    Returns:
        Extracted text per page, or an error message string.
    """
    path = _resolve_pdf_path(file_path)
    if path is None:
        return (
            f"File not found: {file_path}\n"
            "This tool reads the local disk, not chat uploads. If the user attached a "
            "PDF in chat, read it from the message. Otherwise ask for a full path like "
            "C:\\Users\\...\\file.pdf or place the file under Agent Files/ in the repo."
        )

    if path.suffix.lower() != ".pdf":
        return f"Expected a .pdf file, got: {path.suffix or '(no extension)'}"

    try:
        from pypdf import PdfReader
    except ImportError:
        return (
            "pypdf is not installed; run: pip install pypdf "
            "(see requirements-adk.txt)."
        )

    try:
        reader = PdfReader(str(path))
    except Exception as e:
        return f"Could not read PDF: {e}"

    parts: list[str] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            t = (page.extract_text() or "").strip()
        except Exception:
            t = ""
        if t:
            parts.append(f"--- Page {i} ---\n{t}")

    text = "\n\n".join(parts).strip()
    if not text:
        return f"No extractable text in: {path}"

    max_chars = 500_000
    if len(text) > max_chars:
        return (
            text[:max_chars]
            + f"\n\n[Truncated at {max_chars} characters; ask for a section or split file.]"
        )
    return f"[Source file: {path.name}]\n[Resolved path: {path}]\n\n{text}"


def extract_text_from_pdf_path(file_path: str) -> str:
    """Alias for extract_contract_text_from_pdf."""
    return extract_contract_text_from_pdf(file_path)
