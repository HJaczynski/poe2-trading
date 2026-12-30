"""Explicit feature allowlist. No prices, IDs, seller details or outcomes."""

import re
from collections import Counter

STATS = {
    "to maximum Life": "life",
    "to Intelligence": "int",
    "to Dexterity": "dex",
    "to Strength": "str",
    "to maximum Mana": "mana",
    "increased Rarity of Items found": "rarity",
    "to Fire Resistance": "fire",
    "to Cold Resistance": "cold",
    "to Lightning Resistance": "lightning",
    "to Chaos Resistance": "chaos",
    "to all Elemental Resistances": "allres",
    "to all Attributes": "attributes",
    "increased Attack Speed": "speed",
}


def modifier_lines(raw, kind):
    """Normalize display text without turning arbitrary JSON into model features."""
    if raw is None:
        return
    if isinstance(raw, (str, dict)):
        raw = [raw]
    if not isinstance(raw, list):
        raise ValueError(f"Unsupported {kind} container: {type(raw).__name__}")
    for i, entry in enumerate(raw):
        if entry is None:
            continue
        if isinstance(entry, dict):
            entry = next(
                (
                    entry[k]
                    for k in ("text", "string", "description", "value", "mod")
                    if isinstance(entry.get(k), str) and entry[k].strip()
                ),
                None,
            )
            if entry is None:
                raise ValueError(f"Missing display text in {kind}[{i}]")
        if isinstance(entry, list) and all(isinstance(part, str) for part in entry):
            entry = " ".join(entry)
        if not isinstance(entry, str):
            raise ValueError(f"Unsupported {kind}[{i}]: {type(entry).__name__}")
        for line in entry.splitlines():
            if line.strip():
                yield line.strip()


def features(row):
    item = row["item"]
    f = Counter(
        {"ilvl": int(item["ilvl"]), "corrupted": int(item.get("corrupted", False))}
    )
    for side in ("Prefixes", "Suffixes"):
        n = int(item.get("open" + side, -1))
        if not -1 <= n <= 3:
            raise ValueError("Invalid affix count")
        f["open" + side] = n
    for kind in (
        "implicitMods",
        "explicitMods",
        "enchantMods",
        "craftedMods",
        "fracturedMods",
    ):
        lines = list(modifier_lines(item.get(kind), kind))
        f[kind] = len(lines)
        for line in lines:
            m = re.fullmatch(r"[+]?(\d+)%? (.+)", line)
            if m and m[2] in STATS:
                f[STATS[m[2]]] += int(m[1])
            else:
                f["unknown"] += 1
                f["mod:" + re.sub(r"\d+(?:\.\d+)?", "#", line)] += 1
    for mod in item.get("extended", {}).get("mods", {}).get("explicit", []):
        tier = mod.get("tier")
        if tier:
            f["tier:" + str(tier)] += 1
            if mod.get("name"):
                f[f"affix:{mod['name']}:{tier}"] += 1
    f["elemental"] = sum(f[k] for k in ("fire", "cold", "lightning")) + 3 * f["allres"]
    f["life_res"] = f["life"] * f["elemental"]
    return dict(f)
