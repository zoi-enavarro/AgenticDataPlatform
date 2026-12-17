"""Smoke test writing a turn completion payload to GCS and querying it via BigQuery."""
import datetime
import json
import uuid
from google.cloud import bigquery, storage

def test_roundtrip(project_id: str, bucket_name: str, dataset_id: str):
    storage_client = storage.Client(project=project_id)
    bq_client = bigquery.Client(project=project_id)

    trace_id = f"smoke-{uuid.uuid4().hex[:8]}"
    dt = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    payload = {
        "trace_id": trace_id,
        "tool_calls": json.dumps([{"name": "test_tool", "success": True, "duration_ms": 120}]),
        "prompt": "Hello test prompt",
        "response": "Hello test response"
    }

    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(f"agent_completions/dt={dt}/turn_{trace_id}.json")
    blob.upload_from_string(json.dumps(payload) + "\n", content_type="application/json")
    print(f"Uploaded test completion to gs://{bucket_name}/{blob.name}")

    query = f"""
    SELECT trace_id, dt, tool_calls
    FROM `{project_id}.{dataset_id}.ext_completions`
    WHERE dt = '{dt}' AND trace_id = '{trace_id}'
    LIMIT 1
    """
    job = bq_client.query(query)
    rows = list(job.result())

    assert len(rows) == 1, f"Expected 1 row, got {len(rows)}"
    row = rows[0]
    assert row["trace_id"] == trace_id
    print(f"Successfully queried BigQuery external table: trace_id={row['trace_id']}, dt={row['dt']}")

if __name__ == "__main__":
    test_roundtrip(
        project_id="ssg-prj-agents-dev",
        bucket_name="ssg-prj-agents-dev-completions",
        dataset_id="agent_feedback",
    )
