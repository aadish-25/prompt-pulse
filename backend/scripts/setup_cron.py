"""
Create (or update) the QStash schedule that calls the scheduler tick every 15 minutes.

The tick starts scheduled runs that are due and closes runs a host stopped partway.
Run once after deploying, and again only if PUBLIC_API_URL changes:

    python backend/scripts/setup_cron.py            # create or update
    python backend/scripts/setup_cron.py --check    # call the tick once and print the result

Reads QSTASH_TOKEN, PUBLIC_API_URL (and QSTASH_URL, CRON_SECRET for --check) from the
environment or the repo's .env. Prints no secrets.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

SCHEDULE_ID = "promptpulse-cron-tick"
TICK_PATH = "/api/internal/cron/tick"


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is not set.")
    return value


def create_schedule(every: str) -> None:
    token = _require("QSTASH_TOKEN")
    destination = _require("PUBLIC_API_URL").rstrip("/") + TICK_PATH
    base = os.environ.get("QSTASH_URL", "https://qstash.upstash.io").rstrip("/")
    response = httpx.post(
        f"{base}/v2/schedules/{destination}",
        headers={
            "Authorization": f"Bearer {token}",
            "Upstash-Cron": every,
            # Same id each time, so running this again updates instead of duplicating.
            "Upstash-Schedule-Id": SCHEDULE_ID,
            "Upstash-Method": "POST",
            "Upstash-Retries": "2",
        },
        timeout=20,
    )
    if response.status_code >= 300:
        sys.exit(f"QStash refused the schedule ({response.status_code}): {response.text[:300]}")
    print(f"Schedule '{SCHEDULE_ID}' calls {destination} on '{every}'.")


def check_tick() -> None:
    url = _require("PUBLIC_API_URL").rstrip("/") + TICK_PATH
    secret = _require("CRON_SECRET")
    response = httpx.post(url, headers={"Authorization": f"Bearer {secret}"}, timeout=120)
    print(response.status_code, response.text[:500])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--every", default="*/15 * * * *", help="cron expression, UTC (default: every 15 minutes)")
    parser.add_argument("--check", action="store_true", help="call the tick once with CRON_SECRET instead")
    args = parser.parse_args()
    check_tick() if args.check else create_schedule(args.every)
