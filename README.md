# Qutex Signal CTH v2.9.5 — Multi-Market (Binance + USD Forex + Stocks)

AI-ensemble signal + accuracy dashboard by `@SHADOW_JOKER_CTH` ·
MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Markets (23)
- 🇺🇸 US Dollar Index (DXY)
- 🟡 Binance public crypto: BTC, ETH, BNB, SOL, XRP, DOGE (USDT pairs,
  public klines via data-api.binance.vision, no API key/login)
- 💱 EUR/USD proxy from Binance EUR/USDT (no key; not spot Forex), plus
  GBP/USD, USD/JPY, AUD/USD, USD/CAD, USD/CHF via Twelve Data
- 🥇 Gold XAU/USD, Silver XAG/USD
- 📈 US Stocks: AAPL, TSLA, NVDA, MSFT, AMZN
- 📊 Indices: S&P 500, Nasdaq 100, Dow Jones

No broker login/password/SSID, no trade execution, no OTC feed —
data is real-market candle data. Binance crypto and the EUR/USDT proxy need
no key; Twelve Data requires `TWELVEDATA_API_KEY` for other forex, metals,
stocks, indices and DXY.
Forex/stock/index markets close weekends/holidays; Binance crypto trades 24/7.

## Features
- `/api/markets`, `/api/analysis?market=BTCUSDT`, `/api/scan` board
- AI mean-reversion ensemble (EMA/MACD/RSI/Stochastic/ROC/VWAP/Bollinger)
  + 1m/5m/15m confluence + regime filter
- Walk-forward backtest win rate + samples shown. **No accuracy or
  profit is guaranteed.**
- Correct WIN/LOSS/DRAW settlement, session accuracy.
- Self-generated UP/DOWN GIFs (`/gif/up.gif`, `/gif/down.gif`).
- Sanitized errors; tokens never reach dashboard/API/logs.

Env: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID=@qutexsignalcth`,
`QUTEX_SYMBOL=EURUSD` (primary engine market), optional `CONTROL_SECRET`,
`TWELVEDATA_API_KEY` (optional; required for other non-crypto markets),
`PUBLIC_BASE_URL`.

## v2.9.0 — Multi-market (2026-12-20)
- Binance public candles + USD forex + metals + US stocks/indices added
  (23 markets), Quotex/Pocket-style pair names, no login.

## v2.9.1 — Weekend closed badge (2026-12-20)
- Non-crypto markets (forex/metals/stocks/indices/DXY) show
  "🔴 বন্ধ — সোমবার খুলবে" on Sat/Sun (UTC) in the dashboard
  selector, analysis card, `/api/markets`, `/api/analysis`,
  `/api/scan` (`weekend_closed`, `market_status`, `status_badge`)
  and `/health`. Binance crypto shows "🟢 LIVE 24/7".
- Weekend banner warns closed-market numbers are Friday's last
  candle, not live signals. The engine does not send stale
  weekend signals for a non-crypto primary market.

## v2.9.2 — Data freshness / stale-signal guard (2026-12-23)
- Every analysis (`/api/analysis`, `/api/scan`, dashboard card) now shows
  the newest candle's age and Dhaka time with a freshness badge:
  🟢 Live data (≤3 min), 🟡 Delayed data (≤30 min), 🔴 Stale data
  (>30 min — market closed/holiday,
  e.g. US stocks overnight returning the last close for hours).
- The engine never sends a Telegram signal built on a stale candle
  (>30 min old); it waits and retries instead. This also covers
  weekday holidays (e.g. Christmas) that the weekend badge cannot.
- Telegram signals now carry the data-freshness line. No accuracy or
  profit is guaranteed; delayed/stale labels are shown honestly.

## v2.9.3 — Signal and settlement correctness (2026-12-30)
- Corrected the Bollinger vote direction for the mean-reversion ensemble:
  oversold supports CALL and overbought supports PUT.
- Settlement now requires the exact expiry candle. If the feed is missing
  that candle, the result is UNAVAILABLE rather than a false result from an
  earlier price.
- The engine skips signals whose 2-minute expiry has already passed, which
  can happen with delayed provider candles.

## v2.9.4 — Yahoo-free market data (2026-12-30)
- Removed Yahoo Finance. Binance remains the no-key crypto source; Twelve
  Data is now the sole source for forex, metals, stocks, indices and DXY.
- Added UTC-normalized Twelve Data candles, provider-specific interval
  mapping, and a clear configuration error when its required API key is missing.

## v2.9.5 — Keyless EUR/USD proxy (2026-12-30)
- Route the primary EUR/USD signal through Binance EUR/USDT public candles.
- Clearly label it as a proxy, not spot Forex; all other Twelve Data markets
  still require the optional API key.
