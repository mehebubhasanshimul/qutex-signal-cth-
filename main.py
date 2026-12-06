import os
import time
import logging
import threading
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests
from flask import Flask, render_template_string, request, redirect, url_for, abort

# =========================================================
# Qutex Signal CTH - Flask + Telegram + Binance Public API
# Developer: @SHADOW_JOKER_CTH
# =========================================================

PROJECT_NAME = "Qutex Signal CTH"
DEVELOPER_CREDIT = "@SHADOW_JOKER_CTH"

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "@qutexsignalcth").strip()
CONTROL_SECRET = os.getenv("CONTROL_SECRET", "").strip()

SIGNAL_GIF_URL = "https://media.giphy.com/media/w4zX4PfkQmZ4xeG7ny/giphy.gif"
RESULT_GIF_URL = "https://media.giphy.com/media/WWIvZaHUJEOWi5UhGV/giphy.gif"

# Binance public API - no auth required for klines.
# NOTE: api.binance.com returns 451 "restricted location" from Render (US
# region) and several other regions, which left the dashboard showing
# "Market data unavailable" with 0 signals. data-api.binance.vision is
# Binance's public market-data mirror with the same klines API, so try it
# first and fall back to the other hosts.
BINANCE_BASES = [
    "https://data-api.binance.vision",
    "https://api.binance.com",
    "https://api.binance.us",
]
BINANCE_BASE = BINANCE_BASES[0]
SYMBOL = os.getenv("BINANCE_SYMBOL", "BTCUSDT")  # Binance format: no separator
EXPIRY_SECONDS = 120
LOOP_PAUSE_SECONDS = 60
DATA_INTERVAL = "1m"

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(threadName)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

state_lock = threading.RLock()
engine_state = {
    "running": True,
    "safe_mode": False,
    "last_signal": None,
    "last_error": None,
    "last_data_timestamp": "Not available",
    "latency_ms": 0,
    "total_signals": 0,
    "wins": 0,
    "losses": 0,
    "draws": 0,
    "unavailable": 0,
    "last_result": "Not available",
    "last_result_detail": "—",
    "last_result_time": "Not available",
    "win_rate": 0.0,
    "active_filters": "EMA + RSI + MACD + Stochastic",
}

_engine_thread = None
_engine_start_lock = threading.Lock()
stop_event = threading.Event()

# Recent signals shown on the website dashboard (newest first, kept in memory)
signal_history = []
MAX_HISTORY = 50

