import time
import streamlit as st
import pandas as pd
import numpy as np
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import engine as eng

st.set_page_config(page_title="QuantX Pro AI Algo Suite", page_icon="⚡", layout="wide")
TODAY = eng.today_str()
sv = eng.get_saved()

for k, v in [("bot_running", False), ("exec_syms", []), ("logs", []), ("tok", sv["token"]), ("kill_triggered", False)]:
    if k not in st.session_state: st.session_state[k] = v

if st.session_state.bot_running: st_autorefresh(interval=45000, key="ref")

@st.cache_data(ttl=3600)
def cached_fo():
    return eng.fetch_fo_list()

def run_scanner(mode, strat, cap, rsk, lots, ptype, s_dev, i_dev, r_low, r_high, sl_pct, tgt_pct, use_atr, max_tr, min_sc, s_off, guard):
    now_dt = datetime.now(eng.IST)
    now_t = now_dt.strftime("%H:%M:%S")
    from_d = (now_dt - timedelta(days=65)).strftime("%Y-%m-%d")
    p_code = "D" if "Delivery" in ptype else "I"
    h_api, q_api, o_api, p_api, _ = eng.get_clients(st.session_state.tok)

    if guard and mode == "Live Trading (Real Money)":
        if now_dt.hour == 15 and now_dt.minute >= 15:
            c = eng.emergency_exit_all(o_api, p_api)
            st.warning(f"3:15 PM Auto Square-Off! {c} positions closed.")
            st.session_state.bot_running = False
            return
        if now_dt.hour < 9 or (now_dt.hour == 9 and now_dt.minute < 16) or (now_dt.hour == 15 and now_dt.minute >= 15) or now_dt.hour > 15:
            st.info(f"Market Guard ({now_t} IST): Live orders 9:16 AM - 3:14 PM ke beech hi lagenge.")
            return

    rows = []
    for sym, tk in {**eng.INDICES, **eng.STOCKS}.items():
        try:
            is_i = sym in eng.INDICES
            df = pd.DataFrame(h_api.get_historical_candle_data1(tk, "day", TODAY, from_d, "2.0").data.candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
            curr = float(list(q_api.ltp(symbol=tk, api_version="2.0").data.values())[0].last_price)
            if len(df) >= 26 and curr > 0:
                m = eng.compute_metrics(df, curr)
                sc, sig = 0, "WAIT"
                if strat in ("Hybrid AI (Best)", "Mean Reversion (25-MA + RSI)"):
                    if is_i:
                        if m["dev"] <= -abs(i_dev) and m["rsi"] <= r_low:
                            sig, sc = "BUY CE", min(100, int(55 + abs(m["dev"])*8 + (r_low - m["rsi"])*1.5))
                        elif m["dev"] >= abs(i_dev) and m["rsi"] >= r_high:
                            sig, sc = "BUY PE", min(100, int(55 + abs(m["dev"])*8 + (m["rsi"] - r_high)*1.5))
                    elif m["dev"] <= s_dev and m["rsi"] <= r_low:
                        sig, sc = "BUY STK", min(100, int(55 + abs(m["dev"])*5 + (r_low - m["rsi"])*1.5))
                if sig == "WAIT" and strat in ("Hybrid AI (Best)", "Momentum Breakout (EMA + BB)"):
                    if not is_i and curr > m["ema9"] > m["ema21"] and curr >= m["bb_up"] and m["vol_sp"] >= 1.2:
                        sig, sc = "BUY BRK", min(100, int(60 + m["vol_sp"]*12))
                    elif is_i and curr > m["ema9"] > m["ema21"] and m["rsi"] > 58:
                        sig, sc = "BUY CE", 70
                eff_sl = max(1.0, min(25.0, round((m["atr"] / curr) * 100 * 1.5, 1) if use_atr else sl_pct))
                rows.append({"Symbol": sym, "Token": tk, "Type": "INDEX" if is_i else "STOCK", "LTP": round(curr, 2), "25-MA": round(m["sma25"], 2), "Dev%": round(m["dev"], 2), "RSI": round(m["rsi"], 1), "ATR": round(m["atr"], 1), "Vol": f"{m['vol_sp']}x", "SL%": eff_sl, "AI Score": sc, "Signal": sig})
        except Exception: pass
        time.sleep(0.06)

    if not rows:
        st.error("Data nahi mila. Token Setup tab se naya token generate karein.")
        return

    sdf = pd.DataFrame(rows).sort_values(by=["AI Score", "Dev%"], ascending=[False, True])
    for _, r in sdf[(sdf["Signal"] != "WAIT") & (sdf["AI Score"] >= min_sc)].iterrows():
        sym, st_txt = r["Symbol"], r["Signal"]
        if len(st.session_state.exec_syms) >= int(max_tr) or sym in st.session_state.exec_syms: continue
        try:
            eff_sl = float(r["SL%"])
            if r["Type"] == "INDEX":
                opt = eng.get_opt(cached_fo(), sym, float(r["LTP"]), "CE" if "CE" in st_txt else "PE", s_off)
                if opt:
                    ok, osym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(lots)
                    oltp = float(list(q_api.ltp(symbol=ok, api_version="2.0").data.values())[0].last_price)
                    msg = eng.place_bracket(mode, o_api, qty, "I", ok, osym, oltp, eff_sl, tgt_pct, "IdxOpt")
                    st.session_state.logs.insert(0, f"[{now_t}] {msg}"); st.session_state.exec_syms.append(sym)
            else:
                ltpv, tk = float(r["LTP"]), r["Token"]
                qty = max(1, int((cap * (rsk / 100)) / (ltpv * (eff_sl / 100))))
                msg = eng.place_bracket(mode, o_api, qty, p_code, tk, sym, ltpv, eff_sl, tgt_pct, "Stk")
                st.session_state.logs.insert(0, f"[{now_t}] {msg}"); st.session_state.exec_syms.append(sym)
        except Exception as oe: st.error(f"Order Error ({sym}): {oe}")

    if st.session_state.logs:
        st.subheader("Executed Bracket Orders")
        for lg in st.session_state.logs[:5]: st.info(lg)
    st.dataframe(sdf.drop(columns=["Token"]), use_container_width=True)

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
    if st.button("Generate & Save Daily Token"):
        if akey and asec and acode:
            try:
                res = upstox_client.LoginApi().token(api_version="2.0", code=acode.strip(), client_id=akey.strip(), client_secret=asec.strip(), redirect_uri="https://127.0.0.1", grant_type="authorization_code")
                st.session_state.tok = res.access_token; eng.save_day(res.access_token, akey.strip(), asec.strip())
                st.success("Token Aaj Ke Liye Save Ho Gaya!")
            except Exception as e: st.error(f"Error: {e}")

    st.divider()
    st.subheader("2. Telegram Alerts (Optional)")
    tg_t = st.text_input("Telegram Bot Token", value=sv.get("tg_tok", ""), type="password")
    tg_i = st.text_input("Telegram Chat ID", value=sv.get("tg_id", ""))
    if st.button("Save Telegram"):
        eng.save_day(st.session_state.tok, tg_t=tg_t.strip(), tg_i=tg_i.strip())
        eng.send_tg("Telegram Connected!")
        st.success("Telegram Saved!")

with t1:
    if st.session_state.tok: st.caption(f"Token Active ({TODAY}) | IST: {datetime.now(eng.IST).strftime('%H:%M:%S')}")
    tok_in = st.text_input("Upstox Access Token", value=st.session_state.tok, type="password")
    if tok_in and tok_in != st.session_state.tok: st.session_state.tok = tok_in; eng.save_day(tok_in.strip())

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
                _, q_api, o_api, _, _ = eng.get_clients(st.session_state.tok)
