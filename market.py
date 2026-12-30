"""Offline rare-ring valuation and paper execution. All prices in Divine Orbs."""
import argparse
import csv
import math
import sqlite3
from decimal import Decimal
from statistics import mean

from sklearn.ensemble import GradientBoostingRegressor

FEATURES = ("life", "fire_res", "cold_res", "lightning_res", "chaos_res", "intelligence")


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
    def __init__(self, sales):
        x = [vector(row) for row in sales]
        y = [cents(row["sold_div"]) for row in sales]
        if len(y) < 100:
            raise ValueError("Supply at least 100 comparable sales")
        self.ranges = [(min(col), max(col)) for col in zip(*x)]
        self.models = [
            GradientBoostingRegressor(loss="quantile", alpha=q, random_state=42,
                                      min_samples_leaf=8).fit(x, y)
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
        self.db.execute("CREATE TABLE IF NOT EXISTS wallet(id INTEGER PRIMARY KEY, cash INTEGER)")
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
            if self.db.execute("SELECT 1 FROM purchases WHERE listing=?", (listing,)).fetchone():
                return "duplicate"
            if ask > self.cash:
                return "insufficient funds"
            self.db.execute("INSERT INTO purchases(listing,paid,low,median) VALUES(?,?,?,?)",
                            (listing, ask, low, median))
            self.db.execute("UPDATE wallet SET cash=cash-? WHERE id=1", (ask,))
            return "paper bought"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sales", default="examples/sales.csv")
    p.add_argument("--listings", default="examples/listings.csv")
    p.add_argument("--wallet", help="SQLite paper wallet. Omit for valuation only.")
    p.add_argument("--budget", default="20")
    p.add_argument("--cap", default="5")
    p.add_argument("--margin", default="1")
    p.add_argument("--discount", type=int, choices=range(1, 100), metavar="PERCENT", default=35)
    args = p.parse_args()
    sales = list(read(args.sales))
    split = len(sales) * 4 // 5
    model = Valuation(sales[:split])
    errors, below = [], []
    for row in sales[split:]:
        pred = model.predict(row)
        if pred:
            actual = cents(row["sold_div"])
            errors.append(abs(actual - pred[1]) / 100)
            below.append(actual < pred[0])
    if not errors:
        p.error("No supported validation examples")
    print(f"Holdout n={len(errors)}/{len(sales)-split} MAE={mean(errors):.2f} div "
          f"below lower estimate={mean(below):.1%}")
    model = Valuation(sales)
    wallet = PaperWallet(args.wallet, cents(args.budget)) if args.wallet else None
    for row in read(args.listings):
        key = row["id"].strip()
        ask = cents(row["ask_div"])
        pred = model.predict(row)
        if not pred:
            print(key, "outside training range")
            continue
        low, median = pred
        action = "skip"
        if strong(ask, low, cents(args.cap), cents(args.margin), args.discount):
            action = wallet.buy(key, ask, low, median) if wallet else "review"
        print(f"{key} ask={ask/100:.2f} low={low/100:.2f} median={median/100:.2f} {action}")
    if wallet:
        print(f"Paper balance {wallet.cash/100:.2f} div")
        wallet.db.close()


if __name__ == "__main__":
    main()
