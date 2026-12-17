import json
import os
from types import SimpleNamespace

from sgb_agent_monitoring.completions import CompletionsOffloader


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket = bucket
        self.name = name
        self.uploaded = None

    def upload_from_string(self, data, content_type=None):
        self.uploaded = data


class FakeBucket:
    def __init__(self):
        self.blobs = {}

    def blob(self, name):
        blob = FakeBlob(self, name)
        self.blobs[name] = blob
        return blob


class FakeGcsClient:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, FakeBucket())


def test_offload_writes_jsonl_to_dated_path():
    client = FakeGcsClient()
    offloader = CompletionsOffloader(bucket_name="ssg-prj-agents-dev-completions", environment="dev", gcs_client=client)

    offloader.offload("trace-123", {"system_prompt": "...", "messages": [{"role": "user", "text": "hi"}]})

    bucket = client.buckets["ssg-prj-agents-dev-completions"]
    matching = [name for name in bucket.blobs if "turn_trace-123.json" in name]
    assert len(matching) == 1
    assert matching[0].startswith("agent_completions/dt=")
    uploaded = json.loads(bucket.blobs[matching[0]].uploaded)
    assert uploaded["trace_id"] == "trace-123"
    assert uploaded["messages"][0]["text"] == "hi"


def test_offload_is_disabled_in_prod_by_default():
    client = FakeGcsClient()
    offloader = CompletionsOffloader(bucket_name="ssg-prj-agents-prod-completions", environment="prod", gcs_client=client)

    offloader.offload("trace-456", {"system_prompt": "..."})

    assert client.buckets == {}


def test_offload_can_be_explicitly_enabled_in_prod():
    client = FakeGcsClient()
    offloader = CompletionsOffloader(
        bucket_name="ssg-prj-agents-prod-completions",
        environment="prod",
        enabled=True,
        gcs_client=client,
    )

    offloader.offload("trace-prod-1", {"system_prompt": "prod-canary"})

    bucket = client.buckets["ssg-prj-agents-prod-completions"]
    matching = [name for name in bucket.blobs if "turn_trace-prod-1.json" in name]
    assert len(matching) == 1


def test_offload_respects_env_var_override(monkeypatch):
    monkeypatch.setenv("SGB_COMPLETIONS_ENABLED", "true")
    client = FakeGcsClient()
    offloader = CompletionsOffloader(
        bucket_name="ssg-prj-agents-prod-completions",
        environment="prod",
        gcs_client=client,
    )

    offloader.offload("trace-env-1", {"system_prompt": "prod-via-env"})

    bucket = client.buckets["ssg-prj-agents-prod-completions"]
    assert len(bucket.blobs) == 1


def test_offload_failure_does_not_raise():
    class ExplodingClient:
        def bucket(self, name):
            raise RuntimeError("GCS unavailable")

    offloader = CompletionsOffloader(bucket_name="b", environment="dev", gcs_client=ExplodingClient())

    offloader.offload("trace-789", {"system_prompt": "..."})  # must not raise
