---
type: concept
name: memory-bank
related: [decisions]
---

# Memory Bank (Cross-Session Long-Term Memory)

## Overview
Every SGB platform agent integrates Google ADK's Memory Bank pattern to enable persistent memory across user sessions.

## Architecture
- **Local Development / Unit Tests**: Fallback to `InMemoryMemoryService`. No cloud dependencies required.
- **Deployed on Agent Runtime** (`tasks.py deploy`, agents-cli container): Agent Runtime injects `GOOGLE_CLOUD_AGENT_ENGINE_ID` and `GOOGLE_CLOUD_AGENT_ENGINE_LOCATION`. `agent.get_memory_service()` then returns `VertexAiMemoryBankService` in the engine's region (not `GOOGLE_CLOUD_LOCATION`, which is `eu` for model calls), and `app_utils/services.py` hands it to both the ADK API and the Gemini Enterprise routes, alongside Agent Platform sessions. `AGENT_ENGINE_ID` overrides the engine for local runs.
- **Automatic Persistence**: Completed agent turns are indexed automatically into the Memory Bank via `after_agent_memory_callback` using `await callback_context.add_session_to_memory()`.
- **Recall Tools**: `PreloadMemoryTool` automatically surfaces relevant memories at turn start, while `LoadMemoryTool` allows on-demand semantic queries during conversation.

## Weld inspection agent: memory is not read or written (2026-11-26)

This agent has no `PreloadMemoryTool`, no `LoadMemoryTool` and no after-agent save callback. In the dev app the preload tool injected earlier reports at the start of each request, so a wrong verdict ("U5.jpeg: Akzeptabel") was repeated on the next upload of the same file. Locally, with that report seeded as a past session, U5 was judged acceptable in 15 of 16 runs; without it 8 of 8 runs found the gap. A verdict has one right answer from the photo alone, so cross-session recall only adds risk. `get_memory_service()` and the services wiring stay so the engine still starts and a later change can switch it back on. Memories already stored in dev Memory Bank are not read any more.

