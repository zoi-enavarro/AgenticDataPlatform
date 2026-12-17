from google.adk.agents.context_cache_config import ContextCacheConfig

from sgb_order_confirmation_agent.agent import app


def test_app_has_context_cache_config():
    assert isinstance(app.context_cache_config, ContextCacheConfig)
    assert app.context_cache_config.ttl_seconds > 0
