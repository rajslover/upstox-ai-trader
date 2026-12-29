import os, time, gzip, json, requests
import streamlit as st
import pandas as pd
import numpy as np
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

IST = pytz.timezone('Asia/Kolkata')
T_FILE = "daily_token.json"
INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024"
}

def today_str(): return datetime.now(IST).strftime("%Y-%m-%d")

def get_saved():
    td = today_str()
    if os.path.exists(T_FILE):
        try:
            d = json.load(open(T_FILE))
            if d.get("date") != td: d["token"] = ""
            return d
        except Exception: pass
    return {"date": td, "token": "", "key": "", "sec": "", "tg_tok": "", "tg_id": ""}

def save_day(tok, k="", s="", tg_t="", tg_i=""):
    old = get_saved()
    json.dump({"date": today_str(), "token": tok, "key": k or old.get("key", ""), "sec": s or old.get("sec", ""), "tg_tok": tg_t if tg_t != "" else old.get("tg_tok", ""), "tg_id": tg_i if tg_i != "" else old.get("tg_id", "")}, open(T_FILE, "w"))

def send_tg(msg):
    d = get_saved()
    if d.get("tg_tok") and d.get("tg_id"):
        try: requests.post(f"https://telegram.org{d['tg_tok']}/sendMessage", json={"chat_id": d["tg_id"], "text": f"QuantX:\n{msg}"}, timeout=5)
        except Exception: pass

def get_clients(tok):
    cfg = upstox_client.Configuration()
    cfg.access_token = tok.strip()
    cl = upstox_client.ApiClient(cfg)
    return upstox_client.HistoryApi(cl), upstox_client.MarketQuoteApi(cl), upstox_client.OrderApi(cl), upstox_client.PortfolioApi(cl), upstox_client.UserApi(cl)

