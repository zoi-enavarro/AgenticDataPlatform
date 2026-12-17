"""Risk news sub-agent. Google Search grounding cannot share an agent with function tools, so it is its own agent."""

from __future__ import annotations

from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.tools import google_search
from sgb_agent_monitoring import attach_finops_labels

from ..llm import build_llm
from ..rules.risk import load_risk


def _instruction() -> str:
    cfg = load_risk()
    text = (Path(__file__).resolve().parents[1] / "instructions" / "risk_news.md").read_text(encoding="utf-8")
    return (
        text.replace("{lookback_days}", str(cfg["lookback_days"]))
        .replace("{topics}", ", ".join(f"`{t}`" for t in cfg["topics"]))
        .replace("{hs_codes}", "; ".join(cfg.get("hs_codes", [])))
    )


def _risk_before_model_callback(callback_context: object, llm_request: object) -> None:
    """Attach FinOps billing attribution labels to risk_news_agent model requests."""
    attach_finops_labels(llm_request, "sgb_deal_desk_agent")
    return None


risk_news_agent = LlmAgent(
    name="risk_news_agent",
    model=build_llm(),
    description="Finds recent public news and geopolitical events that could affect GOES supply or price. Returns a JSON list of items.",
    instruction=_instruction(),
    tools=[google_search],
    before_model_callback=_risk_before_model_callback,
)
