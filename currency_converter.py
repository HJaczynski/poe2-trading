"""Direct volume ratios from the previous completed hour only."""

import json
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

PREFIX = "Metadata/Items/Currency/"
DIV = PREFIX + "CurrencyModValues"
CODES = {
    "divine": DIV,
    "div": DIV,
    "exalted": PREFIX + "CurrencyAddModToRare",
    "chaos": PREFIX + "CurrencyRerollRare",
}


@lru_cache(maxsize=24)
def rates(path, hour):
    data = json.loads(path.read_text(encoding="utf8"))
    if data["next_change_id"] != hour + 3600:
        raise ValueError("Mismatched exchange hour")
    out = {}
    for m in data["markets"]:
        pair = m["market_pair"]
        if DIV in pair and len(pair) == 2:
            other = next(c for c in pair if c != DIV)
            v = m["volume_traded"]
            if v[DIV] > 0 and v[other] > 0:
                out[m["league"], other] = Decimal(v[DIV]) / Decimal(v[other])
    return out


def convert(amount, currency, league, ts, cache=Path("private/fx")):
    value = Decimal(str(amount))
    if not value.is_finite() or value <= 0:
        raise ValueError("Invalid price")
    code = CODES.get(currency, currency)
    if code != DIV:
        hour = (ts // 3600 - 1) * 3600
        ratio = rates(Path(cache) / f"{hour}.json", hour).get((league, code))
        if ratio is None:
            raise ValueError(f"No direct rate for {currency} in {league} at {hour}")
        value *= ratio
    units = int((value * 100).to_integral_value(rounding=ROUND_HALF_UP))
    if units < 1:
        raise ValueError("Below wallet precision")
    return units
