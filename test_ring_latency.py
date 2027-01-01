import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from ring_latency import LEAGUE, age, manual, measure


class TimingTests(unittest.TestCase):
    def test_age(self):
        now = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
        self.assertEqual(age("2026-12-31T12:59:58+01:00", now), 2000)
        self.assertEqual(age("2026-12-31T11:59:59Z", now), 1000)
        for value in (None, "bad", "2027-01-01T00:00:00Z", "2026-12-30"):
            self.assertIsNone(age(value, now))

    def test_read_only(self):
        client = Mock()
        client.request.side_effect = [
            {"id":"query", "result":["a"]},
            {"result":[{"id":"a","item":{"frameType":0,"ilvl":82,"baseType":"Gold Ring"},
                        "listing":{"price":{"currency":"exalted","amount":5}}}]},
        ]
        with patch("ring_latency.time.perf_counter",side_effect=[0,0,.1,.11,.21,.23]):
            sample,_=measure(client, LEAGUE)
        self.assertEqual(sample["scan_ms"],230)
        self.assertEqual(sample["search_ms"],100)
        self.assertEqual(sample["fetch_ms"],100)
        self.assertEqual(sample["matches"][0]["id"],"a")
        self.assertEqual(sample["matches"][0]["ilvl"],82)
        filters=client.request.call_args_list[0].args[2]["query"]["filters"]
        self.assertEqual(filters["type_filters"]["filters"]["ilvl"], {"min":80})
        self.assertNotIn("manual",sample)
        self.assertEqual([x.args[0] for x in client.request.call_args_list],["search","fetch"])
        self.assertEqual(client.request.call_args_list[0].args[2]["sort"],{"indexed":"desc"})

    def test_manual(self):
        for result,expected in [("m",None),("",3000)]:
            sample={"matches":[{"id":"a"}]}
            with patch("builtins.input",side_effect=["",result,"1"]), patch("ring_latency.time.perf_counter",side_effect=[1,3]):
                manual(sample,0)
            self.assertEqual(sample["manual"]["ready_to_confirmation_ms"],expected)
            self.assertEqual(sample["manual"]["attempt_ms"],2000)
