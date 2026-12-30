"""Review supplied rare-ring observations as they arrive. No network or orders."""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from decimal import InvalidOperation
from pathlib import Path

from catboost import CatBoostError
from feature_engineering import features
from item_parser import load, parse
from market import strong
from valuation import AskingModel


class Monitor:
    def __init__(self, history, league, base, cache):
        self.cache = cache
        self.cohort = league, base
        self.rows = []
        self.ids = set()
        self.model = None
        self.trained = 0
        for row in history:
            self.check(row)
            self.rows.append(row)
            self.ids.add(row["id"])

    def check(self, row):
        if (row["league"], row["base"]) != self.cohort:
            raise ValueError("Wrong league or base")
        if row["id"] in self.ids:
            raise ValueError("Duplicate listing")
        if self.rows and row["ts"] < self.rows[-1]["ts"]:
            raise ValueError("Out-of-order observation")
        features(row)

    def accept(self, record, log):
        row = parse(record, self.cache)
        self.check(row)
        result = dict(id=row["id"], ask_div=row["price"] / 100, action="collecting")
        n = len(self.rows)
        while n and self.rows[n - 1]["ts"] == row["ts"]:
            n -= 1
        result["earlier"] = n
        if n >= 100:
            if self.model is None or n >= self.trained + 25:
                try:
                    self.model = AskingModel(self.rows[:n])
                    self.trained = n
                except CatBoostError as exc:
                    self.model = None
                    result["reason"] = str(exc)
        if self.model is not None:
            pred = next(self.model.predict([row]))
            low = pred["quantiles"][0]
            comp = pred["comparable"]
            action = "skip"
            if pred["unseen"]:
                action = "unseen feature"
            elif strong(row["price"], min(low, comp)):
                action = "review"
            result.update(
                action=action,
                q10_div=low / 100,
                median_div=pred["quantiles"][2] / 100,
                comps_div=comp / 100,
                trained=self.trained,
            )
        # Preserve only inputs used by the local replay, never the listing account.
        allowed = (
            "baseType",
            "ilvl",
            "corrupted",
            "explicitMods",
            "implicitMods",
            "craftedMods",
            "fracturedMods",
            "enchantMods",
            "openPrefixes",
            "openSuffixes",
        )
        item = {k: row["item"][k] for k in allowed if k in row["item"]}
        mods = row["item"].get("extended", {}).get("mods", {}).get("explicit", [])
        if mods:
            item["extended"] = {
                "mods": {
                    "explicit": [
                        {k: m[k] for k in ("tier", "name") if k in m} for m in mods
                    ]
                }
            }
        saved = dict(
            id=row["id"],
            league=row["league"],
            observed_at=record["observed_at"],
            item=item,
            listing={"price": {"amount": result["ask_div"], "currency": "divine"}},
        )
        with log.open("a", encoding="utf8") as f:
            print(json.dumps(saved, allow_nan=False), file=f)
        self.rows.append(row)
        self.ids.add(row["id"])
        return result


def follow(path):
    with path.open("rb") as stream:
        while True:
            start = stream.tell()
            line = stream.readline()
            if line.endswith(b"\n"):
                yield line.decode("utf8", errors="replace")
            else:
                stream.seek(start)
                time.sleep(0.25)


def paste(league):
    while True:
        key = input("Listing ID (blank exits): ").strip()
        if not key:
            return
        amount = input("Ask in Divines: ")
        print("Paste English item text, then enter a single dot on its own line.")
        lines = list(iter(input, "."))
        yield json.dumps(
            dict(
                id=key,
                league=league,
                item="\n".join(lines),
                observed_at=datetime.now(timezone.utc).isoformat(),
                listing={"price": {"amount": amount, "currency": "divine"}},
            )
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--league", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--log", type=Path, default=Path("private/observed.jsonl"))
    p.add_argument("--cache", type=Path, default=Path("private/fx"))
    p.add_argument("--follow", type=Path, help="Existing append-only JSONL input")
    args = p.parse_args()
    args.log.parent.mkdir(parents=True, exist_ok=True)
    if args.follow and (
        args.log.resolve() == args.follow.resolve()
        or (args.log.exists() and args.log.samefile(args.follow))
    ):
        p.error("Use separate input and log files")
    history = load(args.log, args.cache) if args.log.exists() else []
    monitor = Monitor(history, args.league, args.base, args.cache)
    source = follow(args.follow) if args.follow else paste(args.league)
    try:
        for line in source:
            try:
                record = json.loads(line)
                if str(record["id"]).strip() in monitor.ids:
                    print("Duplicate skipped", file=sys.stderr)
                    continue
                print(json.dumps(monitor.accept(record, args.log)), flush=True)
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                IndexError,
                StopIteration,
                InvalidOperation,
                FileNotFoundError,
            ) as e:
                print(f"Skipped record: {e}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        pass


if __name__ == "__main__":
    main()
