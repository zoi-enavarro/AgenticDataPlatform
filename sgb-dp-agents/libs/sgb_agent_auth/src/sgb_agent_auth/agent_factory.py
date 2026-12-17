from __future__ import annotations

import logging

from google.adk.agents.context_cache_config import ContextCacheConfig

logger = logging.getLogger("sgb_agent." + __name__)


def should_enable_context_caching(
    tool_count: int,
    estimated_prompt_tokens: int,
    min_tool_threshold: int = 5,
    min_token_threshold: int = 2000,
) -> bool:
    """Determine whether an agent qualifies for Vertex AI Context Caching.

    Rule: Agents with >= 5 tools or prompt instructions exceeding 2,000 tokens
    should enable ContextCacheConfig to reduce recurring input token billing by ~75%.
    """
    return tool_count >= min_tool_threshold or estimated_prompt_tokens >= min_token_threshold


def create_agent_cache_config(
    agent_name: str,
    tool_count: int,
    estimated_prompt_tokens: int,
    ttl_seconds: int = 3600,
) -> ContextCacheConfig | None:
    """Create a ContextCacheConfig if the agent meets caching criteria."""
    if should_enable_context_caching(tool_count, estimated_prompt_tokens):
        logger.info(
            "Enabling ContextCacheConfig for agent '%s' (tools: %d, estimated tokens: %d)",
            agent_name,
            tool_count,
            estimated_prompt_tokens,
        )
        return ContextCacheConfig(
            ttl_seconds=ttl_seconds,
        )
    logger.debug(
        "Agent '%s' does not meet context caching threshold (tools: %d, estimated tokens: %d)",
        agent_name,
        tool_count,
        estimated_prompt_tokens,
    )
    return None
