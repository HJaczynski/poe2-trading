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
