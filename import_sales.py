"""Normalize confirmed sales from one comparable market."""

import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
from market import FEATURES, read, vector, cents


def normalize(records):
    seen = set()
    cohort = None
    rows = []
    for row in records:
        key = row["sale_id"].strip()
        group = (row["league"].strip(), row["base"].strip())
        if not key or key in seen or not all(group) or group != (cohort or group):
            raise ValueError(
                "Expected distinct sale IDs and a single nonempty league and base"
            )
        seen.add(key)
        cohort = group
        date = datetime.fromisoformat(row["sold_at"])
        if date.utcoffset() is None:
            raise ValueError("Include a timezone in sold_at")
        rows.append(
            (
                date.astimezone(timezone.utc),
                [*vector(row), cents(row["sold_div"]) / 100],
            )
        )
    if len(rows) < 125:
        raise ValueError("At least 125 completed sales required")
    return [values for _, values in sorted(rows, key=lambda pair: pair[0])]


if __name__ == "__main__":
    data = normalize(read(sys.argv[1]))
    Path("private").mkdir(exist_ok=True)
    with open("private/sales.csv", "w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow([*FEATURES, "sold_div"])
        writer.writerows(data)
    print(f"Saved {len(data)} sales to private/sales.csv")
