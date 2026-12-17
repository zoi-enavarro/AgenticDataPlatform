"""Process-wide session and artifact services for the container server (fast_api_app.py).

Adapted from agents-cli 1.9.0. ADK's web server creates a SessionService per
request by default, which isolates state across endpoints. Sharing one
service in memory keeps session state consistent across /run, /run_sse and
Gemini Enterprise's reasoning_engine calls within the container.
"""

from __future__ import annotations

import functools
import os

from google.adk.artifacts import BaseArtifactService, InMemoryArtifactService
from google.adk.cli.service_registry import get_service_registry
from google.adk.sessions import BaseSessionService, InMemorySessionService

_AGENT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# URIs passed to get_fast_api_app: custom schemes that resolve to the process-wide
# instances below instead of spawning new services per request.
SESSION_SERVICE_URI = "shared://session_service"
ARTIFACT_SERVICE_URI = "shared://artifact_service"
MEMORY_SERVICE_URI = "shared://memory_service"


@functools.cache
def get_session_service() -> BaseSessionService:
    """Session storage for the process: in-memory.

    Agent Runtime containers are scaled by Cloud Run; sticky routing or
    database-backed sessions are handled outside this container when needed.
    """
    return InMemorySessionService()


@functools.cache
def get_artifact_service() -> BaseArtifactService:
    """Artifact storage for the process: in-memory."""
    return InMemoryArtifactService()


@functools.cache
def get_memory_service():
    """Memory Bank when deployed, else in-memory (see agent.get_memory_service)."""
    from ..agent import get_memory_service as _from_agent

    return _from_agent()


_registry = get_service_registry()
_registry.register_session_service("shared", lambda uri, **kwargs: get_session_service())
_registry.register_artifact_service("shared", lambda uri, **kwargs: get_artifact_service())
_registry.register_memory_service("shared", lambda uri, **kwargs: get_memory_service())