@st.cache_data(ttl=3600)
def cached_fo():
    u = "".join(["ht", "tps://assets.", "upstox", ".com/market-quote/instruments/exchange/NSE.json.gz"])
    data = json.loads(gzip.decompress(requests.get(u, timeout=20).content))
    return [x for x in data if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_opt(idx, spot, otype, offset=0):
    nm = "NIFTY" if "NIFTY 50" in idx else "BANKNIFTY"
    stp = 50 if nm == "NIFTY" else 100
    atm = (round(spot / stp) * stp) + (offset * stp)
    now_ms = int(time.time() * 1000)
    opts = [x for x in cached_fo() if (x.get("name") == nm or x.get("underlying_symbol") == nm) and float(x.get("strike_price", 0)) == float(atm) and x.get("instrument_type") == otype and int(x.get("expiry", 0)) >= now_ms]
    opts.sort(key=lambda x: x.get("expiry", 0))
    return opts[0] if opts else None

def place_bracket(mode, api, qty, prod, tok, name, ltpv, sl_pct, tgt_pct, tag):
    slp, tgtp = round(ltpv * (1 - sl_pct / 100), 1), round(ltpv * (1 + tgt_pct / 100), 1)
    if mode == "Paper Trading (Safe)":
        m = f"[PAPER] BUY {name} ({qty}) @ Rs.{ltpv} | SL: Rs.{slp} | TGT: Rs.{tgtp}"
        send_tg(m)
        return m
    buy_lim, sl_lim = round(ltpv * 1.005, 1), round(slp * 0.99, 1)
    e = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", buy_lim, f"{tag}_In", tok, "LIMIT", "BUY", 0, 0.0, False), "2.0")
    s = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", sl_lim, f"{tag}_SL", tok, "SL", "SELL", 0, slp, False), "2.0")
    t = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", tgtp, f"{tag}_TGT", tok, "LIMIT", "SELL", 0, 0.0, False), "2.0")
    m = f"[LIVE] BUY {name} ({qty}) @ Rs.{buy_lim} | ID:{e.data.order_id} | SL:{s.data.order_id} | TGT:{t.data.order_id}"
    send_tg(m)
    return m

def emergency_exit_all(o_api, p_api):
    try: o_api.cancel_multi_order("2.0")
    except Exception: pass
    cnt = 0
    for p in p_api.get_short_term_positions("2.0").data:
        if p.quantity != 0:
            side = "SELL" if p.quantity > 0 else "BUY"
            lim = round(float(p.last_price) * (0.99 if side == "SELL" else 1.01), 1)
            o_api.place_order(upstox_client.PlaceOrderRequest(abs(int(p.quantity)), p.product, "DAY", lim, "PanicExit", p.instrument_token, "LIMIT", side, 0, 0.0, False), "2.0")
            cnt += 1
    send_tg(f"EMERGENCY EXIT: {cnt} positions closed.")
    return cnt

def render_app():
    TODAY = today_str()
    sv = get_saved()
    for k, v in [("bot_running", False), ("exec_syms", []), ("logs", []), ("tok", sv["token"]), ("kill_triggered", False)]:
        if k not in st.session_state: st.session_state[k] = v
    if st.session_state.bot_running: st_autorefresh(interval=45000, key="ref")
    st.title("⚡ QuantX Pro — Institutional AI Algo Suite")
    t1, t2, t3, t4, t5 = st.tabs(["🤖 Algo Engine", "📊 Portfolio & Risk", "📈 Backtester", "🔑 Token & Telegram", "📜 Audit Logs"])
    with t4:
        st.subheader("1. Daily Upstox Token Setup")
        akey = st.text_input("Upstox API Key", value=sv.get("key", ""), type="password")
        asec = st.text_input("Upstox API Secret", value=sv.get("sec", ""), type="password")
        if akey:
            d = "".join(["ht", "tps://", "api.", "upstox", ".com"])
            q = urlencode({"response_type": "code", "client_id": akey.strip(), "redirect_uri": "https://127.0.0.1"})
            st.markdown(f"1. [Yahan Click Karke Upstox Login Karein]({d}/v2/login/authorization/dialog?{q})")
        acode = st.text_input("Auth Code paste karein")
        if st.button("Generate & Save Daily Token") and akey and asec and acode:
            try:
                res = upstox_client.LoginApi().token(api_version="2.0", code=acode.strip(), client_id=akey.strip(), client_secret=asec.strip(), redirect_uri="https://127.0.0.1", grant_type="authorization_code")
                st.session_state.tok = res.access_token; save_day(res.access_token, akey.strip(), asec.strip())
                st.success("Token Aaj Ke Liye Save Ho Gaya!")
            except Exception as e: st.error(f"Error: {e}")
        st.divider()
        st.subheader("2. Telegram Alerts (Optional)")
        tg_t = st.text_input("Telegram Bot Token", value=sv.get("tg_tok", ""), type="password")
        tg_i = st.text_input("Telegram Chat ID", value=sv.get("tg_id", ""))
        if st.button("Save Telegram"):
            save_day(st.session_state.tok, tg_t=tg_t.strip(), tg_i=tg_i.strip()); send_tg("Telegram Connected!"); st.success("Telegram Saved!")
    with t1:
        if st.session_state.tok: st.caption(f"Token Active ({TODAY}) | IST: {datetime.now(IST).strftime('%H:%M:%S')}")
        tok_in = st.text_input("Upstox Access Token", value=st.session_state.tok, type="password")
        if tok_in and tok_in != st.session_state.tok: st.session_state.tok = tok_in; save_day(tok_in.strip())
        c1, c2, c3 = st.columns(3)
        mode = c1.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        strat = c1.selectbox("AI Strategy", ["Hybrid AI (Best)", "Mean Reversion (25-MA + RSI)", "Momentum Breakout (EMA + BB)"])
        cap = c1.number_input("Stock Capital (Rs)", min_value=5000, value=100000, step=5000)
        rsk = c1.number_input("Risk/Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
        ptype = c2.selectbox("Stock Product", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
        lots = c2.number_input("Option Lots", min_value=1, max_value=20, value=1)
        s_off = c2.selectbox("Option Strike", [0, -1, 1], format_func=lambda x: "ATM (0)" if x==0 else ("ITM (-1)" if x==-1 else "OTM (+1)"))
        min_sc = c2.slider("Min AI Score", 50, 95, 65)
        s_dev = c3.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
        i_dev = c3.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
        r_low = c3.number_input("Oversold RSI", value=32.0, step=1.0)
        r_high = c3.number_input("Overbought RSI", value=68.0, step=1.0)
        r1, r2, r3, r4, r5 = st.columns(5)
        sl_pct = r1.number_input("Base SL (%)", min_value=1.0, max_value=30.0, value=5.0, step=0.5)
        tgt_pct = r2.number_input("Target (%)", min_value=2.0, max_value=60.0, value=10.0, step=1.0)
        use_atr = r3.checkbox("Dynamic ATR SL", value=True)
        max_tr = r4.number_input("Max Orders", min_value=1, max_value=10, value=2)
        guard = r5.checkbox("Market Hours Guard", value=True)
        st.divider()
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("START ALGO", use_container_width=True, type="primary"):
            if not st.session_state.tok: st.error("Pehle Token daalein!")
            else: st.session_state.bot_running = True; st.session_state.kill_triggered = False; st.rerun()
        if b2.button("STOP", use_container_width=True): st.session_state.bot_running = False; st.rerun()
        if b3.button("RESET", use_container_width=True): st.session_state.exec_syms = []; st.session_state.logs = []; st.rerun()
        if b4.button("TEST 1 QTY LIVE", use_container_width=True):
            if not st.session_state.tok: st.error("Token missing!")
            else:
                try:
                    _, q_api, o_api, _, _ = get_clients(st.session_state.tok)
                    ltp_itc = float(list(q_api.ltp(symbol="NSE_EQ|INE154A01025", api_version="2.0").data.values())[0].last_price)
                    st.success(place_bracket("Live Trading (Real Money)", o_api, 1, "I", "NSE_EQ|INE154A01025", "ITC", ltp_itc, 2.0, 4.0, "Test"))
                except Exception as te: st.error(f"Live API Error: {te}")
        if st.session_state.bot_running and not st.session_state.kill_triggered:
