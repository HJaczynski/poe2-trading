import sqlite3
import unittest
from decimal import Decimal
from unittest.mock import Mock

from gold_rings import LEAGUE, match, search, simulate


def listing(key="a", price=5, **overrides):
    return {"id": key, "item": {"baseType": "Gold Ring", "frameType": 0, "ilvl": 80, **overrides},
            "listing": {"price": {"currency": "exalted", "amount": price}}}


class RingTests(unittest.TestCase):
    def test_exact_cap_and_currency(self):
        self.assertEqual(match(listing(), LEAGUE), Decimal(5))
        for price in ("5.001", "NaN", 0, -1, None):
            self.assertIsNone(match(listing(price=price), LEAGUE))
        other = listing()
        other["listing"]["price"]["currency"] = "divine"
        self.assertIsNone(match(other, LEAGUE))

    def test_item_level(self):
        for level in (79, None, "80", False):
            self.assertIsNone(match(listing(ilvl=level), LEAGUE))
        for level in (80, 81):
            self.assertEqual(match(listing(ilvl=level), LEAGUE), Decimal(5))
        missing = listing()
        del missing["item"]["ilvl"]
        self.assertIsNone(match(missing, LEAGUE))

    def test_rarity(self):
        for entry in [None, listing(frameType=2), listing(frameType=None),
                      listing(rarity="Magic"), listing(league="Other"), listing(baseType="Iron Ring")]:
            self.assertIsNone(match(entry, LEAGUE))

    def test_first_batch(self):
        client = Mock()
        client.request.side_effect = [
            {"id": "test", "result": ["a", "b", "c"]},
            {"result": [None, listing(), listing(), listing("b", 2), listing("c", 7), listing("d")]},
        ]
        self.assertEqual(search(client, LEAGUE), [("b", Decimal(2)), ("a", Decimal(5))])
        self.assertEqual(client.request.call_count, 2)

    def test_paper_count(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        choices = [("a", Decimal(2)), ("b", Decimal(5))]
        self.assertEqual(simulate(db, LEAGUE, choices, 1), choices[:1])
        self.assertEqual(simulate(db, LEAGUE, choices, 1), choices[1:])
        self.assertFalse(simulate(db, LEAGUE, choices, 1))
