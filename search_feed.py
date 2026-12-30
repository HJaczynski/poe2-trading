"""One read-only search on an authorized, compatible JSON service."""

import argparse
import json
import os
from decimal import InvalidOperation
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from item_parser import load
from monitor import Monitor


GGG_ROOT = "https://www.pathofexile.com/api/trade2"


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


def search_request(league, base, sort, divine_only, projectile_level=None):
    query = {
        "query": {
            "type": base,
            "filters": {"type_filters": {"filters": {"rarity": {"option": "rare"}}}},
        },
        "sort": {sort: "desc" if sort == "indexed" else "asc"},
    }
    if projectile_level is not None:
        query["query"]["stats"] = [
            {
                "type": "count",
                "value": {"min": 1},
                "filters": [
                    {
                        "id": f"{kind}.stat_1202301673",
                        "value": {"min": projectile_level, "max": projectile_level},
                    }
                    for kind in ("explicit", "fractured", "desecrated")
                ],
            }
        ]
    if divine_only:
        query["query"]["filters"]["trade_filters"] = {
            "filters": {"price": {"option": "divine"}}
        }
    return "/search/poe2/" + quote(league, safe=""), query


def records(
    client,
    league,
    base,
    seen,
    sort="indexed",
    limit=100,
    divine_only=False,
    projectile_level=None,
):
    path, query = search_request(league, base, sort, divine_only, projectile_level)
    found = client.request("search", path, query)
    print("Matching listings:", found.get("total", len(found["result"])))
    ids = list(dict.fromkeys(found["result"]))
    if any(
        not isinstance(i, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", i) for i in ids
    ):
        raise ValueError("Unexpected listing identifier")
    ids = [i for i in ids if i not in seen][:limit]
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
                or (divine_only and price.get("currency") not in ("divine", "div"))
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
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--service", help="Authorized API root including version prefix"
    )
    target.add_argument(
        "--ggg", action="store_true", help="Use GGG PoE 2 Trade with permission"
    )
    p.add_argument("--user-agent", default=os.getenv("MARKET_AGENT"))
    p.add_argument("--limit", type=int, choices=range(1, 101), metavar="1-100")
    p.add_argument("--projectile-level", type=int, choices=range(1, 21), metavar="N")
    p.add_argument("--divine-only", action="store_true")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview without sending requests or writing data",
    )
    p.add_argument("--league", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--sort", choices=["indexed", "price"], default="indexed")
    p.add_argument("--log", type=Path, default=Path("private/observed.jsonl"))
    a = p.parse_args()
    root = GGG_ROOT if a.ggg else a.service
    limit = a.limit or (10 if a.ggg else 100)
    if a.dry_run:
        path, query = search_request(
            a.league, a.base, a.sort, a.divine_only, a.projectile_level
        )
        print(
            json.dumps(
                dict(url=root.rstrip("/") + path, payload=query, max_ids=limit),
                indent=2,
            )
        )
        return
    if not a.user_agent or not a.user_agent.strip():
        p.error("Set MARKET_AGENT or --user-agent to the approved application identity")
    cache = Path("private/fx")
    a.log.parent.mkdir(parents=True, exist_ok=True)
    history = load(a.log, cache) if a.log.exists() else []
    monitor = Monitor(history, a.league, a.base, cache)
    client = Client(root, a.user_agent)
    count = 0
    for record in records(
        client,
        a.league,
        a.base,
        monitor.ids,
        a.sort,
        limit,
        a.divine_only,
        a.projectile_level,
    ):
        try:
            print(json.dumps(monitor.accept(record, a.log)), flush=True)
            count += 1
        except (ValueError, KeyError, FileNotFoundError, InvalidOperation) as exc:
            print("Skipped", record["id"], str(exc))
    print(count, "new observations")


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        raise SystemExit(
            f"Trade service returned HTTP {exc.code}. Stopped. Check authorized access and retry policy."
        ) from None
