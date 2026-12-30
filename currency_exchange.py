"""Fetch completed UTC hours from the public GGG currency exchange."""

import argparse
import json
from pathlib import Path
from time import sleep, time
from urllib.request import Request, urlopen

URL = "https://web.poecdn.com/api/currency-exchange/poe2/"


def download(start, hours, directory, user_agent):
    if (
        start % 3600
        or start <= 0
        or not 1 <= hours <= 24
        or start + hours * 3600 > time()
    ):
        raise ValueError("Request 1–24 completed hours starting on a UTC hour")
    directory.mkdir(parents=True, exist_ok=True)
    for hour in range(start, start + hours * 3600, 3600):
        path = directory / f"{hour}.json"
        if path.exists():
            continue
        req = Request(URL + str(hour), headers={"User-Agent": user_agent})
        with urlopen(req, timeout=30) as response:
            data = json.load(response)
        if data["next_change_id"] != hour + 3600 or not isinstance(
            data["markets"], list
        ):
            raise ValueError("Missing hour or end of available history")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf8")
        tmp.replace(path)
        print(path, len(data["markets"]), "markets")
        if hour + 3600 < start + hours * 3600:
            sleep(2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("start", type=int)
    p.add_argument("--hours", type=int, default=1)
    p.add_argument("--cache", type=Path, default=Path("private/fx"))
    p.add_argument("--user-agent", required=True)
    a = p.parse_args()
    download(a.start, a.hours, a.cache, a.user_agent)
