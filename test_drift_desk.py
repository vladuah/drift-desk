import csv
import unittest

import drift_desk as d


class DriftDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candles, cls.sides = d.load()
        cls.scores = d.analyze(cls.candles)
        cls.run_data = d.simulate(cls.candles, cls.sides, scores=cls.scores)

    def test_beta_and_residual(self):
        btc = [-.02, -.01, .01, .03]
        coin = [.003 + 1.5 * b for b in btc]
        self.assertAlmostEqual(d.fit_beta(coin, btc), 1.5)
        self.assertEqual(d.fit_beta([1, 2], [0, 0]), 0)
        self.assertAlmostEqual(d.residual(.03, 1.5, .01), .015)

    def test_demo_result_and_ledger(self):
        r = self.run_data
        self.assertEqual(len(r["rounds"]), 40)
        self.assertEqual(len(r["trades"]), 80)
        self.assertEqual((r["wins"], r["losses"]), (64, 16))
        self.assertEqual(f'{r["balance"]:.2f}', "777.58")
        with (d.DATA / "trades.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 80)
        for row, trade in zip(rows, r["trades"]):
            self.assertEqual(row["market"], trade["market"])
            self.assertEqual(row["side"], trade["side"])
            self.assertAlmostEqual(float(row["pnl"]), trade["pnl"], places=5)

    def test_round_accounting(self):
        balance = d.CAPITAL
        for r in self.run_data["rounds"]:
            self.assertEqual(len({t["market"] for t in r["trades"]}), 2)
            for t in r["trades"]:
                self.assertAlmostEqual(t["stake"], balance / 2)
            balance += sum(t["pnl"] for t in r["trades"])
            self.assertAlmostEqual(r["balance"], balance)

    def test_fees_and_stops(self):
        candle = dict(open=100, high=103, low=99, close=102)
        net, stopped = d.settle("LONG", 10, candle)
        self.assertFalse(stopped)
        self.assertAlmostEqual(net, .2 - d.FEE * 10)
        net, stopped = d.settle("SHORT", 10, candle)
        self.assertTrue(stopped)
        self.assertAlmostEqual(net, -.2 - d.FEE * 10)

    def test_forward_does_not_read_future_candles(self):
        changed = {t: [dict(c) for c in series] for t, series in self.candles.items()}
        cutoff = d.WARMUP + 10
        for t in changed:
            for k in range(cutoff, len(changed[t])):
                o = changed[t][k]["open"]
                changed[t][k] = dict(open=o, high=o * 1.002, low=o * .999, close=o * 1.001)
        original = d.simulate(self.candles, self.sides, mode="forward")
        altered = d.simulate(changed, self.sides, mode="forward")
        for i in range(11):
            a = [(t["market"], t["side"]) for t in original["rounds"][i]["trades"]]
            b = [(t["market"], t["side"]) for t in altered["rounds"][i]["trades"]]
            self.assertEqual(a, b)

    def test_generation_is_reproducible(self):
        rows = d.generate(d.SEED)
        with (d.DATA / "candles.csv").open(newline="") as f:
            stored = list(csv.DictReader(f))
        self.assertEqual([{k: str(v) for k, v in r.items()} for r in rows], stored)

    def test_existing_data_is_not_overwritten(self):
        with self.assertRaises(FileExistsError):
            d.create(d.DATA)


if __name__ == "__main__":
    unittest.main()
