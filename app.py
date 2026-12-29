import os, time, gzip, json, requests
import streamlit as st
import pandas as pd
import numpy as np
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="QuantX Pro AI Algo Suite", page_icon="⚡", layout="wide")
IST = pytz.timezone('Asia/Kolkata')
TODAY = datetime.now(IST).strftime("%Y-%m-%d")
T_FILE = "daily_token.json"

def get_saved():
    if os.path.exists(T_FILE):
        try:
            d = json.load(open(T_FILE))
            if d.get("date") != TODAY: d["token"] = ""
            return d
        except Exception: pass
    return {"date": TODAY, "token": "", "key": "", "sec": "", "tg_tok": "", "tg_id": ""}

def save_day(tok, k="", s="", tg_t="", tg_i=""):
    old = get_saved()
    json.dump({
        "date": TODAY, "token": tok,
        "key": k or old.get("key", ""), "sec": s or old.get("sec", ""),
        "tg_tok": tg_t if tg_t != "" else old.get("tg_tok", ""),
        "tg_id": tg_i if tg_i != "" else old.get("tg_id", "")
    }, open(T_FILE, "w"))

sv = get_saved()
for k, v in [("bot_running", False), ("exec_syms", []), ("logs", []), ("tok", sv["token"]), ("kill_triggered", False)]:
    if k not in st.session_state: st.session_state[k] = v

if st.session_state.bot_running: st_autorefresh(interval=45000, key="ref")

INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024"
}

def send_tg(msg):
    d = get_saved()
    if d.get("tg_tok") and d.get("tg_id"):
        try:
            u = f"https://telegram.org{d['tg_tok']}/sendMessage"
            requests.post(u, json={"chat_id": d["tg_id"], "text": f"QuantX Algo:\n{msg}"}, timeout=5)
        except Exception: pass

def get_clients():
    cfg = upstox_client.Configuration()
    cfg.access_token = st.session_state.tok.strip()
    cl = upstox_client.ApiClient(cfg)
    return (
        upstox_client.HistoryApi(cl),
        upstox_client.MarketQuoteApi(cl),
        upstox_client.OrderApi(cl),
        upstox_client.PortfolioApi(cl),
        upstox_client.UserApi(cl)
    )

