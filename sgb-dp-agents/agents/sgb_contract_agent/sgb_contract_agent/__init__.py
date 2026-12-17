"""ADK discovers the agent from `agent.py` in this folder: `app` (with plugins) and `root_agent`."""

from . import certs  # noqa: F401 - Initialize Agent Gateway CA certificate
from .agent import app, root_agent

__all__ = ["app", "root_agent"]