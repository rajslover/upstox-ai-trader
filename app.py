import os, time, gzip, json, requests
import streamlit as st
import pandas as pd
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="My AI Algo Trader", page_icon="📈", layout="centered")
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
    return {"date": TODAY, "token": "", "key": "", "sec": ""}

def save_day(tok, k="", s=""):
    old = get_saved()
    json.dump({"date": TODAY, "token": tok, "key": k or old.get("key", ""), "sec": s or old.get("sec", "")}, open(T_FILE, "w"))

sv = get_saved()
for k, v in [("bot_running", False), ("exec_syms", []), ("logs", []), ("tok", sv["token"])]:
    if k not in st.session_state: st.session_state[k] = v

if st.session_state.bot_running: st_autorefresh(interval=60000, key="ref")

INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024"
}

@st.cache_data(ttl=3600)
def load_fo():
    u = "".join(["ht", "tps://assets.", "upstox", ".com/market-quote/instruments/exchange/NSE.json.gz"])
    data = json.loads(gzip.decompress(requests.get(u, timeout=15).content))
    return [x for x in data if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_opt(idx, spot, otype):
    nm = "NIFTY" if "NIFTY 50" in idx else "BANKNIFTY"
    stp = 50 if nm == "NIFTY" else 100
    atm = round(spot / stp) * stp
    opts = sorted([x for x in load_fo() if x.get("name") == nm and x.get("strike_price") == atm and x.get("instrument_type") == otype], key=lambda x: x.get("expiry", 0))
    return opts[0] if opts else None

def place_ord(api, qty, prod, tok, tag, slp):
    e = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", 0.0, f"{tag}_In", tok, "MARKET", "BUY", 0, 0.0, False), "2.0")
    s = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", 0.0, f"{tag}_SL", tok, "SL-M", "SELL", 0, slp, False), "2.0")
    return e.data.order_id, s.data.order_id

st.title("📈 Upstox Multi-Segment Algo Trader")
t1, t2, t3 = st.tabs(["🤖 Trading Bot", "🔑 Token Setup", "📜 Trade Logs"])

with t2:
    st.subheader("Daily One-Time Token Setup")
    akey = st.text_input("Upstox API Key", value=sv.get("key", ""), type="password")
    asec = st.text_input("Upstox API Secret", value=sv.get("sec", ""), type="password")
    if akey:
        d = "".join(["ht", "tps://", "api.", "upstox", ".com"])
        q = urlencode({"response_type": "code", "client_id": akey.strip(), "redirect_uri": "https://127.0.0.1"})
        st.markdown(f"1. [Yahan Click Karke Upstox Login Karein]({d}/v2/login/authorization/dialog?{q})")
    acode = st.text_input("URL se mila Auth Code paste karein")
    if st.button("Generate & Save Daily Token"):
        if akey and asec and acode:
            try:
                res = upstox_client.LoginApi().token(api_version="2.0", code=acode.strip(), client_id=akey.strip(), client_secret=asec.strip(), redirect_uri="https://127.0.0.1", grant_type="authorization_code")

                st.session_state.tok = res.access_token
                save_day(res.access_token, akey.strip(), asec.strip())
                st.success("✅ Token Aaj Ke Liye Save Ho Gaya!")
            except Exception as e: st.error(f"Error: {e}")

with t1:
    if st.session_state.tok: st.caption(f"🔑 Today's Token Active ({TODAY})")
    tok_in = st.text_input("Upstox Access Token", value=st.session_state.tok, type="password")
    if tok_in and tok_in != st.session_state.tok:
        st.session_state.tok = tok_in; save_day(tok_in.strip())

    c1, c2 = st.columns(2)
    mode = c1.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
    cap = c1.number_input("Stock Capital (₹)", min_value=5000, value=100000, step=5000)
    rsk = c1.number_input("Stock Risk/Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
    lots = c1.number_input("Index Option Lots", min_value=1, max_value=10, value=1)

    ptype = c2.selectbox("Stock Product", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
    s_dev = c2.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
    i_dev = c2.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
    r_low = c2.number_input("Oversold RSI (CE/Stock)", value=32.0, step=1.0)

    c3, c4, c5 = st.columns(3)
    r_high = c3.number_input("Overbought RSI (PE)", value=68.0, step=1.0)
    sl_pct = c4.number_input("Server SL (%)", min_value=1.0, max_value=30.0, value=5.0, step=0.5)
    max_tr = c5.number_input("Max Orders", min_value=1, max_value=5, value=2)
    st.divider()

    b1, b2 = st.columns(2)
    if b1.button("▶️ START SCANNER", use_container_width=True, type="primary"):
        if not st.session_state.tok: st.error("Pehle Access Token daalein!")
        else: st.session_state.bot_running = True; st.rerun()
    if b2.button("⏹️ STOP BOT", use_container_width=True):
        st.session_state.bot_running = False; st.rerun()

    if st.session_state.bot_running:
        st.success("🟢 Active: Nifty/BankNifty (CE & PE) + 15 Stocks Scan Ho Rahe Hain")
        now_t, from_d = datetime.now(IST).strftime("%H:%M:%S"), (datetime.now(IST) - timedelta(days=60)).strftime("%Y-%m-%d")
        p_code = "D" if "Delivery" in ptype else "I"
        try:
            cfg = upstox_client.Configuration(); cfg.access_token = st.session_state.tok.strip()
            cl = upstox_client.ApiClient(cfg)
            h_api, q_api, o_api = upstox_client.HistoryApi(cl), upstox_client.MarketQuoteApi(cl), upstox_client.OrderApi(cl)
            rows = []
            for sym, tk in {**INDICES, **STOCKS}.items():
                try:
                    is_i = sym in INDICES
                    df = pd.DataFrame(h_api.get_historical_candle_data1(tk, "day", TODAY, from_d, "2.0").data.candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
                    curr = float(list(q_api.ltp(symbol=tk, api_version="2.0").data.values())[0].last_price)
                    if len(df) >= 25 and curr > 0:
                        sma = float(df['close'].rolling(25).mean().iloc[-1])
                        d = df['close'].diff()
                        rsi = float((100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))).iloc[-1])
                        dev, sig = ((curr - sma) / sma) * 100, "WAIT"
                        if is_i:
                            if dev <= -abs(i_dev) and rsi <= r_low: sig = "BUY CE 🟢"
                            elif dev >= abs(i_dev) and rsi >= r_high: sig = "BUY PE 🔴"
                        elif dev <= s_dev and rsi <= r_low: sig = "BUY STK 🟢"
                        rows.append({"Symbol": sym, "Token": tk, "Type": "INDEX" if is_i else "STOCK", "Spot/LTP": round(curr, 2), "25-MA": round(sma, 2), "Dev (%)": round(dev, 2), "RSI": round(rsi, 1), "Status": sig})
                except Exception: pass
                time.sleep(0.1)

            if rows:
                sdf = pd.DataFrame(rows).sort_values(by="Dev (%)", ascending=True)
                st.dataframe(sdf.drop(columns=["Token"]), use_container_width=True)
                for _, r in sdf[sdf["Status"] != "WAIT"].iterrows():
                    sym, st_txt = r["Symbol"], r["Status"]
                    if len(st.session_state.exec_syms) >= int(max_tr) or sym in st.session_state.exec_syms: continue
                    if r["Type"] == "INDEX":
                        opt = get_opt(sym, float(r["Spot/LTP"]), "CE" if "CE" in st_txt else "PE")
                        if opt:
                            ok, osym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(lots)
                            oltp = float(list(q_api.ltp(symbol=ok, api_version="2.0").data.values())[0].last_price)
                            slp = round(oltp * (1 - sl_pct / 100), 1)
                            if mode == "Paper Trading (Safe)": st.session_state.logs.insert(0, f"[{now_t}] [PAPER OPT] BUY {osym} ({qty}) @ ₹{oltp} | SL @ ₹{slp}")
                            else:
                                eid, sid = place_ord(o_api, qty, "I", ok, "Idx_Opt", slp)
                                st.session_state.logs.insert(0, f"[{now_t}] [LIVE OPT] BUY {osym} ({qty}) @ ₹{oltp} | ID:{eid} SL:{sid}")
                            st.session_state.exec_syms.append(sym)
                    else:
                        ltpv, tk = float(r["Spot/LTP"]), r["Token"]
                        slpts = ltpv * (sl_pct / 100)
                        qty, slp = max(1, int((cap * (rsk / 100)) / slpts)), round(ltpv - slpts, 1)
                        if mode == "Paper Trading (Safe)": st.session_state.logs.insert(0, f"[{now_t}] [PAPER STK] BUY {sym} ({qty}) @ ₹{ltpv} | SL @ ₹{slp}")
                        else:
                            eid, sid = place_ord(o_api, qty, p_code, tk, "Stk", slp)
                            st.session_state.logs.insert(0, f"[{now_t}] [LIVE STK] BUY {sym} ({qty}) @ ₹{ltpv} | ID:{eid} SL:{sid}")
                        st.session_state.exec_syms.append(sym)
        except Exception as e: st.error(f"Error: {e}")
    else: st.info("Bot ruka hua hai. Shuru karne ke liye 'START SCANNER' dabayein.")

