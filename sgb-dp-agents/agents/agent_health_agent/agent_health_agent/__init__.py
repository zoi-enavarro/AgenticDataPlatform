"""ADK discovers the agent from `agent.py` in this folder: `app` (with plugins) and `root_agent`."""

from .agent import app, root_agent

__all__ = ["app", "root_agent"]