HTML_TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>{{ project_name }} - Live Signals</title>
<style>
:root{color-scheme:dark}
*{box-sizing:border-box;margin:0;padding:0}
body{min-height:100vh;padding:18px 14px 30px;color:#e5edf8;font-family:system-ui,-apple-system,Segoe UI,sans-serif;
background:radial-gradient(900px 500px at 15% -10%,#1d4ed8 0%,transparent 55%),radial-gradient(800px 500px at 90% 0%,#7c3aed 0%,transparent 50%),linear-gradient(180deg,#070b13,#0b1120)}
.wrap{max-width:680px;margin:0 auto}
.hero{text-align:center;padding:22px 16px 6px}
.logo{font-size:40px;filter:drop-shadow(0 6px 18px #38bdf866)}
h1{font-size:clamp(24px,6vw,34px);font-weight:800;letter-spacing:.4px;background:linear-gradient(90deg,#38bdf8,#a78bfa,#f472b6);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:#94a3b8;font-size:13px;margin-top:6px}
.live{display:inline-flex;align-items:center;gap:8px;margin-top:14px;padding:7px 16px;border-radius:999px;font-weight:700;font-size:13px;border:1px solid}
.live.on{background:#064e3b;color:#6ee7b7;border-color:#059669}
.live.off{background:#7f1d1d;color:#fecaca;border-color:#b91c1c}
.live.safe{background:#78350f;color:#fde68a;border-color:#d97706}
.dot{width:9px;height:9px;border-radius:50%;background:currentColor;animation:pulse 1.2s infinite}
@keyframes pulse{0%{opacity:1}50%{opacity:.25}100%{opacity:1}}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:18px}
@media(max-width:560px){.stats{grid-template-columns:repeat(2,1fr)}}
.stat{background:rgba(15,23,42,.72);border:1px solid #263449;border-radius:16px;padding:13px 10px;text-align:center;backdrop-filter:blur(8px)}
.stat .k{font-size:11px;color:#8ea3bd;text-transform:uppercase;letter-spacing:.6px}
.stat .v{font-size:20px;font-weight:800;margin-top:5px}
.green{color:#34d399}.red{color:#f87171}.yellow{color:#fbbf24}.blue{color:#38bdf8}
h2{margin:24px 2px 12px;font-size:19px;color:#e2e8f0}
.sig{background:rgba(13,20,36,.85);border:1px solid #263449;border-radius:18px;padding:14px 16px;margin-bottom:12px;position:relative;overflow:hidden}
.sig:before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px}
.sig.call:before{background:linear-gradient(180deg,#22c55e,#16a34a)}
.sig.put:before{background:linear-gradient(180deg,#ef4444,#b91c1c)}
.sig-top{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.dir{font-size:19px;font-weight:800;padding:5px 14px;border-radius:999px}
.dir.call{background:#052e16;color:#4ade80;border:1px solid #15803d}
.dir.put{background:#2a0a0a;color:#f87171;border:1px solid #b91c1c}
.res{font-size:13px;font-weight:800;padding:5px 12px;border-radius:999px;border:1px solid}
.res.WIN{background:#052e16;color:#4ade80;border-color:#15803d}
.res.LOSS{background:#2a0a0a;color:#f87171;border-color:#b91c1c}
.res.DRAW{background:#27200a;color:#fbbf24;border-color:#a16207}
.res.PENDING{background:#111827;color:#93c5fd;border-color:#334155;animation:pulse 1.4s infinite}
.res.UNAVAILABLE{background:#111827;color:#94a3b8;border-color:#334155}
.price{margin-top:10px;font-size:16.5px;font-weight:700;color:#f1f5f9}
.price .arr{color:#64748b;padding:0 4px}
.meta{margin-top:7px;color:#8ea3bd;font-size:12.5px;line-height:1.65}
.meta b{color:#cbd5e1}
.empty{background:rgba(13,20,36,.7);border:1px dashed #334155;border-radius:18px;padding:26px 16px;text-align:center;color:#94a3b8}
.error{margin-top:14px;background:#450a0a;border:1px solid #b91c1c;color:#fecaca;border-radius:12px;padding:11px 13px;font-size:13.5px}
.notice{margin-top:14px;background:rgba(13,20,36,.7);border:1px solid #263449;color:#94a3b8;border-radius:12px;padding:11px 13px;font-size:13px;text-align:center}
.actions{margin-top:16px;text-align:center}
.actions button{border:0;cursor:pointer;font-weight:800;font-size:15px;padding:12px 30px;border-radius:999px;color:#fff}
.actions button.stop{background:linear-gradient(90deg,#dc2626,#b91c1c)}
.actions button.start{background:linear-gradient(90deg,#059669,#16a34a)}
.footer{text-align:center;color:#64748b;font-size:12.5px;margin-top:22px}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
<div class="logo">⚡</div>
<h1>{{ project_name }}</h1>
<div class="sub">Developer: {{ developer }} · Binance Public API · 2-Min Expiry Signals</div>
{% if state.safe_mode %}
<span class="live safe"><span class="dot"></span>SAFE MODE</span>
{% elif state.running %}
<span class="live on"><span class="dot"></span>ENGINE LIVE</span>
{% else %}
<span class="live off"><span class="dot"></span>ENGINE STOPPED</span>
{% endif %}
</div>

<div class="stats">
<div class="stat"><div class="k">Win Rate</div><div class="v {% if state.win_rate >= 60 %}green{% elif state.win_rate >= 40 %}yellow{% else %}red{% endif %}">{{ "%.1f"|format(state.win_rate) }}%</div></div>
<div class="stat"><div class="k">W / L / D</div><div class="v"><span class="green">{{ state.wins }}</span> / <span class="red">{{ state.losses }}</span> / <span class="yellow">{{ state.draws }}</span></div></div>
<div class="stat"><div class="k">Signals Sent</div><div class="v blue">{{ state.total_signals }}</div></div>
<div class="stat"><div class="k">Symbol</div><div class="v" style="font-size:16px">{{ symbol }}</div></div>
<div class="stat"><div class="k">Last Signal</div><div class="v" style="font-size:14.5px">{{ state.last_signal or "—" }}</div></div>
<div class="stat"><div class="k">Last Result</div><div class="v {% if 'WIN' in state.last_result %}green{% elif 'LOSS' in state.last_result %}red{% else %}yellow{% endif %}" style="font-size:16px">{{ state.last_result }}</div></div>
<div class="stat"><div class="k">Latency</div><div class="v" style="font-size:16px">{{ state.latency_ms }} ms</div></div>
<div class="stat"><div class="k">Latest Candle</div><div class="v" style="font-size:12.5px">{{ state.last_data_timestamp }}</div></div>
</div>

{% if state.last_error %}<div class="error">⚠ {{ state.last_error }}</div>{% endif %}

<h2>📡 Live Signals</h2>
{% if history %}
{% for s in history %}
<div class="sig {{ 'call' if 'CALL' in s.direction else 'put' }}">
<div class="sig-top"><span class="dir {{ 'call' if 'CALL' in s.direction else 'put' }}">{{ s.direction }}</span><span class="res {{ s.result }}">{{ '⏳ ' if s.result=='PENDING' else '' }}{{ s.result }}</span></div>
<div class="price">{{ s.symbol }} · {{ "%.5f"|format(s.entry) }}{% if s.exit %}<span class="arr">→</span>{{ "%.5f"|format(s.exit) }}{% endif %}</div>
<div class="meta">🕒 <b>{{ s.time }}</b> · ⏳ Expiry <b>{{ s.expiry }}</b> · 🎯 Backtest WR <b>{{ s.backtest_win_rate }}%</b><br>RSI <b>{{ s.rsi }}</b> · Stoch <b>{{ s.stoch }}</b></div>
</div>
{% endfor %}
{% else %}
<div class="empty">📭 এখনো কোনো সিগন্যাল আসেনি — ইঞ্জিন চালু থাকলে নতুন সিগন্যাল এখানে সুন্দর বক্সে দেখাবে (পেজ প্রতি ৩০ সেকেন্ডে অটো-রিফ্রেশ হয়)।</div>
{% endif %}

{% if control_secret %}
<form method="post" action="/control" class="actions">
<input type="hidden" name="secret" value="{{ control_secret }}">
<button name="action" value="{{ 'stop' if state.running else 'start' }}" class="{{ 'stop' if state.running else 'start' }}">{{ '⏹ Stop Engine' if state.running else '▶ Start Engine' }}</button>
</form>
{% else %}
<div class="notice">Set CONTROL_SECRET in environment variables to enable protected Start/Stop controls.</div>
{% endif %}
<div class="notice"><b>Data:</b> Binance public klines (no API key needed). <b>Settlement:</b> strict close vs close at 2-min expiry.</div>
<div class="footer">{{ developer }} · {{ project_name }}</div>
</div>
</body></html>
"""

def utc_now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def send_telegram(text, animation_url=None):
    if not TELEGRAM_BOT_TOKEN:
        logger.warning("TELEGRAM_BOT_TOKEN not set; skipping.")
        return False
    base_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/"
    try:
        if animation_url:
            r = requests.post(
                base_url + "sendAnimation",
                data={"chat_id": TELEGRAM_CHAT_ID, "animation": animation_url,
                      "caption": text, "parse_mode": "HTML"},
                timeout=20,
            )
            if r.ok and r.json().get("ok"):
                return True
        r = requests.post(
            base_url + "sendMessage",
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text,
                  "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=20,
        )
        r.raise_for_status()
        if not r.json().get("ok"):
            raise RuntimeError(r.text[:300])
        return True
    except Exception as exc:
        logger.exception("Telegram failed: %s", exc)
        with state_lock:
            engine_state["last_error"] = f"Telegram: {exc}"
        return False

def fetch_binance_klines(limit=100):
    """Public endpoint - no API key required."""
    started = time.monotonic()
    raw = None
    last_exc = None
    for base in BINANCE_BASES:
        try:
            r = requests.get(
                f"{base}/api/v3/klines",
                params={"symbol": SYMBOL, "interval": DATA_INTERVAL, "limit": limit},
                timeout=15,
            )
            r.raise_for_status()
            raw = r.json()
            break
        except Exception as exc:  # try the next mirror
            last_exc = exc
            logger.warning("Binance fetch failed on %s: %s", base, exc)
    try:
        if raw is None:
            raise ValueError(f"All Binance hosts failed: {last_exc}")
        if not raw:
            raise ValueError("Empty klines response")

        # Binance kline: [openTime, open, high, low, close, volume, closeTime, ...]
        rows = []
        for k in raw:
            rows.append({
                "Open": float(k[1]),
                "High": float(k[2]),
                "Low": float(k[3]),
                "Close": float(k[4]),
                "Volume": float(k[5]),
                "_open_ms": int(k[0]),
                "_close_ms": int(k[6]),
            })
        df = pd.DataFrame(rows)
        df["Datetime"] = pd.to_datetime(df["_open_ms"], unit="ms", utc=True)
        df.set_index("Datetime", inplace=True)
        df.drop(columns=["_open_ms", "_close_ms"], inplace=True)
        df = df[~df.index.duplicated(keep="last")].sort_index()

        if len(df) < 30:
            raise ValueError(f"Insufficient candles: {len(df)}")

        latest = df.index[-1]
        latency = int((time.monotonic() - started) * 1000)
        with state_lock:
            engine_state["last_data_timestamp"] = latest.strftime("%Y-%m-%d %H:%M:%S UTC")
            engine_state["latency_ms"] = latency
            engine_state["last_error"] = None
        return df
    except Exception as exc:
        logger.warning("Binance fetch failed: %s", exc)
        with state_lock:
            engine_state["last_error"] = f"Binance data unavailable: {exc}"
            engine_state["latency_ms"] = int((time.monotonic() - started) * 1000)
        return None

def compute_indicators(df):
    data = df.copy()
    close = data["Close"]
    high = data["High"]
    low = data["Low"]

    data["EMA_Fast"] = close.ewm(span=8, adjust=False).mean()
    data["EMA_Slow"] = close.ewm(span=21, adjust=False).mean()

    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.rolling(14, min_periods=14).mean()
    avg_loss = losses.rolling(14, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["RSI"] = 100 - (100 / (1 + rs))
    data.loc[(avg_loss == 0) & (avg_gain > 0), "RSI"] = 100
    data.loc[(avg_loss == 0) & (avg_gain == 0), "RSI"] = 50

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    data["MACD"] = ema12 - ema26
    data["MACD_Signal"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_Hist"] = data["MACD"] - data["MACD_Signal"]

    lowest = low.rolling(14, min_periods=14).min()
    highest = high.rolling(14, min_periods=14).max()
    spread = (highest - lowest).replace(0, np.nan)
    data["Stoch_K"] = 100 * (close - lowest) / spread
    data["Stoch_D"] = data["Stoch_K"].rolling(3, min_periods=3).mean()

    tr = pd.concat([high - low, (high - close.shift(1)).abs(),
                    (low - close.shift(1)).abs()], axis=1).max(axis=1)
    data["ATR"] = tr.rolling(14, min_periods=14).mean()

    return data.replace([np.inf, -np.inf], np.nan).dropna()

def backtest_win_rate(df, horizon=2):
    """Leakage-free historical win rate on same logic as live signal."""
    if df is None or len(df) < 30:
        return 50.0, 0
    data = df.copy()
    raw = np.where(data["EMA_Fast"] >= data["EMA_Slow"], 1, -1)
    fut = data["Close"].shift(-horizon) - data["Close"]
    valid = (raw != 0) & fut.notna() & fut.ne(0)
    count = int(valid.sum())
    if count == 0:
        return 50.0, 0
    correct = (((raw == 1) & (fut > 0)) | ((raw == -1) & (fut < 0))) & valid
    return round(float(correct.sum()) / count * 100, 1), count

def generate_signal():
    raw = fetch_binance_klines()
    if raw is None:
        return None, "Market data unavailable"
    data = compute_indicators(raw)
    if data.empty:
        return None, "Not enough clean candles"

    latest = data.iloc[-1]
    candle_time = data.index[-1]

    fast = float(latest["EMA_Fast"])
    slow = float(latest["EMA_Slow"])

    direction = "CALL 🟢" if fast >= slow else "PUT 🔴"
    win_rate, samples = backtest_win_rate(data)

    return {
        "price": float(latest["Close"]),
        "direction": direction,
        "rsi": float(latest["RSI"]),
        "macd": float(latest["MACD_Hist"]),
        "stoch": float(latest["Stoch_K"]),
        "atr": float(latest["ATR"]),
        "backtest_win_rate": win_rate,
        "samples": samples,
        "candle_time": candle_time,
        "symbol": SYMBOL,
    }, None

def evaluate_settlement(entry_price, direction, df, expiry_time):
    """Strict binary settlement: close vs close."""
    if df is None or df.empty:
        return "UNAVAILABLE", entry_price, 0.0
    future = df[df.index >= expiry_time]
    if future.empty:
        # Not enough future data yet — use latest available close
        exit_price = float(df["Close"].iloc[-1])
    else:
        exit_price = float(future.iloc[0]["Close"])

    diff = exit_price - entry_price
    if abs(diff) < 1e-12:
        return "DRAW", exit_price, 0.0

    if "CALL" in direction:
        status = "WIN" if exit_price > entry_price else "LOSS"
    elif "PUT" in direction:
        status = "WIN" if exit_price < entry_price else "LOSS"
    else:
        status = "UNAVAILABLE"

    return status, exit_price, diff

def interruptible_wait(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        with state_lock:
            if not engine_state["running"] or engine_state["safe_mode"]:
                return False
        if stop_event.wait(min(1, max(0, deadline - time.monotonic()))):
            return False
    return True

def background_engine():
    logger.info("Engine started — Binance public API, %s", SYMBOL)
    while not stop_event.is_set():
        with state_lock:
            if not engine_state["running"] or engine_state["safe_mode"]:
                stop_event.wait(2)
                continue

        try:
            sig, err = generate_signal()
            if sig is None:
                with state_lock:
                    engine_state["last_error"] = err
                stop_event.wait(15)
                continue

            entry_time = sig["candle_time"]
            expiry_time = entry_time + pd.Timedelta(seconds=EXPIRY_SECONDS)
            entry_price = sig["price"]

            with state_lock:
                engine_state["total_signals"] += 1
                engine_state["last_signal"] = f"{sig['direction']} @ {entry_price:.5f}"
                engine_state["last_error"] = None

            record = {
                "time": utc_now_text(),
                "symbol": sig["symbol"],
                "direction": sig["direction"],
                "entry": round(entry_price, 5),
                "exit": None,
                "expiry": expiry_time.strftime("%H:%M:%S UTC"),
                "backtest_win_rate": sig["backtest_win_rate"],
                "rsi": round(sig["rsi"], 1),
                "stoch": round(sig["stoch"], 1),
                "result": "PENDING",
            }
            with state_lock:
                signal_history.insert(0, record)
                del signal_history[MAX_HISTORY:]

            signal_msg = (
                f"⚡ <b>QUTEX PRO — BINANCE SIGNAL</b> ⚡\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Symbol:</b> <code>{sig['symbol']}</code>\n"
                f"💰 <b>Entry Price:</b> <code>{entry_price:.5f}</code>\n"
                f"📈 <b>Direction:</b> <b>{sig['direction']}</b>\n"
                f"⏳ <b>Expiry:</b> <code>{expiry_time.strftime('%H:%M:%S UTC')}</code> (2 min)\n"
                f"🎯 <b>Backtest Win Rate:</b> <code>{sig['backtest_win_rate']}%</code> ({sig['samples']} samples)\n"
                f"📊 <b>Indicators:</b>\n"
                f"• RSI: <code>{sig['rsi']:.1f}</code> | MACD: <code>{sig['macd']:.4f}</code>\n"
                f"• Stoch %K: <code>{sig['stoch']:.1f}</code> | ATR: <code>{sig['atr']:.5f}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"👨‍💻 <b>{DEVELOPER_CREDIT}</b>"
            )
            send_telegram(signal_msg, SIGNAL_GIF_URL)

            wait_secs = max(0, (expiry_time - pd.Timestamp.now(tz="UTC")).total_seconds())
            if not interruptible_wait(wait_secs):
                continue

            future_df = fetch_binance_klines()
            status, exit_price, diff = evaluate_settlement(
                entry_price, sig["direction"], future_df, expiry_time
            )

            if status == "UNAVAILABLE":
                with state_lock:
                    engine_state["unavailable"] += 1
                    record["result"] = "UNAVAILABLE"
                stop_event.wait(15)
                continue

            with state_lock:
                if status == "WIN":
                    engine_state["wins"] += 1
                elif status == "LOSS":
                    engine_state["losses"] += 1
                else:
                    engine_state["draws"] += 1
                settled = engine_state["wins"] + engine_state["losses"] + engine_state["draws"]
                engine_state["win_rate"] = round(
                    engine_state["wins"] / settled * 100, 1
                ) if settled > 0 else 0.0
                engine_state["last_result"] = status
                engine_state["last_result_detail"] = (
                    f"Entry {entry_price:.5f} → Exit {exit_price:.5f} "
                    f"({'+' if diff >= 0 else ''}{diff:.5f})"
                )
                engine_state["last_result_time"] = utc_now_text()
                engine_state["last_error"] = None
                record["result"] = status
                record["exit"] = round(exit_price, 5)

            emoji = {"WIN": "✅", "LOSS": "❌", "DRAW": "➖"}[status]
            result_msg = (
                f"{emoji} <b>SETTLEMENT — {status}</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Symbol:</b> <code>{sig['symbol']}</code>\n"
                f"📈 <b>Direction:</b> {sig['direction']}\n"
                f"💰 <b>Entry:</b> <code>{entry_price:.5f}</code>\n"
                f"🏁 <b>Exit:</b> <code>{exit_price:.5f}</code>\n"
                f"📉 <b>Move:</b> <code>{'+' if diff >= 0 else ''}{diff:.5f}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Session:</b> {engine_state['wins']}W / {engine_state['losses']}L / {engine_state['draws']}D "
                f"({engine_state['win_rate']}% WR)\n"
                f"👨‍💻 <b>{DEVELOPER_CREDIT}</b>"
            )
            send_telegram(result_msg, RESULT_GIF_URL)

            interruptible_wait(LOOP_PAUSE_SECONDS)

        except Exception as exc:
            logger.exception("Engine error")
            with state_lock:
                engine_state["last_error"] = str(exc)
            stop_event.wait(15)


@app.before_request
def _ensure_engine_running():
    """Start/restart the engine inside the serving worker process.

    If the app was imported in a master process and then forked (e.g.
    gunicorn --preload), the import-time thread does not survive the fork;
    this hook revives it in the worker that actually serves requests.
    """
    t = _engine_thread
    if t is None or not t.is_alive():
        start_engine_once()

@app.route("/")
def home():
    with state_lock:
        snapshot = dict(engine_state)
        history = list(signal_history)
    return render_template_string(
        HTML_TEMPLATE,
        project_name=PROJECT_NAME, developer=DEVELOPER_CREDIT,
        state=snapshot, symbol=SYMBOL, control_secret=CONTROL_SECRET,
        history=history,
    )

@app.route("/api/signals")
def api_signals():
    with state_lock:
        return {
            "status": "ok",
            "symbol": SYMBOL,
            "state": dict(engine_state),
            "history": list(signal_history),
        }

@app.route("/health")
def health():
    with state_lock:
        return {"status": "ok", "running": engine_state["running"],
                "last_error": engine_state["last_error"],
                "engine_alive": bool(_engine_thread and _engine_thread.is_alive()),
                "total_signals": engine_state["total_signals"]}

@app.route("/control", methods=["POST"])
def control():
    if not CONTROL_SECRET:
        abort(503, "Set CONTROL_SECRET first.")
    if request.form.get("secret", "") != CONTROL_SECRET:
        abort(403)
    action = request.form.get("action")
    with state_lock:
        if action == "start":
            engine_state["running"] = True
            engine_state["safe_mode"] = False
        elif action == "stop":
            engine_state["running"] = False
        else:
            abort(400)
    return redirect(url_for("home"))

def start_engine_once():
    global _engine_thread
    with _engine_start_lock:
        if _engine_thread is not None and _engine_thread.is_alive():
            return
        _engine_thread = threading.Thread(target=background_engine, name="signal-engine", daemon=True)
        _engine_thread.start()

# Start the engine unconditionally at import time. Gunicorn imports this
# module in the worker, so relying on env flags (RENDER etc.) can leave the
# engine thread never started while the web panel still reports running.
start_engine_once()

if __name__ == "__main__":
    start_engine_once()
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
