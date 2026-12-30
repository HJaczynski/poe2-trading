"""Chronological expanding-window replay of supplied asks. No real orders."""

import argparse
import json
from html import escape
from pathlib import Path
from statistics import mean

from item_parser import load
from liquidity import disappearance
from market import PaperWallet, cents, strong
from valuation import LEVELS, AskingModel


def replay(rows, budget=2000, folds=3, cap=500, margin=100, discount=35):
    rows = sorted(rows, key=lambda r: r["ts"])
    if len({(r["league"], r["base"]) for r in rows}) != 1:
        raise ValueError("Supply a single league and ring base")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Use one observation per listing ID")
    times = sorted({r["ts"] for r in rows})
    if folds < 1 or folds > 20 or len(times) < folds + 1:
        raise ValueError("Need distinct times for 1–20 folds and initial training")
    bounds = [times[len(times) * i // (folds + 1)] for i in range(1, folds + 1)] + [
        times[-1] + 1
    ]
    wallet = PaperWallet(":memory:", budget)
    decisions = []
    for fold, (start, stop) in enumerate(zip(bounds, bounds[1:]), 1):
        history = [r for r in rows if r["ts"] < start]
        if len(history) < 100:
            raise ValueError("First training window needs at least 100 listings")
        batch = [r for r in rows if start <= r["ts"] < stop]
        prob = disappearance(history, start)
        model = AskingModel(history)
        for row, pred in zip(batch, model.predict(batch)):
            ask = row["price"]
            low = min(pred["quantiles"][0], pred["comparable"])
            action = "skip"
            if pred["unseen"]:
                action = "unseen feature"
            elif strong(ask, low, cap, margin, discount):
                action = wallet.buy(row["id"], ask, low, pred["quantiles"][2])
            decisions.append(
                dict(
                    id=row["id"],
                    ask=ask,
                    fold=fold,
                    train_until=start,
                    disappearance24h=prob,
                    action=action,
                    cash=wallet.cash,
                    **pred,
                )
            )
    wallet.db.close()
    return dict(
        league=rows[0]["league"],
        base=rows[0]["base"],
        budget=budget,
        spent=budget - decisions[-1]["cash"],
        purchases=sum(d["action"] == "paper bought" for d in decisions),
        mae_div=mean(abs(d["quantiles"][2] - d["ask"]) for d in decisions) / 100,
        below={
            str(q): mean(d["ask"] < d["quantiles"][i] for d in decisions)
            for i, q in enumerate(LEVELS)
        },
        decisions=decisions,
    )


def report(result):
    body = []
    for d in result["decisions"]:
        p = d["disappearance24h"]
        cells = [
            d["fold"],
            d["id"],
            *[f"{v / 100:.2f}" for v in [d["ask"], *d["quantiles"], d["comparable"]]],
            "unknown" if p is None else f"{p:.1%}",
            d["action"],
            f"{d['cash'] / 100:.2f}",
        ]
        body.append(
            "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in cells) + "</tr>"
        )
    return f"""<!doctype html><meta charset="utf-8"><title>Asking price replay</title>
<style>body{{background:#10171d;color:#eef3f6;font:15px system-ui;margin:4%}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{border-bottom:1px solid #344049;text-align:right;padding:10px}}th,b{{color:#8ae3cc}}</style>
<b>PAPER REPLAY · {escape(result["league"])}</b><h1>{escape(result["base"])}</h1>
<p>{result["purchases"]} simulated buys · {result["spent"] / 100:.2f} div spent · median ask MAE {result["mae_div"]:.2f} div</p>
<p>All prices in Divines. Exit estimates describe historical listing disappearance across the cohort, including withdrawals. No resale proceeds are assumed.</p>
<table><thead><tr>{"".join("<th>" + v + "</th>" for v in "Fold ID Ask Q10 Q25 Q50 Q75 Q90 Comps Exit-24h Decision Cash".split())}</tr></thead>
<tbody>{"".join(body)}</tbody></table>"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input")
    p.add_argument("--cache", type=Path, default=Path("private/fx"))
    p.add_argument("--folds", type=int, default=3)
    p.add_argument("--budget", type=cents, default=2000)
    p.add_argument("--cap", type=cents, default=500)
    p.add_argument("--margin", type=cents, default=100)
    p.add_argument(
        "--discount", type=int, choices=range(1, 100), metavar="PERCENT", default=35
    )
    args = p.parse_args()
    result = replay(
        load(args.input, args.cache),
        args.budget,
        args.folds,
        args.cap,
        args.margin,
        args.discount,
    )
    Path("private").mkdir(exist_ok=True)
    Path("private/replay.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )
    Path("private/replay.html").write_text(report(result), encoding="utf8")
    print({k: v for k, v in result.items() if k != "decisions"})
