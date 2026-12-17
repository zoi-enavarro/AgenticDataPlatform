"""Daily collector: reads the sources that need a history and keeps what it read, so the agent stays current after years.

Run it on a schedule (once a day is enough; Drewry publishes on Thursdays, the Commission files change rarely):

    python -m sgb_deal_desk_agent.collector

It needs the same environment as the agent (SGB_STORE_BUCKET in production) and exits with 1 when any source failed, so
the scheduler shows the failure. Sources that keep their full history themselves (T&D Europe, ECB, IMF, Eurostat) need no
collecting: the agent reads their history live at every run.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import date

from .rules import cbam
from .tools import cbam_client, drewry_client, history_store
from .tools._http import SourceError

logger = logging.getLogger("sgb_deal_desk")


def collect(today: date | None = None) -> dict:
    """{'store': backend, 'drewry_wci': 'ok: ...' | 'failed: ...', 'cbam_parameters': ...}"""
    today = today or date.today()
    out = {"store": history_store.backend(), "date": today.isoformat()}
    try:
        wci = drewry_client.fetch_wci(today, history=history_store.load("drewry_wci"))
        record = wci["latest_record"]
        history_store.save("drewry_wci", [record])
        out["drewry_wci"] = f"ok: week {record['date']}, {len(history_store.load('drewry_wci'))} weeks kept"
    except (SourceError, OSError, KeyError, ValueError) as exc:
        out["drewry_wci"] = f"failed: {exc}"
    try:
        # load_parameters stores the table it read, so a later outage can fall back to this read (not to a frozen file).
        cfg = cbam.load_cbam()
        params = cbam_client.load_parameters(cfg, today=today, force=True)
        cbam_client.load_price_table_info(cfg, today=today, force=True)
        out["cbam_parameters"] = f"ok: {params['source']}, as of {params['as_of']}" if params["source"] == "live" else f"failed: {params['warnings'][0]}"
    except (SourceError, OSError, KeyError, ValueError) as exc:
        out["cbam_parameters"] = f"failed: {exc}"
    return out


def main() -> int:  # pragma: no cover - thin entry point
    logging.basicConfig(level=logging.INFO)
    # A scheduled job has no signed-in user: it uses its own credentials, only for the public-source store.
    history_store._gcs_client = history_store._gcs_client_local
    result = collect()
    print(json.dumps(result, indent=1))
    return 1 if any(str(v).startswith("failed") for v in result.values()) else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
