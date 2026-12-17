"""Risk level from news items found by the risk sub-agent. The model finds and explains; code sets the level."""

from __future__ import annotations

from pathlib import Path

import yaml

_RISK_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "risk.yaml"
_REQUIRED = ("title", "url", "topic", "impact")


def load_risk(path: Path = _RISK_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def risk_level(items: list[dict], cfg: dict) -> dict:
    """low / medium / high from the items whose impact is not 'none' and whose topic is known."""
    relevant = []
    for item in items:
        missing = [k for k in _REQUIRED if not item.get(k)]
        if missing:
            raise ValueError(f"risk item is missing {', '.join(missing)}")
        if item["impact"] != "none" and item["topic"] in cfg["topics"]:
            relevant.append(item)
    if len(relevant) >= cfg["min_items_high"] or any(i["topic"] in cfg["high_impact_topics"] for i in relevant):
        level = "high"
    elif len(relevant) >= cfg["min_items_medium"]:
        level = "medium"
    else:
        level = "low"
    return {"level": level, "relevant_items": len(relevant), "items": relevant}


def grounded_uris(metadata) -> set[str]:
    """Links of the web sources in a search's grounding metadata (an object or a dict)."""
    if metadata is None:
        return set()
    if isinstance(metadata, dict):  # serialised by ADK with camelCase keys; accept both spellings
        chunks = metadata.get("groundingChunks") or metadata.get("grounding_chunks")
    else:
        chunks = getattr(metadata, "grounding_chunks", None)
    uris = set()
    for chunk in chunks or []:
        web = chunk.get("web") if isinstance(chunk, dict) else getattr(chunk, "web", None)
        uri = web.get("uri") if isinstance(web, dict) else getattr(web, "uri", None)
        if uri:
            uris.add(uri)
    return uris


def keep_grounded(items: list[dict], uris: set[str], prefixes: list[str] | tuple[str, ...] = ()) -> tuple[list[dict], list[dict]]:
    """Split items into those whose link the search service issued, and the rest.

    A link counts if it is in the grounding metadata, or starts with a configured search-service prefix
    (the model cannot make up a valid link of that kind). Bare domains and links the model wrote itself do not.
    """

    def issued(url: str | None) -> bool:
        return bool(url) and (url in uris or any(url.startswith(p) and len(url) > len(p) for p in prefixes))

    return [i for i in items if issued(i.get("url"))], [i for i in items if not issued(i.get("url"))]
