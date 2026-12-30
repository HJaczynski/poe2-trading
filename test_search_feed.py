from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from search_feed import Client, records, wait_seconds


def response(payload):
    r = BytesIO(json.dumps(payload).encode())
    r.headers = {}
    return r


class SearchTests(TestCase):
    def test_batch(self):
        opener = Mock()
        ids = [str(i) for i in range(12)]
        item = dict(
            id="1",
            item={"baseType": "Gold Ring"},
            listing={
                "price": {"amount": 2, "currency": "divine"},
                "account": "private",
            },
        )
        opener.open.side_effect = [
            response(dict(id="a+b", result=ids + ["1"])),
            response(dict(result=[item, item, None])),
            response(dict(result=[])),
        ]
        c = Client("https://example.invalid", "test", opener)
        rows = list(records(c, "A B", "Gold Ring", {"0"}))
        self.assertEqual(len(rows), 1)
        self.assertNotIn("private", json.dumps(rows))
        a, b, d = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual(a.get_method(), "POST")
        self.assertTrue(a.full_url.endswith("/A%20B"))
        self.assertTrue(b.full_url.endswith("/1,2,3,4,5,6,7,8,9,10?query=a%2Bb"))
        self.assertTrue(d.full_url.endswith("/11?query=a%2Bb"))
        self.assertEqual(d.get_method(), "GET")

    def test_rule_windows(self):
        self.assertEqual(
            wait_seconds(
                {
                    "X-Rate-Limit-IP": "5:12:60,15:60:120",
                    "X-Rate-Limit-Ip-State": "5:12:0,6:60:0",
                }
            ),
            12,
        )

    @patch("search_feed.time.sleep")
    def test_retry(self, sleep):
        opener = Mock()
        opener.open.side_effect = [
            HTTPError("test", 429, "busy", {"Retry-After": "15"}, None),
            response({}),
        ]
        Client("https://example.invalid", "test", opener).request("search", "/test")
        self.assertGreater(sleep.call_args.args[0], 14)
        self.assertEqual(opener.open.call_count, 2)

    def test_stop(self):
        opener = Mock()
        opener.open.side_effect = HTTPError("test", 403, "forbidden", {}, None)
        with self.assertRaises(HTTPError):
            Client("https://example.invalid", "test", opener).request("search", "/test")
        self.assertEqual(opener.open.call_count, 1)

    def test_ggg_preview(self):
        import sys
        from search_feed import main

        with (
            patch.object(
                sys,
                "argv",
                [
                    "search_feed.py",
                    "--ggg",
                    "--league",
                    "A B",
                    "--base",
                    "Gold Ring",
                    "--dry-run",
                ],
            ),
            patch("search_feed.build_opener") as op,
            patch("builtins.print") as out,
        ):
            main()
            op.assert_not_called()
            info = json.loads(out.call_args.args[0])
            self.assertEqual(info["max_ids"], 10)
            self.assertEqual(
                info["url"], "https://www.pathofexile.com/api/trade2/search/poe2/A%20B"
            )

    def test_ggg_limit_and_currency(self):
        from search_feed import GGG_ROOT

        op = Mock()
        items = [
            dict(
                id=str(i),
                item={"baseType": "Gold Ring"},
                listing={"price": {"currency": cur, "amount": 1}},
            )
            for i, cur in enumerate(["divine", "exalted", "divine"])
        ]
        op.open.side_effect = [
            response(dict(id="q", result=["0", "1", "2"])),
            response(dict(result=items)),
        ]
        rows = list(
            records(
                Client(GGG_ROOT, "test", op),
                "A",
                "Gold Ring",
                set(),
                limit=2,
                divine_only=True,
            )
        )
        self.assertEqual([r["id"] for r in rows], ["0"])
        self.assertTrue(
            op.open.call_args.args[0].full_url.endswith("/fetch/0,1?query=q")
        )

    def test_exact_projectile_levels(self):
        from search_feed import search_request

        _, payload = search_request(
            "Conquerors of Wraeclast", "Gold Ring", "indexed", False, 3
        )
        group = payload["query"]["stats"][0]
        self.assertEqual(group["value"], {"min": 1})
        self.assertEqual(len(group["filters"]), 3)
        for f in group["filters"]:
            self.assertEqual(f["value"], {"min": 3, "max": 3})
            self.assertTrue(f["id"].endswith(".stat_1202301673"))
