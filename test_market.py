import tempfile
import unittest
from pathlib import Path
from market import PaperWallet, Valuation, cents, read, strong


class Tests(unittest.TestCase):
    def test_thresholds(self):
        self.assertTrue(strong(325, 500))
        self.assertFalse(strong(326, 500))
        self.assertFalse(strong(501, 2000))
        self.assertFalse(strong(50, 149))

    def test_invalid_prices(self):
        for price in ["0", "-1", "NaN", "inf", "0.001"]:
            with self.assertRaises(ValueError):
                cents(price)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "wallet.db"
            w = PaperWallet(path, 500)
            self.assertEqual(w.buy("a", 300, 800, 900), "paper bought")
            w.db.close()
            w = PaperWallet(path, 5000)
            self.assertEqual(w.buy("a", 100, 800, 900), "duplicate")
            self.assertEqual(w.buy("b", 300, 800, 900), "insufficient funds")
            self.assertEqual(w.cash, 200)
            w.db.close()

    def test_valuation(self):
        m = Valuation(list(read("examples/sales.csv")))
        a, b, _, d = read("examples/listings.csv")
        self.assertEqual(m.predict(a), m.predict(b))
        self.assertIsNone(m.predict(d))
        self.assertTrue(strong(cents(a["ask_div"]), m.predict(a)[0]))
        self.assertFalse(strong(cents(b["ask_div"]), m.predict(b)[0]))


class ReplayTests(unittest.TestCase):
    def test_catboost(self):
        m = Valuation(list(read("examples/sales.csv")), "catboost")
        a, b, _, d = read("examples/listings.csv")
        self.assertEqual(m.predict(a), m.predict(b))
        self.assertIsNone(m.predict(d))

    def test_adwin(self):
        from market import drift_points

        self.assertFalse(drift_points([0.5] * 500))
        self.assertTrue(500 < drift_points([0.5] * 500 + [0.85] * 500)[0] <= 1000)

    def test_import(self):
        from import_sales import normalize

        rows = [
            dict(
                r,
                sale_id=str(i),
                league="test",
                base="ring",
                sold_at="2026-02-01T10:00:00+00:00",
            )
            for i, r in enumerate(list(read("examples/sales.csv"))[:125])
        ]
        rows[-1].update(sold_at="2026-02-01T11:00:00+02:00", sold_div="33")
        self.assertEqual(normalize(rows)[0][-1], 33)
        with self.assertRaises(ValueError):
            normalize(rows + [rows[0]])
        with self.assertRaises(ValueError):
            normalize(rows + [dict(rows[0], sale_id="extra", base="other")])


if __name__ == "__main__":
    unittest.main()
