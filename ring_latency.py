"""One read-only Gold Ring latency sample, with optional manual timing."""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError

from gold_rings import LEAGUE, MIN_ILVL, search
from search_feed import GGG_ROOT, Client


def millis(seconds):
    return round(seconds * 1000, 3)


def age(indexed, detected):
    if not isinstance(indexed, str):
        return None
    try:
        dt = datetime.fromisoformat(indexed.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or dt > detected:
        return None
    return millis((detected - dt).total_seconds())


class Timed:
    """Time client calls including retries, waiting, transport and decoding."""

    def __init__(self, client):
        self.client = client
        self.calls = {}
        self.indexed = {}
        self.levels = {}

    def request(self, kind, path, payload=None):
        start = time.perf_counter()
        try:
            response = self.client.request(kind, path, payload)
        finally:
            self.calls[kind + "_ms"] = millis(time.perf_counter() - start)
        if kind == "fetch":
            for entry in response["result"]:
                if isinstance(entry, dict) and isinstance(entry.get("listing"), dict):
                    self.levels[entry["id"]] = (entry.get("item") or {}).get("ilvl")
                    self.indexed[entry["id"]] = entry["listing"].get("indexed")
        return response


def measure(client, league):
    timed = Timed(client)
    start = time.perf_counter()
    matches = search(timed, league, newest=True)
    ready = time.perf_counter()
    detected = datetime.now(timezone.utc)
    rows = [{"id": key, "ex": str(amount), "ilvl": timed.levels[key],
             "indexed_age_ms": age(timed.indexed.get(key), detected)}
            for key, amount in matches]
    rows.sort(key=lambda row: (row["indexed_age_ms"] is None, row["indexed_age_ms"]))
    return {"league": league, "min_ilvl": MIN_ILVL, "observed_utc": detected.isoformat(),
            **timed.calls, "scan_ms": millis(ready-start), "matches": rows}, ready


def manual(sample, ready):
    print("Press Enter just before your manual attempt, or enter s to skip.")
    if input().strip():
        return
    start = time.perf_counter()
    print("Press Enter after purchase confirmation, or enter m for a miss.")
    status = input().strip().lower()
    end = time.perf_counter()
    choice = input("Listing number (blank if uncertain): ").strip()
    rows = sample["matches"]
    if not choice.isdecimal() or not 1 <= int(choice) <= len(rows):
        return
    if status not in ("", "m"):
        return
    sample["manual"] = dict(id=rows[int(choice)-1]["id"],
                            outcome="miss" if status else "confirmed",
                            ready_to_start_ms=millis(start-ready),
                            attempt_ms=millis(end-start),
                            ready_to_confirmation_ms=None if status else millis(end-ready))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--league", default=LEAGUE)
    parser.add_argument("--user-agent", default=os.environ.get("MARKET_AGENT"))
    args = parser.parse_args()
    if not args.user_agent:
        parser.error("Set MARKET_AGENT to your approved application identity")
    sample, ready = measure(Client(GGG_ROOT, args.user_agent), args.league)
    print({k:v for k,v in sample.items() if k != "matches"})
    for n, row in enumerate(sample["matches"], 1):
        print(n, row)
    if args.manual and sample["matches"]:
        manual(sample, ready)
        print(sample.get("manual", "No manual observation"))
    path = Path("private/ring_latency.jsonl")
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf8") as f:
        print(json.dumps(sample), file=f)
    print("Saved", path)


if __name__ == "__main__":
    try:
        main()
    except URLError as error:
        raise SystemExit(f"Search failed: {error}") from None
