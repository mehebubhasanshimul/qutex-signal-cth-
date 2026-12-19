import os
import re
import time
import logging
import threading
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests
from flask import Flask, render_template_string, request, redirect, url_for, abort

# =========================================================
# Qutex Signal CTH - Flask + Telegram + Yahoo Finance public chart API (USD pairs only)
# Developer: @SHADOW_JOKER_CTH
# =========================================================

PROJECT_NAME = "Qutex Signal CTH"
VERSION = "2.5.0"
DEVELOPER_CREDIT = "@SHADOW_JOKER_CTH"

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "@qutexsignalcth").strip()
CONTROL_SECRET = os.getenv("CONTROL_SECRET", "").strip()

# Animated direction GIFs: green UP arrow for CALL, red DOWN arrow for PUT.
UP_GIF_URL = "https://media.giphy.com/media/t7sEnf5w7wJ1CEPyy7/giphy.gif"
DOWN_GIF_URL = "https://media.giphy.com/media/R8IoexZa273DT2Nysh/giphy.gif"
SIGNAL_GIF_URL = UP_GIF_URL  # legacy default
RESULT_GIF_URL = UP_GIF_URL

def direction_gif(direction):
    return UP_GIF_URL if "CALL" in str(direction) else DOWN_GIF_URL

# Free public candle API (no key): Yahoo Finance. Twelve Data is used
# only if TWELVEDATA_API_KEY is set.
SYMBOL = os.getenv("QUTEX_SYMBOL", "EURUSD")
EXPIRY_SECONDS = 120
LOOP_PAUSE_SECONDS = 60
DATA_INTERVAL = "1m"
TIMEFRAMES = ["1m", "5m", "15m"]
TWELVEDATA_API_KEY = os.getenv("TWELVEDATA_API_KEY", "").strip()
# Optional read-only Quotex OTC candles via OTCharts (MIT examples,
# otcharts/quotex-api). Its own API key only: NO Quotex login, password,
# SSID/session, and it cannot place trades. Unset = Yahoo only.
OTCHARTS_API_KEY = os.getenv("OTCHARTS_API_KEY", "").strip()
OTC_SYMBOLS = {"EURUSD": "EURUSD_otc", "GBPUSD": "GBPUSD_otc",
               "USDJPY": "USDJPY_otc", "AUDUSD": "AUDUSD_otc"}  # free-tier USD pairs
# USD pairs only catalogue (no crypto).
# Forex/stocks/indices: Yahoo Finance public chart API (no key; may be
# delayed, markets closed on weekends). Twelve Data optional with key.
MARKETS = {
 "EURUSD": {"label":"EUR/USD","group":"Forex USD","yahoo":"EURUSD=X","td":"EUR/USD"},
 "GBPUSD": {"label":"GBP/USD","group":"Forex USD","yahoo":"GBPUSD=X","td":"GBP/USD"},
 "USDJPY": {"label":"USD/JPY","group":"Forex USD","yahoo":"USDJPY=X","td":"USD/JPY"},
 "AUDUSD": {"label":"AUD/USD","group":"Forex USD","yahoo":"AUDUSD=X","td":"AUD/USD"},
 "NZDUSD": {"label":"NZD/USD","group":"Forex USD","yahoo":"NZDUSD=X","td":"NZD/USD"},
 "USDCAD": {"label":"USD/CAD","group":"Forex USD","yahoo":"USDCAD=X","td":"USD/CAD"},
 "USDCHF": {"label":"USD/CHF","group":"Forex USD","yahoo":"USDCHF=X","td":"USD/CHF"},
 "XAUUSD": {"label":"Gold XAU/USD","group":"Metals USD","yahoo":"GC=F","td":"XAU/USD"},
 "XAGUSD": {"label":"Silver XAG/USD","group":"Metals USD","yahoo":"SI=F","td":"XAG/USD"},
 "AAPL": {"label":"Apple AAPL (USD)","group":"Stocks USD","yahoo":"AAPL","td":"AAPL"},
 "TSLA": {"label":"Tesla TSLA (USD)","group":"Stocks USD","yahoo":"TSLA","td":"TSLA"},
 "NVDA": {"label":"NVIDIA NVDA (USD)","group":"Stocks USD","yahoo":"NVDA","td":"NVDA"},
 "MSFT": {"label":"Microsoft MSFT (USD)","group":"Stocks USD","yahoo":"MSFT","td":"MSFT"},
 "AMZN": {"label":"Amazon AMZN (USD)","group":"Stocks USD","yahoo":"AMZN","td":"AMZN"},
 "SPX": {"label":"S&P 500 (USD)","group":"Indices USD","yahoo":"^GSPC","td":"SPX"},
 "NASDAQ": {"label":"Nasdaq (USD)","group":"Indices USD","yahoo":"^IXIC","td":"IXIC"},
 "DJI": {"label":"Dow Jones (USD)","group":"Indices USD","yahoo":"^DJI","td":"DJI"},
}
for _k, _v in OTC_SYMBOLS.items():
    MARKETS[_k]["otc"] = _v
