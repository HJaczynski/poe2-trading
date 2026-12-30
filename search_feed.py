"""One read-only search on an authorized, compatible JSON service."""

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from item_parser import load
from monitor import Monitor


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def wait_seconds(headers):
    """Conservative pacing across all advertised rule windows."""
    h = {k.lower(): v for k, v in headers.items()}
    delay = 0
    for name in h.get("x-rate-limit-rules", "ip").lower().split(","):
        key = "x-rate-limit-" + name.strip()
        if key not in h and key + "-state" not in h:
            continue
        limits = h[key].split(",")
        states = h[key + "-state"].split(",")
        for rule, state in zip(limits, states, strict=True):
            cap, window, _ = map(int, rule.split(":"))
            used, period, penalty = map(int, state.split(":"))
            if period != window or cap <= 0 or window <= 0 or min(used, penalty) < 0:
                raise ValueError("Invalid rate limit")
            delay = max(delay, penalty, window if used >= cap else window / cap)
    return delay


class Client:
    def __init__(self, root, agent, opener=None):
        url = urlsplit(root)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
        ):
            raise ValueError("Expected HTTPS service root without credentials or query")
        if not agent.strip():
            raise ValueError("Identify your application")
        self.root = root.rstrip("/")
        self.agent = agent
        self.opener = opener or build_opener(NoRedirect())
        self.ready = {}

    def request(self, kind, path, payload=None):
        headers = {"User-Agent": self.agent, "Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        req = Request(self.root + path, data=data, headers=headers)
        for attempt in range(2):
            delay = self.ready.get(kind, 0) - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            try:
                with self.opener.open(req, timeout=20) as response:
                    self.ready[kind] = time.monotonic() + wait_seconds(response.headers)
                    return json.load(response)
            except HTTPError as exc:
                exc.close()
                retry = exc.headers.get("Retry-After", "").strip()
                if exc.code != 429 or attempt or not retry.isdecimal():
                    raise
                self.ready[kind] = time.monotonic() + max(
                    1, int(retry), wait_seconds(exc.headers)
                )


def records(client, league, base, seen, sort="indexed"):
    query = {
        "query": {
            "type": base,
            "filters": {"type_filters": {"filters": {"rarity": {"option": "rare"}}}},
        },
        "sort": {sort: "desc" if sort == "indexed" else "asc"},
    }
    found = client.request("search", "/search/poe2/" + quote(league, safe=""), query)
    ids = list(dict.fromkeys(found["result"]))
    if any(
        not isinstance(i, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", i) for i in ids
    ):
        raise ValueError("Unexpected listing identifier")
    ids = [i for i in ids if i not in seen]
    suffix = "?" + urlencode({"query": found["id"]})
    for start in range(0, len(ids), 10):
        group = ids[start : start + 10]
        reply = client.request("fetch", "/fetch/" + ",".join(group) + suffix)
        observed = datetime.now(timezone.utc).isoformat()
        pending = set(group)
        for result in reply["result"]:
            if not result or result.get("id") not in pending:
                continue
            pending.remove(result["id"])
            item = result.get("item") or {}
            price = (result.get("listing") or {}).get("price")
            if (
                not price
                or item.get("baseType") != base
                or item.get("frameType", 2) != 2
            ):
                continue
            yield dict(
                id=result["id"],
                observed_at=observed,
                league=league,
                item=item,
                listing={"price": price},
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--service", required=True, help="Authorized API root including version prefix"
    )
    p.add_argument("--user-agent", required=True)
    p.add_argument("--league", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--sort", choices=["indexed", "price"], default="indexed")
    p.add_argument("--log", type=Path, default=Path("private/observed.jsonl"))
    a = p.parse_args()
    cache = Path("private/fx")
    a.log.parent.mkdir(parents=True, exist_ok=True)
    history = load(a.log, cache) if a.log.exists() else []
    monitor = Monitor(history, a.league, a.base, cache)
    client = Client(a.service, a.user_agent)
    count = 0
    for record in records(client, a.league, a.base, monitor.ids, a.sort):
        try:
            print(json.dumps(monitor.accept(record, a.log)), flush=True)
            count += 1
        except (ValueError, KeyError, FileNotFoundError) as exc:
            print("Skipped", record["id"], str(exc))
    print(count, "new observations")


if __name__ == "__main__":
    main()
