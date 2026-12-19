# Qutex Signal CTH v2.5.0 — USD Pairs Only

AI-ensemble signal + accuracy dashboard, **USD pairs only (no BTC/crypto,
no Binance)**, by `@SHADOW_JOKER_CTH` · MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Markets (17)
- Forex USD: EUR/USD, GBP/USD, USD/JPY, AUD/USD, NZD/USD, USD/CAD, USD/CHF
- Metals USD: Gold XAU/USD, Silver XAG/USD
- Stocks USD: AAPL, TSLA, NVDA, MSFT, AMZN
- Indices USD: S&P 500, Nasdaq, Dow Jones

Data: Yahoo Finance public chart API (no key, may be delayed; forex/stock/
index markets close weekends/holidays) + Twelve Data only if
`TWELVEDATA_API_KEY` is set.

## Features
- Market selector on dashboard, `/api/markets`, `/api/analysis?market=EURUSD`
- AI mean-reversion ensemble (EMA/MACD/RSI/Stochastic/ROC/VWAP/Bollinger)
  + 1m/5m/15m confluence, per-market analysis
- Walk-forward backtest win rate + samples shown per market.
  Measured backtests are roughly 45–56% depending on market —
  **no 70% accuracy or profit is guaranteed.**
- Correct WIN/LOSS/DRAW settlement, session accuracy, UP/DOWN GIF Telegram.
- Sanitized errors; tokens never reach dashboard/API/logs.

Env: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID=@qutexsignalcth`,
`QUTEX_SYMBOL=EURUSD`, optional `CONTROL_SECRET`, `TWELVEDATA_API_KEY`.

## v2.5.0 — Quotex repo review (2026-12-19)
Reviewed `usmanch96/QxbrokerFutures` and GitHub topic `quotex-api`:
- QxbrokerFutures: README + 2 images only, **no code, no license**;
  "90.57% win rate / MTG1 martingale" claims are unverified — **not used**
  (martingale can wipe an account; no accuracy is guaranteed here).
  Only the generic ideas were adopted in own code: volatility/regime
  noise filter, settlement tracking (already present).
- `pyquotex` / SSID libraries (incl. quotex-historical-data, cbtradersbd
  reverse-engineered engines): require Quotex **email/password or session
  SSID** and can place trades — **rejected, never integrated**. Giving a
  broker session to third-party code risks account theft/ban.
- `otcharts/quotex-api` + `otcharts-python` (MIT): read-only OTC candles
  with its **own API key, no broker login/SSID, cannot trade** — adopted
  as an *optional* source. Set `OTCHARTS_API_KEY` (free key from
  otcharts.com) to use Quotex OTC candles for EUR/USD, GBP/USD, USD/JPY,
  AUD/USD; without it, Yahoo Finance is used as before. OTC prices differ
  from real forex, so OTC is never median-mixed with Yahoo.
