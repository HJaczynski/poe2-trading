"""One read-only Gold Ring search. Optional simulated purchases, no game inputs."""
import argparse
import os
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode

from search_feed import GGG_ROOT, Client

LEAGUE = "Conquerors of Wraeclast"
CAP = 5
MIN_ILVL = 80


def match(entry, league):
    if not isinstance(entry, dict):
        return None
    item, listing = entry.get("item"), entry.get("listing")
    if not isinstance(item, dict) or not isinstance(listing, dict):
        return None
    if item.get("baseType") != "Gold Ring" or item.get("league", league) != league:
        return None
    if type(item.get("ilvl")) is not int or item["ilvl"] < MIN_ILVL:
        return None
    frame = item.get("frameType")
    rarity = item.get("rarity")
    if frame is None and rarity is None:
        return None
    if frame is not None and (type(frame) is not int or frame != 0):
        return None
    if rarity is not None and rarity != "Normal":
        return None
    price = listing.get("price")
    if not isinstance(price, dict) or price.get("currency") != "exalted":
        return None
    try:
        amount = Decimal(str(price.get("amount")))
    except InvalidOperation:
        return None
    if not amount.is_finite() or not 0 < amount <= CAP:
        return None
    return amount


def search(client, league, *, newest=False):
    path = "/search/poe2/" + quote(league, safe="")
    payload = {
        "query": {
            "type": "Gold Ring",
            "filters": {
                "type_filters": {"filters": {"rarity": {"option": "normal"}, "ilvl": {"min": MIN_ILVL}}},
                "trade_filters": {"filters": {"price": {"option": "exalted", "max": CAP}}},
            },
        },
        "sort": {"indexed": "desc"} if newest else {"price": "asc"},
    }
    result = client.request("search", path, payload)
    ids = list(dict.fromkeys(result["result"]))[:10]
    if not all(isinstance(i, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", i) for i in ids):
        raise ValueError("Invalid listing identifier")
    query = result["id"]
    print("Review in browser:", "https://www.pathofexile.com/trade2" + path + "/" + quote(query, safe=""))
    if not ids:
        return []
    endpoint = "/fetch/" + ",".join(ids) + "?" + urlencode({"query": query})
    batch = client.request("fetch", endpoint)
    matches = {}
    for entry in batch["result"]:
        amount = match(entry, league)
        if amount is not None and entry.get("id") in ids:
            matches[entry["id"]] = amount
    return sorted(matches.items(), key=lambda pair: pair[1])


def simulate(db, league, matches, count):
    """Apply a per-run paper count limit and persist simulated fills."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS paper_rings (
            league TEXT, listing TEXT, exalts TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (league, listing))""")
        fills = []
        for key, amount in matches:
            if len(fills) >= count:
                break
            if not amount.is_finite() or not 0 < amount <= CAP:
                continue
            inserted = db.execute(
                "INSERT OR IGNORE INTO paper_rings(league,listing,exalts) VALUES (?,?,?)",
                (league, key, str(amount)),
            )
            if inserted.rowcount:
                fills.append((key, amount))
    return fills


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--league", default=LEAGUE)
    parser.add_argument("--user-agent", default=os.environ.get("MARKET_AGENT"))
    parser.add_argument("--paper-count", type=int, choices=range(11), default=0,
                        help="Simulate up to N purchases this run (0 by default)")
    args = parser.parse_args()
    if not args.user_agent:
        parser.error("Set MARKET_AGENT to your approved application identity")
    matches = search(Client(GGG_ROOT, args.user_agent), args.league)
    print(f"{len(matches)} verified matches in the first batch")
    for key, amount in matches:
        print(f"{key}  {amount} ex")
    if args.paper_count:
        Path("private").mkdir(exist_ok=True)
        db = sqlite3.connect("private/gold_rings.db")
        try:
            fills = simulate(db, args.league, matches, args.paper_count)
        finally:
            db.close()
        print(f"Simulated {len(fills)} purchases for {sum(v for _, v in fills)} ex")
    print("No game currency spent.")


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        raise SystemExit(f"Trade service returned HTTP {exc.code}. Stopped.") from None
