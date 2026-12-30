"""Read supplied English rare ring text or trade-shaped JSON without seller data."""

import json
from datetime import datetime

from currency_converter import convert


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Timezone required")
    return int(dt.timestamp())


def copied(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    idx = lines.index("Rarity: Rare")
    if "Unidentified" in lines:
        raise ValueError("Unidentified item")
    level = next(i for i, s in enumerate(lines) if s.startswith("Item Level:"))
    return dict(
        baseType=lines[idx + 2],
        ilvl=int(lines[level].split(":")[1]),
        corrupted="Corrupted" in lines,
        explicitMods=[
            s.removesuffix(" (implicit)")
            for s in lines[level + 1 :]
            if s not in ("--------", "Corrupted")
        ],
    )


def parse(r, cache):
    raw = r["item"]
    item = copied(raw) if isinstance(raw, str) else raw
    league = r.get("league") or item.get("league")
    base = item["baseType"].strip()
    if (
        not league
        or not base.endswith("Ring")
        or item.get("identified") is False
        or item.get("rarity", "Rare") != "Rare"
        or item.get("frameType", 2) != 2
    ):
        raise ValueError("Expected identified rare ring with league")
    if item.get("league", league) != league:
        raise ValueError("League mismatch")
    ts = timestamp(r["observed_at"])
    price = r["listing"]["price"]
    key = str(r["id"]).strip()
    if not key or r["id"] is None or price.get("type") == "~note":
        raise ValueError("Missing id or invalid price")
    end = timestamp(r["ended_at"]) if r.get("ended_at") else None
    if end is not None and end < ts:
        raise ValueError("Listing ended before observation")
    tracked = timestamp(r["tracked_until"]) if r.get("tracked_until") else end
    if tracked is not None and tracked < ts:
        raise ValueError("Invalid tracking interval")
    return dict(
        id=key,
        ts=ts,
        end=end,
        tracked=tracked,
        league=league,
        base=base,
        item=item,
        price=convert(price["amount"], price["currency"], league, ts, cache),
    )


def load(path, cache):
    with open(path, encoding="utf-8-sig") as stream:
        return [parse(json.loads(line), cache) for line in stream if line.strip()]
