# Qutex Signal CTH v2.0.0

Professional multi-indicator signal + accuracy dashboard for BTCUSDT
(2-minute expiry), developed by `@SHADOW_JOKER_CTH` · MEHEBUB HASAN SHIMUL · CYBER TEAM HELP.

## Features
- **Open public candle APIs (no key):** Binance public mirror first,
  Kraken and Coinbase Exchange public OHLC as automatic fallbacks.
- **Multiple timeframes:** 1m signal with 1m/5m/15m EMA trend confluence.
- **Indicators:** EMA (8, 21), RSI (14), MACD (12, 26, 9),
  Stochastic (%K, %D), ATR (14) — shown live on the dashboard.
- **Confidence score:** weighted indicator confluence + timeframe
  agreement + backtest, with the agreeing reasons listed per signal.
- **Correct settlement:** entry close vs the close of the 1m candle that
  closes exactly at the 2-minute expiry → WIN / LOSS / DRAW.
- **Accuracy tracking:** session accuracy, last 10/20, CALL vs PUT
  accuracy, streak, average move %, pending count, full signal history
  with entry → exit and move %. Stats are in-memory and reset when the
  server restarts.
- **Security:** error messages are sanitized — only the category and HTTP
  status are shown; bot tokens/URLs/raw exceptions never reach the
  dashboard, API or logs. The control secret is never rendered into HTML.
- **Telegram:** signal + settlement messages with confidence and session
  accuracy. API: `/api/signals` (stats + history), `/health`.

## Disclaimer
Educational signals only. Past accuracy does not guarantee future
results or profit. Trade at your own risk.

## Deployment on Render
1. Link this GitHub repository as a Web Service (see `render.yaml`).
2. Environment variables:
   - `TELEGRAM_BOT_TOKEN`: from @BotFather (revoke/rotate if ever exposed)
   - `TELEGRAM_CHAT_ID`: `@qutexsignalcth`
   - `CONTROL_SECRET`: enables protected Start/Stop (optional)
   - `BINANCE_SYMBOL`: `BTCUSDT`
3. Keep `workers 1` so in-memory state stays consistent.
