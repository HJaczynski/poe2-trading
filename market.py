"""Offline rare-ring valuation and paper execution. All prices in Divine Orbs."""

import argparse
import csv
import math
import json
from pathlib import Path
from catboost import CatBoostRegressor
from river.drift import ADWIN
import sqlite3
from decimal import Decimal
from statistics import mean

from sklearn.ensemble import GradientBoostingRegressor

FEATURES = (
    "life",
    "fire_res",
    "cold_res",
    "lightning_res",
    "chaos_res",
    "intelligence",
)


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def vector(row):
    x = [float(row[k]) for k in FEATURES]
    if not all(math.isfinite(v) and v >= 0 for v in x):
        raise ValueError("Expected finite nonnegative stats")
    return x


def cents(value):
    amount = Decimal(str(value)) * 100
    if not amount.is_finite() or amount <= 0 or amount != int(amount):
        raise ValueError("Prices must be positive multiples of 0.01 div")
    return int(amount)


class Valuation:
    def __init__(self, sales, backend="baseline"):
        x = [vector(row) for row in sales]
        y = [cents(row["sold_div"]) for row in sales]
        if len(y) < 100:
            raise ValueError("Supply at least 100 comparable sales")
        self.ranges = [(min(col), max(col)) for col in zip(*x)]
        if backend == "catboost":
            self.models = [
                CatBoostRegressor(
                    loss_function=f"Quantile:alpha={q}",
                    depth=5,
                    iterations=220,
                    learning_rate=0.07,
                    random_seed=42,
                    thread_count=2,
                    verbose=False,
                    allow_writing_files=False,
                ).fit(x, y)
                for q in (0.2, 0.5)
            ]
            return
        self.models = [
            GradientBoostingRegressor(
                loss="quantile", alpha=q, random_state=42, min_samples_leaf=8
            ).fit(x, y)
            for q in (0.2, 0.5)
        ]

    def predict(self, row):
        x = vector(row)
        if any(v < lo or v > hi for v, (lo, hi) in zip(x, self.ranges)):
            return None
        low, median = (int(m.predict([x])[0]) for m in self.models)
        return min(low, median), median


def strong(ask, low, cap=500, margin=100, discount=35):
    return ask <= cap and low - ask >= margin and ask * 100 <= low * (100 - discount)


class PaperWallet:
    def __init__(self, path, budget):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS wallet(id INTEGER PRIMARY KEY, cash INTEGER)"
        )
        self.db.execute("INSERT OR IGNORE INTO wallet VALUES(1,?)", (budget,))
        self.db.execute("""CREATE TABLE IF NOT EXISTS purchases(
            listing TEXT PRIMARY KEY, paid INTEGER, low INTEGER, median INTEGER,
            bought_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

    @property
    def cash(self):
        return self.db.execute("SELECT cash FROM wallet WHERE id=1").fetchone()[0]

    def buy(self, listing, ask, low, median):
        if not listing.strip() or ask <= 0:
            raise ValueError("Invalid order")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute(
                "SELECT 1 FROM purchases WHERE listing=?", (listing,)
            ).fetchone():
                return "duplicate"
            if ask > self.cash:
                return "insufficient funds"
            self.db.execute(
                "INSERT INTO purchases(listing,paid,low,median) VALUES(?,?,?,?)",
                (listing, ask, low, median),
            )
            self.db.execute("UPDATE wallet SET cash=cash-? WHERE id=1", (ask,))
            return "paper bought"


def drift_points(residuals):
    detector = ADWIN(delta=0.002, clock=1)
    points = []
    for i, value in enumerate(residuals, 1):
        detector.update(value)
        if detector.drift_detected:
            points.append(i)
    return points


def evaluate(sales, backend):
    split = len(sales) * 4 // 5
    model = Valuation(sales[:split], backend)
    errors, below, residuals = [], [], []
    for row in sales[split:]:
        actual = cents(row["sold_div"])
        pred = model.predict(row)
        if pred:
            low, median = pred
            errors.append(abs(actual - median) / 100)
            below.append(actual < low)
            residuals.append(actual / (actual + median))
    if not errors:
        raise ValueError("No supported validation examples")
    return dict(
        errors=errors,
        mae=mean(errors),
        below=mean(below),
        alerts=drift_points(residuals),
        total=len(sales) - split,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sales", default="examples/sales.csv")
    p.add_argument("--listings", default="examples/listings.csv")
    p.add_argument("--wallet", help="SQLite paper wallet. Omit for valuation only.")
    p.add_argument("--budget", default="20")
    p.add_argument("--cap", default="5")
    p.add_argument("--margin", default="1")
    p.add_argument(
        "--discount", type=int, choices=range(1, 100), metavar="PERCENT", default=35
    )
    p.add_argument("--model", choices=["baseline", "catboost"], default="baseline")
    p.add_argument("--dashboard", action="store_true")
    args = p.parse_args()
    sales = list(read(args.sales))
    listings = list(read(args.listings))
    for row in listings:
        vector(row)
        cents(row["ask_div"])
        if not row["id"].strip():
            p.error("Missing listing id")
    results = {}
    for backend in ("baseline", "catboost"):
        metrics = evaluate(sales, backend)
        results[backend] = metrics
        print(
            f"{backend} holdout n={len(metrics['errors'])}/{metrics['total']} "
            f"MAE={metrics['mae']:.3f} div below low={metrics['below']:.1%} "
            f"ADWIN alerts={metrics['alerts']}"
        )
    model = Valuation(sales, args.model)
    wallet = PaperWallet(args.wallet, cents(args.budget)) if args.wallet else None
    rows = []
    for row in listings:
        key = row["id"].strip()
        ask = cents(row["ask_div"])
        pred = model.predict(row)
        action = "outside training range"
        low = median = None
        if pred:
            low, median = pred
            action = "skip"
            if strong(ask, low, cents(args.cap), cents(args.margin), args.discount):
                action = wallet.buy(key, ask, low, median) if wallet else "review"
        print(
            key,
            f"ask={ask / 100:.2f}",
            f"low={low / 100:.2f} median={median / 100:.2f}" if pred else "",
            action,
        )
        rows.append([key, ask, low, median, action])
    cash = None
    if wallet:
        cash = wallet.cash
        print(f"Paper balance {cash / 100:.2f} div")
        wallet.db.close()
    if args.dashboard:
        data = dict(
            results=results,
            rows=rows,
            model=args.model,
            cash=cash,
            demo=Path(args.sales).resolve() == Path("examples/sales.csv").resolve(),
            sample=Path(args.listings).resolve()
            == Path("examples/listings.csv").resolve(),
            discount=args.discount,
            cap=cents(args.cap),
            margin=cents(args.margin),
        )
        template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
        Path("dashboard.html").write_text(
            template.replace(
                "__DATA__", json.dumps(data, allow_nan=False).replace("<", r"\u003c")
            ),
            encoding="utf8",
        )
        print("Open dashboard.html")


if __name__ == "__main__":
    main()