@st.cache_data(ttl=3600)
def load_fo():
    u = "".join(["ht", "tps://assets.", "upstox", ".com/market-quote/instruments/exchange/NSE.json.gz"])
    data = json.loads(gzip.decompress(requests.get(u, timeout=20).content))
    return [x for x in data if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_opt(idx, spot, otype, offset=0):
    nm = "NIFTY" if "NIFTY 50" in idx else "BANKNIFTY"
    stp = 50 if nm == "NIFTY" else 100
    atm = (round(spot / stp) * stp) + (offset * stp)
    now_ms = int(time.time() * 1000)
    opts = [
        x for x in load_fo()
        if (x.get("name") == nm or x.get("underlying_symbol") == nm)
        and float(x.get("strike_price", 0)) == float(atm)
        and x.get("instrument_type") == otype
        and int(x.get("expiry", 0)) >= now_ms
    ]
    opts.sort(key=lambda x: x.get("expiry", 0))
    return opts[0] if opts else None

def compute_quant_metrics(df, curr):
    c = df['close']
    sma25 = float(c.rolling(25).mean().iloc[-1])
    ema9 = float(c.ewm(span=9, adjust=False).mean().iloc[-1])
    ema21 = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    std20 = float(c.rolling(20).std().iloc[-1])
    bb_up = float(c.rolling(20).mean().iloc[-1] + (2 * std20))
    d = c.diff()
    rsi = float((100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))).iloc[-1])
    tr = pd.concat([df['h'] - df['l'], (df['h'] - c.shift()).abs(), (df['l'] - c.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    v_avg = float(df['v'].rolling(10).mean().iloc[-1])
    vol_sp = round(float(df['v'].iloc[-1]) / v_avg, 2) if v_avg > 0 else 1.0
    dev = ((curr - sma25) / sma25) * 100
    return {"sma25": sma25, "ema9": ema9, "ema21": ema21, "bb_up": bb_up, "rsi": rsi, "atr": atr, "vol_sp": vol_sp, "dev": dev}

def place_bracket(mode, api, qty, prod, tok, name, ltpv, sl_pct, tgt_pct, tag):
    slp = round(ltpv * (1 - sl_pct / 100), 1)
    tgtp = round(ltpv * (1 + tgt_pct / 100), 1)
    if mode == "Paper Trading (Safe)":
        m = f"[PAPER] BUY {name} ({qty}) @ ₹{ltpv} | SL: ₹{slp} | TGT: ₹{tgtp}"
        send_tg(m)
        return m
    buy_lim = round(ltpv * 1.005, 1)
    sl_lim = round(slp * 0.99, 1)
    e = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", buy_lim, f"{tag}_In", tok, "LIMIT", "BUY", 0, 0.0, False), "2.0")
    s = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", sl_lim, f"{tag}_SL", tok, "SL", "SELL", 0, slp, False), "2.0")
    t = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", tgtp, f"{tag}_TGT", tok, "LIMIT", "SELL", 0, 0.0, False), "2.0")
    m = f"[LIVE] BUY {name} ({qty}) @ ₹{buy_lim} | ID:{e.data.order_id} | SL:{s.data.order_id} | TGT:{t.data.order_id}"
    send_tg(m)
    return m

def emergency_exit_all(o_api, p_api):
    try: o_api.cancel_multi_order("2.0")
    except Exception: pass
    cnt = 0
    try:
        pos = p_api.get_short_term_positions("2.0").data
        for p in pos:
            if p.quantity != 0:
                side = "SELL" if p.quantity > 0 else "BUY"
                qty = abs(int(p.quantity))
                lim = round(float(p.last_price) * (0.99 if side == "SELL" else 1.01), 1)
                o_api.place_order(upstox_client.PlaceOrderRequest(qty, p.product, "DAY", lim, "PanicExit", p.instrument_token, "LIMIT", side, 0, 0.0, False), "2.0")
                cnt += 1
    except Exception as e: st.error(f"Panic Exit Error: {e}")
    send_tg(f"EMERGENCY EXIT: {cnt} positions closed.")
    return cnt

def run_backtest(tk, s_dev, r_low, sl_pct, tgt_pct):
    h_api, _, _, _, _ = get_clients()
    from_d = (datetime.now(IST) - timedelta(days=90)).strftime("%Y-%m-%d")
    df = pd.DataFrame(h_api.get_historical_candle_data1(tk, "day", TODAY, from_d, "2.0").data.candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
    df['sma25'] = df['close'].rolling(25).mean()
    d = df['close'].diff()
    df['rsi'] = 100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))
    trades = []
    for i in range(25, len(df) - 1):
        dev = ((df['close'].iloc[i] - df['sma25'].iloc[i]) / df['sma25'].iloc[i]) * 100
        if dev <= s_dev and df['rsi'].iloc[i] <= r_low:
            entry = df['close'].iloc[i]
            nxt_h, nxt_l, nxt_c = df['h'].iloc[i+1], df['l'].iloc[i+1], df['close'].iloc[i+1]
            if nxt_l <= entry * (1 - sl_pct/100): trades.append(-sl_pct)
            elif nxt_h >= entry * (1 + tgt_pct/100): trades.append(tgt_pct)
            else: trades.append(((nxt_c - entry) / entry) * 100)
    return trades

def execute_scan(mode, strat, cap, rsk, lots, ptype, s_dev, i_dev, r_low, r_high, sl_pct, tgt_pct, use_atr_sl, max_tr, min_score, strike_off, mkt_guard):
    now_dt = datetime.now(IST)
    now_t = now_dt.strftime("%H:%M:%S")
    from_d = (now_dt - timedelta(days=65)).strftime("%Y-%m-%d")
    p_code = "D" if "Delivery" in ptype else "I"
    h_api, q_api, o_api, p_api, _ = get_clients()

    if mkt_guard and mode == "Live Trading (Real Money)":
        if now_dt.hour == 15 and now_dt.minute >= 15:
            c = emergency_exit_all(o_api, p_api)
            st.warning(f"3:15 PM Auto Square-Off! {c} positions closed.")
            st.session_state.bot_running = False
            return
        if now_dt.hour < 9 or (now_dt.hour == 9 and now_dt.minute < 16) or (now_dt.hour == 15 and now_dt.minute >= 15) or now_dt.hour > 15:
            st.info(f"Market Hours Guard ({now_t} IST): Live orders 9:16 AM - 3:14 PM ke beech hi lagenge.")
            return

    rows = []
    for sym, tk in {**INDICES, **STOCKS}.items():
        try:
            is_i = sym in INDICES
            df = pd.DataFrame(h_api.get_historical_candle_data1(tk, "day", TODAY, from_d, "2.0").data.candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
            curr = float(list(q_api.ltp(symbol=tk, api_version="2.0").data.values())[0].last_price)
            if len(df) >= 26 and curr > 0:
                m = compute_quant_metrics(df, curr)
                score, sig = 0, "WAIT"
                if strat in ("Hybrid AI (Best)", "Mean Reversion (25-MA + RSI)"):
                    if is_i:
                        if m["dev"] <= -abs(i_dev) and m["rsi"] <= r_low:
                            sig, score = "BUY CE 🟢", min(100, int(55 + abs(m["dev"])*8 + (r_low - m["rsi"])*1.5))
                        elif m["dev"] >= abs(i_dev) and m["rsi"] >= r_high:
                            sig, score = "BUY PE 🔴", min(100, int(55 + abs(m["dev"])*8 + (m["rsi"] - r_high)*1.5))
                    elif m["dev"] <= s_dev and m["rsi"] <= r_low:
                        sig, score = "BUY STK 🟢", min(100, int(55 + abs(m["dev"])*5 + (r_low - m["rsi"])*1.5))
                if sig == "WAIT" and strat in ("Hybrid AI (Best)", "Momentum Breakout (EMA + BB)"):
                    if not is_i and curr > m["ema9"] > m["ema21"] and curr >= m["bb_up"] and m["vol_sp"] >= 1.2:
                        sig, score = "BUY STK 🚀", min(100, int(60 + m["vol_sp"]*12))
                    elif is_i and curr > m["ema9"] > m["ema21"] and m["rsi"] > 58:
                        sig, score = "BUY CE 🚀", 70
