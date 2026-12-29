import streamlit as st
import pandas as pd
import numpy as np
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime
from urllib.parse import urlencode
import core, scanner, optchain

def render():
    today = core.today_str()
    sv = core.get_saved()
    for k, v in [("bot_running", False), ("exec_syms", []), ("logs", []), ("tok", sv["token"]), ("kill_triggered", False)]:
        if k not in st.session_state:
            st.session_state[k] = v
    if st.session_state.bot_running:
        st_autorefresh(interval=45000, key="ref")
    st.title("⚡ QuantX Pro — Institutional AI Algo Suite")
    t1, t_oc, t2, t3, t4, t5 = st.tabs(["🤖 Algo Engine", "⛓️ Option Chain", "📊 Portfolio & Risk", "📈 Backtester", "🔑 Token & Telegram", "📜 Audit Logs"])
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
                st.session_state.tok = res.access_token
                core.save_day(res.access_token, akey.strip(), asec.strip())
                st.success("Token Aaj Ke Liye Save Ho Gaya!")
            except Exception as e:
                st.error(f"Error: {e}")
        st.divider()
        st.subheader("2. Telegram Alerts (Optional)")
        tg_t = st.text_input("Telegram Bot Token", value=sv.get("tg_tok", ""), type="password")
        tg_i = st.text_input("Telegram Chat ID", value=sv.get("tg_id", ""))
        if st.button("Save Telegram"):
            core.save_day(st.session_state.tok, tg_t=tg_t.strip(), tg_i=tg_i.strip())
            core.send_tg("Telegram Connected!")
            st.success("Telegram Saved!")
    with t1:
        if st.session_state.tok:
            st.caption(f"Token Active ({today}) | IST: {datetime.now(core.IST).strftime('%H:%M:%S')}")
        tok_in = st.text_input("Upstox Access Token", value=st.session_state.tok, type="password")
        if tok_in and tok_in != st.session_state.tok:
            st.session_state.tok = tok_in
            core.save_day(tok_in.strip())
        c1, c2, c3 = st.columns(3)
        mode = c1.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        strat = c1.selectbox("AI Strategy", ["Hybrid AI (Best)", "Mean Reversion (25-MA + RSI)", "Momentum Breakout (EMA + BB)"])
        cap = c1.number_input("Stock Capital (Rs)", min_value=5000, value=100000, step=5000)
        rsk = c1.number_input("Risk/Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
        ptype = c2.selectbox("Stock Product", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
        lots = c2.number_input("Option Lots", min_value=1, max_value=20, value=1)
        s_off = c2.selectbox("Option Strike", [0, -1, 1], format_func=lambda x: "ATM (0)" if x == 0 else ("ITM (-1)" if x == -1 else "OTM (+1)"))
        min_sc = c2.slider("Min AI Score", 50, 95, 65)
        s_dev = c3.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
        i_dev = c3.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
        r_low = c3.number_input("Oversold RSI", value=32.0, step=1.0)
        r_high = c3.number_input("Overbought RSI", value=68.0, step=1.0)
        r1, r2, r3, r4, r5, r6 = st.columns(6)
        sl_pct = r1.number_input("Base SL (%)", min_value=1.0, max_value=30.0, value=5.0, step=0.5)
        tgt_pct = r2.number_input("Target (%)", min_value=2.0, max_value=60.0, value=10.0, step=1.0)
        use_atr = r3.checkbox("Dynamic ATR SL", value=True)
        use_pcr = r4.checkbox("OI/PCR Filter", value=True)
        max_tr = r5.number_input("Max Orders", min_value=1, max_value=10, value=2)
        guard = r6.checkbox("Market Guard", value=True)
        st.divider()
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("START ALGO", use_container_width=True, type="primary"):
            if not st.session_state.tok:
                st.error("Pehle Token daalein!")
            else:
                st.session_state.bot_running = True
                st.session_state.kill_triggered = False
                st.rerun()
        if b2.button("STOP", use_container_width=True):
            st.session_state.bot_running = False
            st.rerun()
        if b3.button("RESET", use_container_width=True):
            st.session_state.exec_syms = []
            st.session_state.logs = []
            st.rerun()
        if b4.button("TEST 1 QTY LIVE", use_container_width=True):
            if not st.session_state.tok:
                st.error("Token missing!")
            else:
                try:
                    _, q_api, o_api, _, _ = core.get_clients(st.session_state.tok)
                    ltp_itc = float(list(q_api.ltp(symbol="NSE_EQ|INE154A01025", api_version="2.0").data.values())[0].last_price)
                    st.success(core.place_bracket("Live Trading (Real Money)", o_api, 1, "I", "NSE_EQ|INE154A01025", "ITC", ltp_itc, 2.0, 4.0, "Test"))
                except Exception as te:
                    st.error(f"Live API Error: {te}")
        if st.session_state.bot_running and not st.session_state.kill_triggered:
            st.success("QuantX Engine Active: Scanner + OI/PCR Filter + Bracket Orders Running")
            cfg = {"mode": mode, "strat": strat, "cap": cap, "rsk": rsk, "lots": lots, "ptype": ptype, "s_dev": s_dev, "i_dev": i_dev, "r_low": r_low, "r_high": r_high, "sl_pct": sl_pct, "tgt_pct": tgt_pct, "use_atr": use_atr, "use_pcr": use_pcr, "max_tr": max_tr, "min_sc": min_sc, "s_off": s_off, "guard": guard}
            try:
                scanner.run_scan(cfg)
            except Exception as e:
                st.error(f"Error: {e}")
        else:
            st.info("Engine standby par hai. START ALGO dabayein.")
    with t_oc:
        st.subheader("⛓️ Live Nifty / BankNifty Option Chain & OI Analytics")
        oc_idx = st.selectbox("Select Index", ["NIFTY 50", "BANKNIFTY"])
        if st.button("Refresh Option Chain") or st.session_state.tok:
            if not st.session_state.tok:
                st.warning("Pehle Access Token daalein.")
            else:
                try:
                    oc = optchain.get_option_chain_data(st.session_state.tok, oc_idx, 8)
                    if oc:
                        st.caption(f"Expiry: {oc['expiry']} | Spot: {oc['spot']:.2f} | ATM Strike: {oc['atm']}")
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Live PCR (Put/Call)", f"{oc['pcr']}", "Bullish" if oc['pcr'] > 1.05 else ("Bearish" if oc['pcr'] < 0.95 else "Neutral"))
                        m2.metric("Support (Max Put OI)", f"{oc['support']}")
                        m3.metric("Resistance (Max Call OI)", f"{oc['resistance']}")
                        m4.metric("Max Pain Strike", f"{oc['max_pain']}")
                        st.dataframe(oc["df"], use_container_width=True, hide_index=True)
                    else:
                        st.warning("Option chain data nahi mila.")
                except Exception as oce:
                    st.error(f"Option Chain Error: {oce}")
    with t2:
        st.subheader("Live Upstox Account, MTM & Kill-Switch")
        max_loss = st.number_input("Daily Max Loss Kill-Switch (Rs)", min_value=500, value=3000, step=500)
        if st.session_state.tok:
            try:
                _, _, o_api, p_api, u_api = core.get_clients(st.session_state.tok)
                avail = float(u_api.get_user_fund_margin("2.0").data["equity"].available_margin)
                pos = p_api.get_short_term_positions("2.0").data
                pnl = sum(float(p.pnl) for p in pos) if pos else 0.0
                m1, m2, m3 = st.columns(3)
                m1.metric("Available Margin", f"Rs.{avail:,.2f}")
                m2.metric("Live MTM P&L", f"Rs.{pnl:,.2f}")
                m3.metric("Open Positions", sum(1 for p in pos if p.quantity != 0) if pos else 0)
                if pnl <= -abs(max_loss) and mode == "Live Trading (Real Money)":
                    st.session_state.kill_triggered = True
                    st.session_state.bot_running = False
                    core.emergency_exit_all(o_api, p_api)
                    st.error(f"DAILY MAX LOSS (Rs.{max_loss}) HIT! Bot locked.")
                if st.button("PANIC EXIT ALL POSITIONS", type="primary"):
                    c = core.emergency_exit_all(o_api, p_api)
                    st.session_state.bot_running = False
                    st.warning(f"Emergency Exit complete! {c} positions closed.")
                if pos:
                    st.dataframe([{"Symbol": p.trading_symbol, "Product": p.product, "Qty": p.quantity, "Avg": p.average_price, "LTP": p.last_price, "P&L": p.pnl} for p in pos], use_container_width=True)
            except Exception as pe:
                st.error(f"Portfolio Error: {pe}")
    with t3:
        st.subheader("90-Day Strategy Backtester")
        bt_sym = st.selectbox("Select Stock", list(core.STOCKS.keys()))
        if st.button("Run Backtest") and st.session_state.tok:
            try:
