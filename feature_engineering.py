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
        lines = item.get(kind, [])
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
