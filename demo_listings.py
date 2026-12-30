"""Turn fictional values into fictional asks. No network or player data."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from market import read


def demo():
    for i, r in enumerate(read("examples/sales.csv")):
        t = datetime(2025, 9, 1, tzinfo=timezone.utc) + timedelta(minutes=30 * i)
        price = float(r["sold_div"]) * (0.25 if i % 23 == 0 else 1)
        yield dict(
            id=f"demo-{i}",
            league="Synthetic",
            observed_at=t.isoformat(),
            tracked_until=(t + timedelta(hours=72)).isoformat(),
            ended_at=(t + timedelta(hours=i % 48 + 1)).isoformat() if i % 4 else None,
            listing=dict(price=dict(amount=round(price, 2), currency="divine")),
            item=dict(
                baseType="Demo Ring",
                ilvl=80,
                explicitMods=[
                    f"+{r['life']} to maximum Life",
                    f"+{r['intelligence']} to Intelligence",
                    *[
                        f"+{r[k + '_res']}% to {k.title()} Resistance"
                        for k in ("fire", "cold", "lightning", "chaos")
                    ],
                ],
            ),
        )


if __name__ == "__main__":
    Path("private").mkdir(exist_ok=True)
    with open("private/demo.jsonl", "w", encoding="utf8") as f:
        for record in demo():
            print(json.dumps(record), file=f)
