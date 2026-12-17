"""Plain HTTP GET for the public data clients. Raises SourceError so callers can say which source failed."""

from __future__ import annotations

import urllib.error
import urllib.request

_USER_AGENT = "sgb-deal-desk-agent/0.1 (public data only)"
MAX_BYTES = 20 * 1024 * 1024  # the biggest public file (CBAM Excel) is under 1 MB; refuse anything absurdly larger


class SourceError(RuntimeError):
    """A public data source could not be read or its layout changed."""


def fetch(url: str, accept: str = "*/*", timeout: int = 45, retries: int = 1) -> bytes:
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": accept})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise SourceError(f"could not read {url}: response larger than {MAX_BYTES // (1024 * 1024)} MB")
            return body
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
    raise SourceError(f"could not read {url}: {last}")