if SYMBOL not in MARKETS: SYMBOL = "EURUSD"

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
    "active_filters": "AI Ensemble: EMA+MACD+RSI+Stoch+Bollinger+ROC+VWAP",
    "version": VERSION,
    "telegram_status": "Unknown",
    "last_indicators": None,
    "last_confidence": None,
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
.arrow{display:inline-block;font-size:22px;line-height:1;margin-right:6px}
.arrow.up{animation:upBounce 1s ease-in-out infinite;filter:drop-shadow(0 0 8px #22c55e)}
.arrow.down{animation:downBounce 1s ease-in-out infinite;filter:drop-shadow(0 0 8px #ef4444)}
@keyframes upBounce{0%,100%{transform:translateY(3px)}50%{transform:translateY(-5px)}}
@keyframes downBounce{0%,100%{transform:translateY(-3px)}50%{transform:translateY(5px)}}
.dir-gif{width:74px;height:54px;object-fit:cover;border-radius:12px;border:1px solid #334155}
.sig-head{display:flex;align-items:center;gap:12px}
@media(prefers-reduced-motion:reduce){.arrow{animation:none}}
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
<div class="sub">Developer: {{ developer }} · v{{ version }} · Multi-Market AI Ensemble · 2-Min Expiry Signals</div>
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

<h2>🌍 Market Selector — USD Pairs Only (Forex · Gold · Stocks · Indices)</h2>
<form method="get" style="display:flex;gap:8px;flex-wrap:wrap">
<select name="market" style="flex:1;min-width:200px;padding:12px;border-radius:12px;background:#0b1120;color:#e5edf8;border:1px solid #334155;font-size:15px">
{% for k,v in markets.items() %}<option value="{{k}}" {% if k==selected %}selected{% endif %}>{{v.group}} — {{v.label}}</option>{% endfor %}
</select><button style="padding:12px 22px;border:0;border-radius:12px;background:linear-gradient(90deg,#2563eb,#7c3aed);color:#fff;font-weight:800">Analyze</button></form>
{% if analysis %}<div class="sig" style="margin-top:12px"><div class="meta" style="font-size:14px;line-height:1.9">
{% if analysis.error %}⚠ {{analysis.label}}: {{analysis.error}} (market may be closed){% else %}
<b>{{analysis.label}}</b> ({{analysis.group}}) · {{analysis.direction}} · Price <b>{{analysis.price}}</b><br>
🎯 Confidence <b>{{analysis.confidence}}%</b> · Backtest <b>{{analysis.backtest_win_rate}}%</b> / {{analysis.backtest_samples}} candles · RSI <b>{{analysis.rsi}}</b><br>
{{analysis.reasons|join(", ")}} · Source <b>{{analysis.data_source}}</b>{% endif %}</div></div>{% endif %}
<h2>🎯 Accuracy (this session)</h2>
<div class="stats">
<div class="stat"><div class="k">Accuracy</div><div class="v {% if stats.accuracy is not none and stats.accuracy >= 55 %}green{% elif stats.accuracy is not none and stats.accuracy >= 45 %}yellow{% else %}red{% endif %}">{{ stats.accuracy if stats.accuracy is not none else "—" }}{% if stats.accuracy is not none %}%{% endif %}</div></div>
<div class="stat"><div class="k">Last 10 / 20</div><div class="v" style="font-size:15px">{{ stats.accuracy_last10 if stats.accuracy_last10 is not none else "—" }}% / {{ stats.accuracy_last20 if stats.accuracy_last20 is not none else "—" }}%</div></div>
<div class="stat"><div class="k">CALL / PUT Acc</div><div class="v" style="font-size:15px"><span class="green">{{ stats.call_accuracy if stats.call_accuracy is not none else "—" }}%</span> / <span class="red">{{ stats.put_accuracy if stats.put_accuracy is not none else "—" }}%</span></div></div>
<div class="stat"><div class="k">Streak</div><div class="v" style="font-size:16px">{{ stats.streak }} {{ stats.streak_type or "" }}</div></div>
<div class="stat"><div class="k">Settled</div><div class="v blue">{{ stats.settled }}</div></div>
<div class="stat"><div class="k">Pending</div><div class="v yellow">{{ stats.pending }}</div></div>
<div class="stat"><div class="k">Avg Move</div><div class="v" style="font-size:15px">{{ stats.avg_move_pct if stats.avg_move_pct is not none else "—" }}{% if stats.avg_move_pct is not none %}%{% endif %}</div></div>
<div class="stat"><div class="k">Telegram</div><div class="v" style="font-size:14px">{{ state.telegram_status }}</div></div>
</div>
{% if state.last_indicators %}
<h2>📊 Latest Indicators</h2>
<div class="sig"><div class="meta" style="font-size:14px;line-height:1.9">
🎯 Confidence <b>{{ state.last_indicators.confidence }}%</b> · {{ state.last_indicators.reasons|join(", ") }}<br>
RSI <b>{{ state.last_indicators.rsi }}</b> · MACD Hist <b>{{ state.last_indicators.macd_hist }}</b> · Stoch K/D <b>{{ state.last_indicators.stoch_k }}/{{ state.last_indicators.stoch_d }}</b><br>
EMA8 <b>{{ state.last_indicators.ema_fast }}</b> · EMA21 <b>{{ state.last_indicators.ema_slow }}</b> · ATR <b>{{ state.last_indicators.atr }}</b><br>
{% if state.last_indicators.timeframes %}⏱ Timeframes: {% for tf, t in state.last_indicators.timeframes.items() %}<b>{{ tf }}</b> {{ t.trend or "—" }}{% if not loop.last %} · {% endif %}{% endfor %} · Source <b>{{ state.last_indicators.data_source }}</b>{% endif %}
</div></div>
{% endif %}
{% if state.last_indicators %}<div class="notice">🧠 AI Ensemble backtest (walk-forward, measured): <b>{{ state.last_indicators.backtest_win_rate }}%</b> over <b>{{ state.last_indicators.backtest_samples }}</b> candles · Source <b>{{ state.last_indicators.data_source }}</b><br>No 70% or profit guarantee — live accuracy above is the real result.</div>{% endif %}
{% if state.last_error %}<div class="error">⚠ {{ state.last_error }}</div>{% endif %}

<h2>📡 Live Signals</h2>
{% if history %}
{% for s in history %}
<div class="sig {{ 'call' if 'CALL' in s.direction else 'put' }}">
<div class="sig-top"><span class="sig-head"><img class="dir-gif" src="{{ up_gif if 'CALL' in s.direction else down_gif }}" alt="{{ 'Up arrow' if 'CALL' in s.direction else 'Down arrow' }}" loading="lazy"><span class="dir {{ 'call' if 'CALL' in s.direction else 'put' }}"><span class="arrow {{ 'up' if 'CALL' in s.direction else 'down' }}">{{ '⬆' if 'CALL' in s.direction else '⬇' }}</span>{{ s.direction }}</span></span><span class="res {{ s.result }}">{{ '⏳ ' if s.result=='PENDING' else '' }}{{ s.result }}</span></div>
<div class="price">{{ s.symbol }} · {{ "%.5f"|format(s.entry) }}{% if s.exit %}<span class="arr">→</span>{{ "%.5f"|format(s.exit) }}{% endif %}</div>
<div class="meta">🕒 <b>{{ s.time }}</b> · ⏳ Expiry <b>{{ s.expiry }}</b>{% if s.move_pct is not none %} · Move <b>{{ "%+.4f"|format(s.move_pct) }}%</b>{% endif %}<br>
🎯 Confidence <b>{{ s.confidence }}%</b> · Backtest WR <b>{{ s.backtest_win_rate }}%</b> · {{ s.reasons|join(", ") }}<br>
RSI <b>{{ s.rsi }}</b> · MACD <b>{{ s.macd_hist }}</b> · Stoch <b>{{ s.stoch }}</b> · ATR <b>{{ s.atr }}</b></div>
</div>
{% endfor %}
{% else %}
<div class="empty">📭 এখনো কোনো সিগন্যাল আসেনি — ইঞ্জিন চালু থাকলে নতুন সিগন্যাল এখানে সুন্দর বক্সে দেখাবে (পেজ প্রতি ৩০ সেকেন্ডে অটো-রিফ্রেশ হয়)।</div>
{% endif %}

{% if control_enabled %}
<form method="post" action="/control" class="actions">
<input type="password" name="secret" placeholder="Control secret" autocomplete="current-password" style="padding:11px 14px;border-radius:999px;border:1px solid #334155;background:#0b1120;color:#e5edf8;margin-right:8px">
<button name="action" value="{{ 'stop' if state.running else 'start' }}" class="{{ 'stop' if state.running else 'start' }}">{{ '⏹ Stop Engine' if state.running else '▶ Start Engine' }}</button>
</form>
{% else %}
<div class="notice">Set CONTROL_SECRET in environment variables to enable protected Start/Stop controls.</div>
{% endif %}
<div class="notice"><b>Data:</b> Yahoo Finance public candles, USD pairs only (no BTC/crypto, no Binance). Optional read-only Quotex OTC candles via OTCharts key (no broker login/session, cannot trade). AI ensemble + walk-forward backtest shown; no accuracy is guaranteed. <b>Settlement:</b> entry close vs close at 2-min expiry. Session stats reset when the server restarts.<br>⚠ Educational signals only — past accuracy does not guarantee future results or profit. Trade at your own risk.</div>
<div class="footer">{{ developer }} · {{ project_name }}</div>
</div>
</body></html>
"""

def utc_now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

_TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{20,}")

def redact(text):
    """Strip anything token-shaped before it can reach logs or the UI."""
    return _TOKEN_RE.sub("[redacted]", str(text))

def safe_error(kind, exc=None):
    """Public error text: category + HTTP status only, never raw exceptions,
    URLs or credentials (a Telegram exception embeds the bot token)."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if kind == "telegram":
        return f"Telegram delivery failed (HTTP {status}). Check bot token in Render env." if status else "Telegram delivery failed. Check bot token in Render env."
    if kind == "market":
        return "Market data unavailable (retrying automatically)."
    return "Engine error (retrying automatically)."

def compute_stats(history):
    settled = [h for h in history if h.get("result") in ("WIN", "LOSS", "DRAW")]
    wins = sum(1 for h in settled if h["result"] == "WIN")
    losses = sum(1 for h in settled if h["result"] == "LOSS")
    draws = sum(1 for h in settled if h["result"] == "DRAW")
    decided = wins + losses
    def acc(rows):
        w = sum(1 for h in rows if h["result"] == "WIN")
        l = sum(1 for h in rows if h["result"] == "LOSS")
        return round(w / (w + l) * 100, 1) if (w + l) else None
    streak, streak_type = 0, None
    for h in settled:
        if h["result"] == "DRAW":
            continue
        if streak_type is None:
            streak_type, streak = h["result"], 1
        elif h["result"] == streak_type:
            streak += 1
        else:
            break
    moves = [h["move_pct"] for h in settled if h.get("move_pct") is not None]
    return {
        "settled": len(settled), "wins": wins, "losses": losses, "draws": draws,
        "accuracy": round(wins / decided * 100, 1) if decided else None,
        "accuracy_last10": acc(settled[:10]),
        "accuracy_last20": acc(settled[:20]),
        "call_accuracy": acc([h for h in settled if "CALL" in h["direction"]]),
        "put_accuracy": acc([h for h in settled if "PUT" in h["direction"]]),
        "streak": streak, "streak_type": streak_type,
        "avg_move_pct": round(sum(moves) / len(moves), 4) if moves else None,
        "pending": sum(1 for h in history if h.get("result") == "PENDING"),
    }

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
        if not r.ok or not r.json().get("ok"):
            raise requests.HTTPError(response=r)
        with state_lock:
            engine_state["telegram_status"] = "OK"
        return True
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning("Telegram delivery failed (HTTP %s)", status)
        with state_lock:
            engine_state["telegram_status"] = f"Failed (HTTP {status})" if status else "Failed"
            engine_state["last_error"] = safe_error("telegram", exc)
        return False

def _df_from_rows(rows):
    df = pd.DataFrame(rows)
    df["Datetime"] = pd.to_datetime(df["_open_ms"], unit="ms", utc=True)
    df.set_index("Datetime", inplace=True)
    df.drop(columns=["_open_ms"], inplace=True)
    return df[~df.index.duplicated(keep="last")].sort_index()

def fetch_twelvedata_klines(interval="1m", limit=100, cfg=None):
    if not TWELVEDATA_API_KEY:
        return None
    r = requests.get("https://api.twelvedata.com/time_series",
                     params={"symbol": cfg.get("td","EUR/USD"), "interval": interval,
                             "outputsize": limit, "apikey": TWELVEDATA_API_KEY}, timeout=15)
    r.raise_for_status()
    vals = r.json().get("values", [])
    rows = [{"Open": float(k["open"]), "High": float(k["high"]), "Low": float(k["low"]),
             "Close": float(k["close"]), "Volume": float(k.get("volume") or 0),
             "_open_ms": int(pd.Timestamp(k["datetime"], tz="UTC").timestamp() * 1000)}
            for k in reversed(vals)]
    return _df_from_rows(rows) if rows else None

def fetch_yahoo_klines(interval="1m", limit=300, cfg=None):
    rng = {"1m": "2d", "5m": "5d", "15m": "1mo"}[interval]
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{cfg['yahoo']}",
                     params={"interval": interval, "range": rng}, timeout=15,
                     headers={"User-Agent": "Mozilla/5.0 QutexSignalCTH/2.3"})
    r.raise_for_status()
    res = (r.json().get("chart", {}).get("result") or [None])[0]
    if not res or not res.get("timestamp"):
        return None
    q = res["indicators"]["quote"][0]
    rows = []
    for i, ts in enumerate(res["timestamp"]):
        if None in (q["open"][i], q["high"][i], q["low"][i], q["close"][i]):
            continue
        rows.append({"Open": float(q["open"][i]), "High": float(q["high"][i]),
                     "Low": float(q["low"][i]), "Close": float(q["close"][i]),
                     "Volume": float(q.get("volume", [0]*len(res["timestamp"]))[i] or 0),
                     "_open_ms": int(ts) * 1000})
    return _df_from_rows(rows[-limit:]) if rows else None

def _otcharts_rows(payload):
    bars = payload if isinstance(payload, list) else (
        payload.get("candles") or payload.get("bars") or payload.get("data") or [])
    rows = []
    for k in bars:
        if not isinstance(k, dict):
            continue
        ts = k.get("time", k.get("timestamp", k.get("t")))
        o, h, l, c = (k.get("open", k.get("o")), k.get("high", k.get("h")),
                      k.get("low", k.get("l")), k.get("close", k.get("c")))
        if None in (ts, o, h, l, c):
            continue
        ts = float(ts)
        rows.append({"Open": float(o), "High": float(h), "Low": float(l),
                     "Close": float(c), "Volume": float(k.get("volume", k.get("v") or 0)),
                     "_open_ms": int(ts if ts > 1e12 else ts * 1000)})
    return rows

def fetch_otcharts_klines(interval="1m", limit=300, cfg=None):
    """Read-only Quotex OTC candles (no broker login/session, no trading)."""
    symbol = (cfg or {}).get("otc")
    if not OTCHARTS_API_KEY or not symbol:
        return None
    tf = {"1m": 60, "5m": 300, "15m": 900}[interval]
    r = requests.get("https://otcharts.com/v1/candles",
                     params={"venue": "quotex", "symbol": symbol, "tf": tf,
                             "limit": min(limit, 1000)},
                     headers={"Authorization": f"Bearer {OTCHARTS_API_KEY}"}, timeout=15)
    r.raise_for_status()
    rows = _otcharts_rows(r.json())
    return _df_from_rows(rows[-limit:]) if rows else None


def market_sources(cfg):
    # Quotex OTC is a different book from real forex: if the optional
    # read-only OTCharts key is set, use it alone for OTC pairs instead of
    # median-mixing two different prices. Otherwise Yahoo (+TwelveData).
    if OTCHARTS_API_KEY and cfg.get("otc"):
        return [("QuotexOTC-OTCharts", fetch_otcharts_klines),
                ("Yahoo", fetch_yahoo_klines)]
    return [("Yahoo", fetch_yahoo_klines), ("TwelveData", fetch_twelvedata_klines)]

def fetch_candles(interval="1m", limit=300, market=None):
    """Ensemble candles: median OHLC across free public sources aligned by time.
    Falls back to the first healthy source; never uses Binance."""
    cfg = MARKETS.get(market or SYMBOL, MARKETS[SYMBOL])
    started = time.monotonic(); frames = []; used = []
    for name, fn in market_sources(cfg):
        try:
            df = fn(interval, limit, cfg)
            if df is not None and len(df) >= 30:
                frames.append(df); used.append(name)
                if name.startswith("QuotexOTC"):
                    break  # OTC book alone; Yahoo is only a fallback
        except Exception as exc:
            logger.warning("%s candles failed (%s)", name, type(exc).__name__)
    if not frames:
        with state_lock:
            engine_state["last_error"] = safe_error("market")
            engine_state["latency_ms"] = int((time.monotonic() - started) * 1000)
        return None, None
    if len(frames) == 1:
        df = frames[0]
    else:
        df = pd.concat(frames).groupby(level=0).median(numeric_only=True).sort_index()
    df = df.tail(limit)
    with state_lock:
        engine_state["last_data_timestamp"] = df.index[-1].strftime("%Y-%m-%d %H:%M:%S UTC")
        engine_state["latency_ms"] = int((time.monotonic() - started) * 1000)
        engine_state["last_error"] = None
    return df, "+".join(used)

def timeframe_trends(market=None):
    trends = {}
    for tf in TIMEFRAMES:
        df, source = fetch_candles(tf, 60, market)
        if df is None:
            trends[tf] = {"trend": None, "source": None}; continue
        data = compute_indicators(df)
        if data.empty:
            trends[tf] = {"trend": None, "source": source}; continue
        last = data.iloc[-1]
        trends[tf] = {"trend": "CALL" if float(last["EMA_Fast"]) >= float(last["EMA_Slow"]) else "PUT",
                      "source": source, "close": round(float(last["Close"]), 2)}
    return trends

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
    mid = close.rolling(20, min_periods=20).mean(); sd = close.rolling(20, min_periods=20).std()
    data["BB_Pct"] = (close - (mid - 2 * sd)) / (4 * sd).replace(0, np.nan)
    data["ROC"] = close.pct_change(5) * 100
    typical = (high + low + close) / 3
    vol = data["Volume"].fillna(0)
    data["VWAP"] = ((typical * vol).rolling(30, min_periods=10).sum() /
                    vol.rolling(30, min_periods=10).sum().replace(0, np.nan))
    # Forex/index feeds often report zero volume: fall back to typical-price mean.
    data["VWAP"] = data["VWAP"].fillna(typical.rolling(30, min_periods=10).mean())

    return data.replace([np.inf, -np.inf], np.nan).dropna()

def ensemble_scores(data):
    """Vectorised AI-ensemble vote (-100..100) from 8 models; same code live+backtest."""
    def sgn(cond): return np.where(cond, 1.0, -1.0)
    parts = [
        (sgn(data["EMA_Fast"] >= data["EMA_Slow"]), 22),
        (sgn(data["MACD_Hist"] >= 0), 18),
        (sgn(data["RSI"] >= 50), 12),
        (sgn(data["Stoch_K"] >= data["Stoch_D"]), 10),
        (sgn(data["Close"] >= data["EMA_Slow"]), 12),
        (sgn(data["ROC"] >= 0), 10),
        (sgn(data["Close"] >= data["VWAP"]), 8),
        (np.where(data["BB_Pct"] < 0.15, 1.0, np.where(data["BB_Pct"] > 0.85, -1.0, sgn(data["BB_Pct"] >= 0.5))), 8),
    ]
    # 2-minute horizon is mean-reverting in walk-forward tests, so the
    # ensemble is traded contrarian (overbought -> PUT, oversold -> CALL).
    return -sum(v * w for v, w in parts)

def backtest_win_rate(df, horizon=2):
    """Walk-forward backtest: signal at candle i settled at i+horizon (no leakage)."""
    if df is None or len(df) < 40:
        return 50.0, 0
    scores = ensemble_scores(df)
    fut = df["Close"].shift(-horizon) - df["Close"]
    valid = fut.notna() & fut.ne(0) & (scores != 0)
    count = int(valid.sum())
    if count == 0:
        return 50.0, 0
    correct = (((scores > 0) & (fut > 0)) | ((scores < 0) & (fut < 0))) & valid
    return round(float(correct.sum()) / count * 100, 1), count

def generate_signal(market=None):
    market = market if market in MARKETS else SYMBOL
    raw, source = fetch_candles("1m", 720, market)
    if raw is None:
        return None, "Market data unavailable"
    data = compute_indicators(raw)
    if data.empty:
        return None, "Not enough clean candles"

    latest = data.iloc[-1]
    candle_time = data.index[-1]

    fast = float(latest["EMA_Fast"])
    slow = float(latest["EMA_Slow"])

    rsi = float(latest["RSI"]); macd_hist = float(latest["MACD_Hist"])
    stoch_k = float(latest["Stoch_K"]); stoch_d = float(latest["Stoch_D"])
    atr = float(latest["ATR"]); price = float(latest["Close"])
    # Confluence score: each indicator votes, weighted. Confidence is the
    # share of total weight agreeing with the chosen direction (50-97%).
    score = float(ensemble_scores(data)[-1])
    direction = "CALL 🟢" if score >= 0 else "PUT 🔴"
    win_rate, samples = backtest_win_rate(data)
    # Confidence = ensemble agreement blended with measured backtest (not a promise).
    confidence = round(min(78.0, max(50.0, 50 + abs(score) * 0.22 + max(0.0, win_rate - 50) * 0.5)), 1)
    reasons = [f"AI mean-reversion ensemble {score:+.0f}/100", f"Backtest {win_rate}%/{samples}"]
    trends = timeframe_trends(market)
    tf_agree = sum(1 for t in trends.values() if t.get("trend") and (t["trend"] == "CALL") == (score >= 0))
    tf_total = sum(1 for t in trends.values() if t.get("trend"))
    if tf_total:
        confidence = round(min(97.0, max(50.0, confidence + (tf_agree / tf_total - 0.5) * 12)), 1)
        reasons.append(f"TF {tf_agree}/{tf_total} agree")

    # Regime/noise filter (idea reviewed from QxbrokerFutures README;
    # no code copied, no martingale): quiet/consolidating markets get
    # lower confidence, clean trending volatility keeps it.
    atr_pct = float((data["ATR"] / data["Close"] * 100).rank(pct=True).iloc[-1] * 100)
    body = abs(float(latest["Close"]) - float(latest["Open"]))
    rng = max(float(latest["High"]) - float(latest["Low"]), 1e-12)
    regime = "volatile" if atr_pct >= 80 else "quiet" if atr_pct <= 25 else "normal"
    if regime == "quiet":
        confidence = round(max(50.0, confidence - 6), 1)
    elif regime == "volatile" and body / rng >= 0.6:
        confidence = round(min(97.0, confidence + 3), 1)
    reasons.append(f"Regime {regime} ATR%ile {atr_pct:.0f}")

    return {
        "regime": regime, "atr_percentile": round(atr_pct, 1),
        "price": float(latest["Close"]),
        "direction": direction,
        "rsi": float(latest["RSI"]),
        "macd": float(latest["MACD_Hist"]),
        "stoch": float(latest["Stoch_K"]),
        "atr": float(latest["ATR"]),
        "backtest_win_rate": win_rate,
        "samples": samples,
        "confidence": confidence,
        "reasons": reasons,
        "ema_fast": fast, "ema_slow": slow, "stoch_d": stoch_d,
        "timeframes": trends, "data_source": source,
        "candle_time": candle_time,
        "symbol": market, "label": MARKETS[market]["label"], "group": MARKETS[market]["group"],
    }, None

def evaluate_settlement(entry_price, direction, df, expiry_time):
    """Strict binary settlement: close vs close."""
    if df is None or df.empty:
        return "UNAVAILABLE", entry_price, 0.0
    # Exit = close of the 1m candle that closes at expiry (opens expiry-60s).
    target_open = expiry_time - pd.Timedelta(seconds=60)
    candle = df[df.index == target_open]
    if candle.empty:
        past = df[df.index <= target_open]
        if past.empty:
            return "UNAVAILABLE", entry_price, 0.0
        exit_price = float(past.iloc[-1]["Close"])
    else:
        exit_price = float(candle.iloc[0]["Close"])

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
    logger.info("Engine started — USD pairs AI ensemble, %s", SYMBOL)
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
                engine_state["last_confidence"] = sig["confidence"]
                engine_state["last_indicators"] = {
                    "rsi": round(sig["rsi"], 1), "macd_hist": round(sig["macd"], 4),
                    "stoch_k": round(sig["stoch"], 1), "stoch_d": round(sig["stoch_d"], 1),
                    "atr": round(sig["atr"], 5), "ema_fast": round(sig["ema_fast"], 2),
                    "ema_slow": round(sig["ema_slow"], 2),
                    "confidence": sig["confidence"], "reasons": sig["reasons"], "timeframes": sig.get("timeframes"), "data_source": sig.get("data_source"), "backtest_win_rate": sig["backtest_win_rate"], "backtest_samples": sig["samples"],
                }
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
                "macd_hist": round(sig["macd"], 4),
                "atr": round(sig["atr"], 5),
                "ema_fast": round(sig["ema_fast"], 2),
                "ema_slow": round(sig["ema_slow"], 2),
                "confidence": sig["confidence"],
                "reasons": sig["reasons"],
                "timeframes": sig.get("timeframes"),
                "data_source": sig.get("data_source"),
                "move_pct": None,
                "result": "PENDING",
            }
            with state_lock:
                signal_history.insert(0, record)
                del signal_history[MAX_HISTORY:]

            signal_msg = (
                f"⚡ <b>QUTEX PRO — AI ENSEMBLE SIGNAL</b> ⚡\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Symbol:</b> <code>{sig['symbol']}</code>\n"
                f"💰 <b>Entry Price:</b> <code>{entry_price:.5f}</code>\n"
                f"📈 <b>Direction:</b> <b>{sig['direction']}</b>\n"
                f"⏳ <b>Expiry:</b> <code>{expiry_time.strftime('%H:%M:%S UTC')}</code> (2 min)\n"
                f"🎯 <b>Confidence:</b> <code>{sig['confidence']}%</code> ({ ', '.join(sig['reasons'])})\n"
                f"📐 <b>Backtest Win Rate:</b> <code>{sig['backtest_win_rate']}%</code> ({sig['samples']} samples)\n"
                f"📊 <b>Indicators:</b>\n"
                f"• RSI: <code>{sig['rsi']:.1f}</code> | MACD: <code>{sig['macd']:.4f}</code>\n"
                f"• Stoch %K: <code>{sig['stoch']:.1f}</code> | ATR: <code>{sig['atr']:.5f}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"⚠ Educational signal only — no profit is guaranteed.\n"
                f"👨‍💻 <b>{DEVELOPER_CREDIT}</b>"
            )
            send_telegram(signal_msg, direction_gif(sig["direction"]))

            wait_secs = max(0, (expiry_time - pd.Timestamp.now(tz="UTC")).total_seconds())
            if not interruptible_wait(wait_secs):
                continue

            future_df, _src = fetch_candles("1m", 720, sig["symbol"])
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
                record["move_pct"] = round(diff / entry_price * 100, 4) if entry_price else None
                record["settled_time"] = utc_now_text()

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
            send_telegram(result_msg, direction_gif(sig["direction"]))

            interruptible_wait(LOOP_PAUSE_SECONDS)

        except Exception as exc:
            logger.warning("Engine error (%s)", type(exc).__name__)
            with state_lock:
                engine_state["last_error"] = safe_error("engine", exc)
            stop_event.wait(15)


@app.before_request
def _ensure_engine_running():
    """Start/restart the engine inside the serving worker process.

    If the app was imported in a master process and then forked (e.g.
    gunicorn --preload), the import-time thread does not survive the fork;
    this hook revives it in the worker that actually serves requests.
    """
    if os.getenv("QUTEX_DISABLE_ENGINE") == "1":
        return
    t = _engine_thread
    if t is None or not t.is_alive():
        start_engine_once()

_analysis_cache = {}
def analyze_market(market):
    now = time.time()
    hit = _analysis_cache.get(market)
    if hit and now - hit[0] < 60:
        return hit[1]
    sig, err = generate_signal(market)
    if sig is None:
        out = {"symbol": market, "label": MARKETS[market]["label"], "group": MARKETS[market]["group"], "error": err}
    else:
        out = {"symbol": market, "label": sig["label"], "group": sig["group"],
               "direction": sig["direction"], "price": sig["price"],
               "confidence": sig["confidence"], "backtest_win_rate": sig["backtest_win_rate"],
               "backtest_samples": sig["samples"], "rsi": round(sig["rsi"],1),
               "data_source": sig["data_source"], "reasons": sig["reasons"],
               "timeframes": sig["timeframes"]}
    _analysis_cache[market] = (now, out)
    return out

@app.route("/api/analysis")
def api_analysis():
    market = request.args.get("market", SYMBOL).upper()
    if market not in MARKETS:
        return {"status": "error", "error": "Unknown market", "markets": list(MARKETS)}, 400
    return {"status": "ok", "version": VERSION, "analysis": analyze_market(market),
            "disclaimer": "Educational only. No accuracy or profit guaranteed."}

@app.route("/api/markets")
def api_markets():
    return {"status": "ok", "markets": [{"symbol": k, "label": v["label"], "group": v["group"]} for k, v in MARKETS.items()]}

@app.route("/")
def home():
    selected = request.args.get("market", SYMBOL).upper()
    if selected not in MARKETS: selected = SYMBOL
    analysis = analyze_market(selected) if "market" in request.args else None
    with state_lock:
        snapshot = dict(engine_state)
        history = list(signal_history)
    return render_template_string(
        HTML_TEMPLATE,
        project_name=PROJECT_NAME, developer=DEVELOPER_CREDIT, version=VERSION,
        state=snapshot, symbol=SYMBOL, control_enabled=bool(CONTROL_SECRET),
        history=history, stats=compute_stats(history), markets=MARKETS, selected=selected, analysis=analysis,
        up_gif=UP_GIF_URL, down_gif=DOWN_GIF_URL,
    )

@app.route("/api/signals")
def api_signals():
    with state_lock:
        history = list(signal_history)
        return {
            "status": "ok", "version": VERSION,
            "symbol": SYMBOL,
            "state": dict(engine_state),
            "stats": compute_stats(history),
            "history": history,
            "disclaimer": "Educational signals only. Past accuracy does not guarantee future results or profit.",
        }

@app.route("/health")
def health():
    with state_lock:
        return {"status": "ok", "version": VERSION, "running": engine_state["running"],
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
if os.getenv("QUTEX_DISABLE_ENGINE") != "1":
    start_engine_once()

if __name__ == "__main__":
    start_engine_once()
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
