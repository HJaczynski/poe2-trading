"""Kaplan–Meier disappearance probability with administrative censoring."""

from collections import Counter


def disappearance(rows, cutoff, hours=24):
    durations = Counter()
    events = Counter()
    for r in rows:
        if r["ts"] >= cutoff:
            continue
        if r["tracked"] is None:
            return None
        observed = r["end"] is not None and r["end"] < cutoff
        t = (r["end"] if observed else min(cutoff, r["tracked"])) - r["ts"]
        durations[t] += 1
        if observed:
            events[t] += 1
    risk = sum(durations.values())
    survival = 1.0
    for t in sorted(durations):
        if t > hours * 3600:
            return 1 - survival
        survival *= 1 - events[t] / risk
        risk -= durations[t]
        if t == hours * 3600 or survival == 0:
            return 1 - survival
    return None
