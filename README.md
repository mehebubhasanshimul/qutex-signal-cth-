# Qutex Signal CTH v2.3.0

AI-ensemble signal + accuracy dashboard for BTCUSD (2-minute expiry),
developed by `@SHADOW_JOKER_CTH` · MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Features
- **No Binance.** Free public candle APIs (no key): Kraken, Coinbase
  Exchange and Bitstamp, median-combined per candle. Twelve Data is used
  only if `TWELVEDATA_API_KEY` is set (it requires a key).
- **AI ensemble:** 8 models (EMA, MACD, RSI, Stochastic, price-vs-EMA,
  ROC momentum, VWAP, Bollinger) traded mean-reversion style for the
  2-minute horizon, plus 1m/5m/15m timeframe confluence.
- **Walk-forward backtest:** same ensemble settled candle-by-candle with
  no leakage; measured win rate + sample count shown on the dashboard.
  Measured backtest was ~56% over ~690 candles at build time — **no 70%
  accuracy or profit is guaranteed**; live session accuracy is the real
  result and can be lower.
- **Correct settlement:** entry close vs close at 2-minute expiry →
  WIN / LOSS / DRAW, with session/last-10/20/CALL/PUT accuracy.
- **Security:** sanitized errors; tokens never reach dashboard/API/logs.
- **Telegram:** UP/DOWN GIF signal + settlement messages.

## Deployment on Render
Env: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID=@qutexsignalcth`,
optional `CONTROL_SECRET`, `QUTEX_SYMBOL=BTCUSD`, optional
`TWELVEDATA_API_KEY`. Keep `workers 1`.

## Multi-market (v2.3.0)
Market selector on the dashboard + `/api/markets` + `/api/analysis?market=EURUSD`:
Crypto BTC/ETH (Kraken/Coinbase/Bitstamp/Yahoo), Forex EUR/USD, GBP/USD,
USD/JPY, Gold (Yahoo public chart API, no key), Stocks AAPL/TSLA/NVDA,
Indices S&P 500/Nasdaq. Per-market AI ensemble analysis with measured
walk-forward backtest. Yahoo data may be delayed; forex/stock/index
markets close on weekends/holidays. No accuracy/profit guarantee.
