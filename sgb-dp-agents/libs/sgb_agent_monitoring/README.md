# sgb_agent_monitoring

Shared ADK library for monitoring the SGB agents (ADR-011): user feedback, turn telemetry for agent health (latency, tokens, tool calls, errors) and FinOps billing labels. Distribution name `sgb-agent-monitoring`, import name `sgb_agent_monitoring`. It was called `sgb_agent_feedback` before the rename.

Every agent wraps its root agent once:

```python
from sgb_agent_monitoring import with_feedback

root_agent = with_feedback(root_agent, agent_name="...", agent_version="...")
```

`with_feedback` adds the `/feedback` intercept, the `submit_feedback` tool, turn-level interaction events, the optional completions offload and the FinOps billing labels. Sub-agents and direct SDK calls import `get_finops_labels` directly.

## Modules

| Module | Purpose |
|---|---|
| `wrapper.py` | `with_feedback`, the single entry point |
| `plugin.py` | `FeedbackPlugin`, turn events and token usage |
| `fsm.py`, `tool.py` | `/feedback` conversation and the model-invoked tool |
| `emitter.py`, `rules.py` | pseudonymised events written to the shared log, validation |
| `completions.py` | optional offload of model responses to GCS |
| `finops_labels.py` | GCP billing labels (`get_finops_labels`, `attach_finops_labels`) |

## Names that did not change with the rename

The rename touches only the Python package and distribution. These runtime names are a data contract and stay: Cloud Logging log `sgb-agent-feedback`, the log sink, BigQuery dataset `agent_feedback` with table `agent_feedback.sgb_agent_feedback`, secret `sgb-agent-feedback-salt` and the Terraform module `feedback-sink`.

## Tests

```bash
cd libs/sgb_agent_monitoring && uv run pytest -q
```

Concept and operations: [feedback-and-telemetry.md](../../docs/01-agent-architecture/feedback-and-telemetry.md).
