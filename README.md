# Qutex Signal CTH v2.7.0 — USD-First Only (no GBP, no EUR, no OTC)

AI-ensemble signal + accuracy dashboard, **USD-first pairs only (no GBP,
AUD, NZD, EUR, BTC/crypto, Binance, or OTC)**, by `@SHADOW_JOKER_CTH` ·
MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Markets (13)
- Forex USD-first: USD/JPY, USD/CAD, USD/CHF
- Metals USD: Gold XAU/USD, Silver XAG/USD
- Stocks USD: AAPL, TSLA, NVDA, MSFT, AMZN
- Indices USD: S&P 500, Nasdaq, Dow Jones

Data: Yahoo Finance public chart API (no key, may be delayed; forex/stock/
index markets close weekends/holidays) + Twelve Data only if
`TWELVEDATA_API_KEY` is set.

## Features
- Market selector on dashboard, `/api/markets`, `/api/analysis?market=USDJPY`
- AI mean-reversion ensemble (EMA/MACD/RSI/Stochastic/ROC/VWAP/Bollinger)
  + 1m/5m/15m confluence, per-market analysis
- Walk-forward backtest win rate + samples shown per market.
  Measured backtests are roughly 45–56% depending on market —
  **no 70% accuracy or profit is guaranteed.**
- Correct WIN/LOSS/DRAW settlement, session accuracy, UP/DOWN GIF Telegram.
- Sanitized errors; tokens never reach dashboard/API/logs.

Env: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID=@qutexsignalcth`,
`QUTEX_SYMBOL=USDJPY`, optional `CONTROL_SECRET`, `TWELVEDATA_API_KEY`.

## v2.7.0 — GBP/AUD/NZD removed (2026-12-19)
- GBP/USD, AUD/USD and NZD/USD removed; only USD-first forex pairs remain
  (USD/JPY, USD/CAD, USD/CHF). Default market is USD/JPY.
- Remaining 13 markets: USD-first forex, USD metals, USD stocks/indices.
- No broker login/password/SSID, no trade execution, no accuracy guarantee.
