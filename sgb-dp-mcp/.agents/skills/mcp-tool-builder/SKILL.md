---
name: mcp-tool-builder
description: Scaffold, test, lint, and package Model Context Protocol (MCP) server microservices in sgb-dp-mcp using tasks.py and FastMCP.
---

# MCP Tool Builder Skill

Use this skill when developing, testing, or updating MCP microservices in the `sgb-dp-mcp` repository.

## Workflow

### 1. Pre-Flight Check
Always run the repository doctor before beginning new work:
```bash
python tasks.py doctor
```

### 2. Scaffolding a New MCP Service
To scaffold a new MCP microservice conforming to all platform standards:
```bash
python tasks.py new-mcp sgb-<domain>-mcp
```
This generates:
- `mcp/sgb-<domain>-mcp/mcp.yaml`: Manifest with metadata, LeanIX ID, FinOps labels, and tool definitions.
- `mcp/sgb-<domain>-mcp/pyproject.toml`: Minimal dependencies using `fastmcp>=0.4.0` and `sgb-mcp-core`.
- `mcp/sgb-<domain>-mcp/Dockerfile`: Non-root UID 65532 container specification.
- `mcp/sgb-<domain>-mcp/src/`: Server code and tool definitions.
- `mcp/sgb-<domain>-mcp/tests/`: Unit test suite with mock tokens.

### 3. Implementing Tools
Follow standard FastMCP tool definitions:
```python
from mcp.server.fastmcp import FastMCP
from sgb_mcp_core.auth import extract_bearer_token

mcp = FastMCP("sgb-<domain>-mcp")

@mcp.tool()
async def my_tool(param1: str, ctx=None) -> str:
    """Tool docstring describing functionality clearly for LLM planners."""
    token = extract_bearer_token(ctx)
    # Perform authenticated downstream call using user's forwarded token
    return "result"
```

### 4. Running the 5-Stage Check Gate
Before committing or submitting a PR, every service MUST pass:
```bash
python tasks.py check sgb-<domain>-mcp
```
This executes:
1. `uv pip compile` (reproducible dependency resolution)
2. `pip-audit` (vulnerability scanning)
3. `ruff check` (linting)
4. `pytest` (test execution with coverage)
5. `validate-manifest` (schema validation against `mcp.yaml`)

### 5. Breaking Change Verification
If updating an existing service, verify backward compatibility:
```bash
python tasks.py diff-schema sgb-<domain>-mcp
```
Breaking changes (removing tools, renaming tools, adding non-optional arguments without defaults) are strictly blocked.
