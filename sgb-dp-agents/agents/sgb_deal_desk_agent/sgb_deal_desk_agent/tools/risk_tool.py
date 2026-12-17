"""Tool: assess_risk_level."""

from __future__ import annotations

from google.adk.tools.tool_context import ToolContext

from ..rules import risk

# Only present if the risk agent tool is built with propagate_grounding_metadata=True. Do NOT turn that on: with the
# Vertex AI session service (the deployed engine) the metadata becomes a dict and saving the event crashes
# (AttributeError: dict has no attribute model_dump). Links are checked by their search-issued prefix instead.
GROUNDING_KEY = "temp:_adk_grounding_metadata"


def assess_risk_level(items: list[dict], tool_context: ToolContext) -> dict:
    """Set the risk level (low, medium or high) from the news items found by the risk news agent.

    Only items whose link was issued by the search service are counted; the others are dropped and counted
    in `dropped_unverified_items`.

    Args:
        items: Items found, each with title, url, date, topic, impact (raises_price, lowers_price or none)
            and a short why.

    CRITICAL: Never use this tool if the risk news agent has not returned its items yet, and never invent an item.
    """
    cfg = risk.load_risk()
    uris = risk.grounded_uris(tool_context.state.get(GROUNDING_KEY))
    kept, dropped = risk.keep_grounded(items, uris, cfg.get("trusted_link_prefixes", []))
    try:
        result = risk.risk_level(kept, cfg)
    except ValueError as exc:
        return {"error": str(exc)}
    result["dropped_unverified_items"] = len(dropped)
    # The negotiation view shows the same level and the verified items (build_negotiation_view reads this).
    relevant = result.get("items", [])
    tool_context.state["dd_risk"] = {"level": result.get("level"), "items": relevant, "other_items": len(kept) - len(relevant)}
    return result
