import os
import unittest
from unittest.mock import Mock, patch

import pandas as pd

os.environ.setdefault("QUTEX_DISABLE_ENGINE", "1")

from main import (
    MARKETS,
    ensemble_scores,
    evaluate_settlement,
    fetch_candles,
    fetch_twelvedata_klines,
    generate_signal,
    market_sources,
    signal_expired,
)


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


class MarketDataProviderTests(unittest.TestCase):
    def test_crypto_and_eurusd_proxy_use_binance(self):
        self.assertEqual(
            market_sources(MARKETS["BTCUSDT"])[0][0],
            "Binance",
        )
        self.assertEqual(
            market_sources(MARKETS["EURUSD"])[0][0],
            "Binance",
        )
        self.assertEqual(MARKETS["EURUSD"]["binance"], "EURUSDT")
        self.assertIn("not spot Forex", MARKETS["EURUSD"]["label"])

    def test_non_crypto_signal_requires_twelve_data_key(self):
        with patch("main.TWELVEDATA_API_KEY", ""):
            signal, error = generate_signal("AAPL")

        self.assertIsNone(signal)
        self.assertIn("TWELVEDATA_API_KEY", error)

    def test_eurusd_proxy_fetches_without_twelve_data_key(self):
        index = pd.date_range("2026-12-30 12:00", periods=30, freq="min", tz="UTC")
        candles = pd.DataFrame({
            "Open": [1.0] * 30, "High": [1.1] * 30, "Low": [0.9] * 30,
            "Close": [1.0] * 30, "Volume": [1.0] * 30,
        }, index=index)

        with patch("main.TWELVEDATA_API_KEY", ""), patch(
            "main.fetch_binance_klines", return_value=candles
        ):
            result, source = fetch_candles("1m", 30, "EURUSD")

        self.assertEqual(source, "Binance")
        self.assertEqual(len(result), 30)

    @patch("main.requests.get")
    def test_twelve_data_candles_are_normalized_to_utc(self, get):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "values": [
                {"datetime": "2026-12-30 12:01:00", "open": "1.1",
                 "high": "1.2", "low": "1.0", "close": "1.15", "volume": "5"},
                {"datetime": "2026-12-30 12:00:00", "open": "1.0",
                 "high": "1.1", "low": "0.9", "close": "1.05", "volume": "4"},
            ]
        }
        get.return_value = response

        with patch("main.TWELVEDATA_API_KEY", "test-key"):
            candles = fetch_twelvedata_klines(
                "1m", 2, MARKETS["AAPL"]
            )

        self.assertEqual(str(candles.index.tz), "UTC")
        self.assertEqual(candles["Close"].tolist(), [1.05, 1.15])
        self.assertEqual(get.call_args.kwargs["params"]["timezone"], "UTC")
        self.assertEqual(get.call_args.kwargs["params"]["interval"], "1min")


if __name__ == "__main__":
    unittest.main()
