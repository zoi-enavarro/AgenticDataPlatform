"""The store keeps history between runs (local files or Cloud Storage) and the collector feeds it daily."""

from datetime import date

import pytest

from sgb_deal_desk_agent import collector
from sgb_deal_desk_agent.tools import cbam_client, drewry_client, history_store as hs
from sgb_deal_desk_agent.tools._http import SourceError


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name

    def exists(self):
        return self.name in self.bucket.objects

    def download_as_text(self):
        return self.bucket.objects[self.name]

    def upload_from_string(self, text, content_type=None):
        if self.bucket.fail:
            raise RuntimeError("403 forbidden")
        self.bucket.objects[self.name] = text


class FakeBucket:
    def __init__(self):
        self.objects, self.fail = {}, False

    def blob(self, name):
        return FakeBlob(self, name)


class FakeClient:
    bucket_obj = FakeBucket()

    def bucket(self, name):
        assert name == "my-bucket"
        return self.bucket_obj


@pytest.fixture()
def gcs(monkeypatch):
    FakeClient.bucket_obj = FakeBucket()
    monkeypatch.setenv(hs.ENV_BUCKET, "my-bucket")
    monkeypatch.setattr(hs, "_gcs_client", lambda: FakeClient())
    return FakeClient.bucket_obj


def test_records_are_kept_between_runs_and_merged_by_date_locally():
    assert hs.backend().startswith("local:") and hs.load("x") == []
    hs.save("x", [{"date": "2026-11-12", "v": 1}])
    hs.save("x", [{"date": "2026-11-19", "v": 2}, {"date": "2026-11-12", "v": 9}])
    assert hs.load("x") == [{"date": "2026-11-12", "v": 9}, {"date": "2026-11-19", "v": 2}]


def test_the_cloud_storage_backend_keeps_history_in_the_bucket(gcs):
    assert hs.backend() == "gcs:my-bucket"
    hs.save("drewry_wci", [{"date": "2026-11-19", "composite": 4176.0}])
    hs.save("drewry_wci", [{"date": "2026-11-26", "composite": 4100.0}])
    assert "deal_desk_store/drewry_wci.json" in gcs.objects
    assert [r["date"] for r in hs.load("drewry_wci")] == ["2026-11-19", "2026-11-26"]


def test_a_storage_outage_is_an_oserror_on_write_and_no_history_on_read(gcs):
    gcs.fail = True
    with pytest.raises(OSError, match="could not write"):
        hs.save_json("x", {"a": 1})
    gcs.objects["deal_desk_store/y.json"] = "{broken"
    assert hs.load_json("y") is None and hs.load("y") == []


def test_json_values_round_trip():
    hs.save_json("blob", {"a": [1, 2]})
    assert hs.load_json("blob") == {"a": [1, 2]} and hs.load_json("missing") is None


def test_the_collector_keeps_the_newest_drewry_week_and_refreshes_the_cbam_read(monkeypatch):
    record = {"date": "2026-11-19", "composite": 4176.0, "routes": {}}
    monkeypatch.setattr(drewry_client, "fetch_wci", lambda today, history=None: {"latest_record": record})
    monkeypatch.setattr(cbam_client, "load_parameters", lambda cfg, today=None, force=False: {"source": "live", "as_of": "2026-10-08", "warnings": []})
    monkeypatch.setattr(cbam_client, "load_price_table_info", lambda cfg, today=None, force=False: ([], {}))
    out = collector.collect(date(2026, 11, 23))
    assert out["drewry_wci"] == "ok: week 2026-11-19, 1 weeks kept" and out["cbam_parameters"].startswith("ok: live")
    assert hs.load("drewry_wci") == [record]


def test_every_source_is_collected_on_its_own_and_failures_are_reported(monkeypatch):
    def boom(today, history=None):
        raise SourceError("Drewry: layout changed")

    monkeypatch.setattr(drewry_client, "fetch_wci", boom)
    monkeypatch.setattr(cbam_client, "load_parameters", lambda cfg, today=None, force=False: {"source": "stored", "as_of": "x", "warnings": ["live read failed"]})
    monkeypatch.setattr(cbam_client, "load_price_table_info", lambda cfg, today=None, force=False: ([], {}))
    out = collector.collect(date(2026, 11, 23))
    assert out["drewry_wci"] == "failed: Drewry: layout changed" and out["cbam_parameters"] == "failed: live read failed"
