import unittest

from sgb_agent_auth import ContextCacheConfig, create_agent_cache_config, should_enable_context_caching


class TestContextCacheConfig(unittest.TestCase):

    def test_should_enable_context_caching(self):
        self.assertFalse(should_enable_context_caching(tool_count=2, estimated_prompt_tokens=500))
        self.assertTrue(should_enable_context_caching(tool_count=6, estimated_prompt_tokens=500))
        self.assertTrue(should_enable_context_caching(tool_count=2, estimated_prompt_tokens=2500))

    def test_create_agent_cache_config(self):
        config = create_agent_cache_config(
            agent_name="legal-agent",
            tool_count=7,
            estimated_prompt_tokens=3000,
            ttl_seconds=3600,
        )
        self.assertIsNotNone(config)
        self.assertEqual(config.ttl_seconds, 3600)

    def test_create_agent_cache_config_below_threshold_returns_none(self):
        config = create_agent_cache_config(agent_name="small-agent", tool_count=1, estimated_prompt_tokens=100)
        self.assertIsNone(config)

    def test_valid_adk_context_cache_config(self):
        config = create_agent_cache_config(
            agent_name="legal-agent",
            tool_count=10,
            estimated_prompt_tokens=3000,
            ttl_seconds=1800,
        )
        self.assertIsNotNone(config)
        self.assertEqual(config.ttl_seconds, 1800)
        self.assertFalse(hasattr(config, "cache_key_prefix"))


if __name__ == "__main__":
    unittest.main()
