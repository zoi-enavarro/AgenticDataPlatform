"""Tests of the pipeline scripts, which live in sgb-dp-pipeline-templates (agents/scripts).

The scripts are imported from a checkout of that repo: $SGB_PIPELINE_TEMPLATES, or the folder next to this repo.
The pipeline sets the variable. Without a checkout these tests are skipped, so a plain clone still runs the rest.
"""

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for candidate in (os.environ.get("SGB_PIPELINE_TEMPLATES"), REPO.parent / "sgb-dp-pipeline-templates"):
    scripts = Path(candidate) / "agents" / "scripts" if candidate else None
    if scripts and (scripts / "agent_check.py").is_file():
        sys.path.insert(0, str(scripts))
        break
else:
    collect_ignore_glob = ["test_*.py"]


import pytest


@pytest.fixture(autouse=True)
def _no_real_engine_state(request, monkeypatch):
    """Never read or write the real GCS engine state from a test (a run with gcloud credentials would).
    TestEngineState tests these two functions themselves, with gcloud mocked."""
    if request.cls is not None and request.cls.__name__ == "TestEngineState":
        return
    try:
        import agent_deploy
    except ImportError:
        return
    monkeypatch.setattr(agent_deploy, "_save_engine_state", lambda *args, **kwargs: True)
    monkeypatch.setattr(agent_deploy, "_load_engine_state", lambda *args, **kwargs: "")
