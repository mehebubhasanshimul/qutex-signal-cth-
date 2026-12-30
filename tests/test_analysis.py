import os
import unittest

import pandas as pd

os.environ.setdefault("QUTEX_DISABLE_ENGINE", "1")

from main import ensemble_scores, evaluate_settlement, signal_expired


class EnsembleScoreTests(unittest.TestCase):
    def test_bollinger_extremes_vote_for_mean_reversion(self):
        indicators = pd.DataFrame({
            "EMA_Fast": [1.0, 1.0],
            "EMA_Slow": [1.0, 1.0],
            "MACD_Hist": [0.0, 0.0],
            "RSI": [50.0, 50.0],
            "Stoch_K": [50.0, 50.0],
            "Stoch_D": [50.0, 50.0],
            "Close": [1.0, 1.0],
            "ROC": [0.0, 0.0],
            "VWAP": [1.0, 1.0],
            "BB_Pct": [0.1, 0.9],
        })

        scores = ensemble_scores(indicators)

        self.assertEqual(scores[0] - scores[1], 16.0)


class SettlementTests(unittest.TestCase):
    def test_settles_against_the_expiry_candle(self):
        expiry = pd.Timestamp("2026-12-30 12:02:00", tz="UTC")
        candles = pd.DataFrame(
            {"Close": [101.0]},
            index=pd.DatetimeIndex(["2026-12-30 12:01:00"], tz="UTC"),
        )

        result = evaluate_settlement(100.0, "CALL 🟢", candles, expiry)

        self.assertEqual(result, ("WIN", 101.0, 1.0))

    def test_missing_expiry_candle_is_not_settled_using_an_old_price(self):
        expiry = pd.Timestamp("2026-12-30 12:02:00", tz="UTC")
        candles = pd.DataFrame(
            {"Close": [101.0]},
            index=pd.DatetimeIndex(["2026-12-30 12:00:00"], tz="UTC"),
        )

        result = evaluate_settlement(100.0, "CALL 🟢", candles, expiry)

        self.assertEqual(result, ("UNAVAILABLE", 100.0, 0.0))


class SignalExpiryTests(unittest.TestCase):
    def test_expired_delayed_candle_is_not_live(self):
        candle_time = pd.Timestamp("2026-12-30 12:00:00", tz="UTC")
        now = pd.Timestamp("2026-12-30 12:03:00", tz="UTC")

        self.assertTrue(signal_expired(candle_time, now))

    def test_unexpired_candle_remains_eligible(self):
        candle_time = pd.Timestamp("2026-12-30 12:00:00", tz="UTC")
        now = pd.Timestamp("2026-12-30 12:01:00", tz="UTC")

        self.assertFalse(signal_expired(candle_time, now))


if __name__ == "__main__":
    unittest.main()
