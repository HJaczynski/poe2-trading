import io
import json
import unittest
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backtesting import replay, report
from currency_converter import CODES, DIV, convert
from currency_exchange import download
from demo_listings import demo
from feature_engineering import features
from item_parser import parse
from liquidity import disappearance


class Pipeline(unittest.TestCase):
    def test_fx(self):
        ex = CODES["exalted"]
        snapshot = dict(
            next_change_id=7200,
            markets=[
                dict(league="A", market_pair=[ex, DIV], volume_traded={ex: 400, DIV: 2})
            ],
        )
        with (
            TemporaryDirectory() as tmp,
            patch(
                "currency_exchange.urlopen",
                return_value=io.BytesIO(json.dumps(snapshot).encode()),
            ) as get,
        ):
            directory = Path(tmp)
            for _ in range(2):
                download(3600, 1, directory, "test")
            get.assert_called_once()
            self.assertEqual(convert(100, "exalted", "A", 7300, directory), 50)
            with self.assertRaises(ValueError):
                convert(100, "exalted", "B", 7300, directory)
            with self.assertRaises(FileNotFoundError):
                convert(100, "exalted", "A", 10800, directory)
            with self.assertRaises(ValueError):
                convert(0, "divine", "A", 7300, directory)

    def test_paste(self):
        r = next(demo())
        r["item"] = (
            "Item Class: Rings\nRarity: Rare\nDream Coil\nGold Ring\n--------\nItem Level: 80\n--------\n+50 to maximum Life\n+10% to all Elemental Resistances (implicit)\nCorrupted"
        )
        item = parse(r, None)
        self.assertEqual(features(item)["life_res"], 1500)
        self.assertEqual(features(item)["corrupted"], 1)
        item["item"].update(
            openPrefixes=2, extended=dict(mods=dict(explicit=[dict(tier="P3")]))
        )
        self.assertEqual(features(item)["tier:P3"], 1)
        self.assertEqual(features(item)["openPrefixes"], 2)
        r["observed_at"] = "2025-01-01"
        with self.assertRaises(ValueError):
            parse(r, None)

    def test_censoring(self):
        data = [dict(ts=1, end=10, tracked=10), dict(ts=1, end=9999, tracked=9999)]
        self.assertEqual(disappearance(data, 4000, 1), 0.5)
        self.assertIsNone(disappearance(data, 50, 1))
        data[1].update(tracked=None, end=None)
        self.assertIsNone(disappearance(data, 4000, 1))

    def test_replay(self):
        rows = [parse(r, None) for r in islice(demo(), 220)]
        rows[-1]["id"] = "<script>"
        res = replay(rows, folds=1, budget=300)
        self.assertLessEqual(res["spent"], 300)
        self.assertNotIn("<script>", report(res))
        self.assertEqual(len(res["decisions"]), 110)
        for d in res["decisions"]:
            self.assertEqual(sorted(d["quantiles"]), d["quantiles"])
            self.assertEqual(len(d["neighbors"]), 50)
            self.assertTrue(all(int(n.split("-")[1]) < 110 for n in d["neighbors"]))
        with self.assertRaises(ValueError):
            replay(rows + [rows[0]])
        with self.assertRaises(ValueError):
            replay(rows + [dict(rows[0], id="extra", league="other")])
