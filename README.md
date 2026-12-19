# Qutex Signal CTH v2.6.0 — USD Pairs Only (no EUR, no OTC)

AI-ensemble signal + accuracy dashboard, **USD pairs only (no BTC/crypto,
no Binance)**, by `@SHADOW_JOKER_CTH` · MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Markets (16)
- Forex USD: GBP/USD, USD/JPY, AUD/USD, NZD/USD, USD/CAD, USD/CHF
- Metals USD: Gold XAU/USD, Silver XAG/USD
- Stocks USD: AAPL, TSLA, NVDA, MSFT, AMZN
- Indices USD: S&P 500, Nasdaq, Dow Jones

Data: Yahoo Finance public chart API (no key, may be delayed; forex/stock/
index markets close weekends/holidays) + Twelve Data only if
`TWELVEDATA_API_KEY` is set.

## Features
- Market selector on dashboard, `/api/markets`, `/api/analysis?market=GBPUSD`
- AI mean-reversion ensemble (EMA/MACD/RSI/Stochastic/ROC/VWAP/Bollinger)
  + 1m/5m/15m confluence, per-market analysis
- Walk-forward backtest win rate + samples shown per market.
  Measured backtests are roughly 45–56% depending on market —
  **no 70% accuracy or profit is guaranteed.**
- Correct WIN/LOSS/DRAW settlement, session accuracy, UP/DOWN GIF Telegram.
- Sanitized errors; tokens never reach dashboard/API/logs.

Env: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID=@qutexsignalcth`,
`QUTEX_SYMBOL=GBPUSD`, optional `CONTROL_SECRET`, `TWELVEDATA_API_KEY`.

## v2.6.0 — OTC + EUR removed (2026-12-19)
- Quotex OTC / OTCharts source completely removed (no OTC candles).
- EUR/USD removed; default market is GBP/USD. Remaining 16 markets are
  USD pairs/metals/stocks/indices only, Yahoo Finance (+ optional Twelve Data).
- No broker login/password/SSID, no trade execution, no accuracy guarantee.
