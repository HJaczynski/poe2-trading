from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from demo_listings import demo
from item_parser import load
from monitor import Monitor, follow


class TestMonitor(unittest.TestCase):
    def test_scoring_and_restart(self):
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / "log"
            m = Monitor([], "Synthetic", "Demo Ring", None)
            rows = list(islice(demo(), 102))
            for r in rows[:100]:
                r["listing"]["account"] = "secret"
                self.assertEqual(m.accept(r, log)["action"], "collecting")
            self.assertNotIn("secret", log.read_text())
            m = Monitor(load(log, None), "Synthetic", "Demo Ring", None)
            with self.assertRaises(ValueError):
                m.accept(rows[0], log)
            self.assertEqual(m.accept(rows[100], log)["trained"], 100)
            rows[101]["observed_at"] = rows[100]["observed_at"]
            self.assertEqual(m.accept(rows[101], log)["earlier"], 100)
            self.assertEqual(len(load(log, None)), 102)

    def test_follow(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input"
            path.write_bytes(b"one\n")
            stream = follow(path)
            self.assertEqual(next(stream), "one\n")
            with path.open("ab") as f:
                f.write(b"two\n")
            self.assertEqual(next(stream), "two\n")
            stream.close()

    def test_constant_history(self):
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / "log"
            m = Monitor([], "Synthetic", "Demo Ring", None)
            rows = list(islice(demo(), 101))
            for r in rows:
                r["item"] = rows[0]["item"]
                result = m.accept(r, log)
            self.assertEqual(result["action"], "collecting")
            self.assertEqual(len(load(log, None)), 101)
