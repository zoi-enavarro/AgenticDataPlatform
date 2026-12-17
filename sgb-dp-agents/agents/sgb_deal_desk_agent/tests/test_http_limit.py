"""fetch() must not read an unbounded response into memory."""

import urllib.request

import pytest

from sgb_deal_desk_agent.tools import _http
from sgb_deal_desk_agent.tools._http import SourceError, fetch


class _FakeResponse:
    def __init__(self, size: int):
        self._size = size

    def read(self, limit: int = -1) -> bytes:
        n = self._size if limit < 0 else min(limit, self._size)
        return b"x" * n

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _serve(monkeypatch, size: int):
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: _FakeResponse(size))


def test_a_response_within_the_limit_is_returned(monkeypatch):
    _serve(monkeypatch, 1024)
    assert len(fetch("https://example.invalid/file.xlsx")) == 1024


def test_a_response_exactly_at_the_limit_is_returned(monkeypatch):
    _serve(monkeypatch, _http.MAX_BYTES)
    assert len(fetch("https://example.invalid/file.xlsx")) == _http.MAX_BYTES


def test_a_response_over_the_limit_is_refused_with_a_source_error(monkeypatch):
    _serve(monkeypatch, _http.MAX_BYTES + 1)
    with pytest.raises(SourceError, match="larger than"):
        fetch("https://example.invalid/file.xlsx")


def test_the_limit_is_20_megabytes():
    assert _http.MAX_BYTES == 20 * 1024 * 1024
