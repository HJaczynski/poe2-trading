"""Seeded fictional prices for a reproducible smoke test."""
import csv
import random
from market import FEATURES

rng = random.Random(42)
with open("examples/sales.csv", "w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow([*FEATURES, "sold_div"])
    for _ in range(800):
        x = [rng.randint(0, limit) for limit in (120, 45, 45, 45, 35, 40)]
        price = 0.4 + x[0]**2 / 2400 + sum(x[1:4])/30 + x[4]/10 + x[5]/25
        writer.writerow([*x, round(price * rng.uniform(.84, 1.16), 2)])
