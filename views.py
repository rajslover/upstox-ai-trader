import streamlit as st
import requests
import upstox_client
from urllib.parse import urlencode
from streamlit_autorefresh import st_autorefresh
from core import TODAY, load_state, save_state, get_api_client, place_bracket_order, send_telegram, get_bg_state, start_background_daemon
from tabs_extra import show_oc_tab, show_port_tab, show_bt_tab, show_logs_tab, show_research_tab

def render():
    st.set_page_config(page_title="QuantX Pro | Upstox AI Algo", page_icon="⚡", layout="wide")
    start_background_daemon()
    bg = get_bg_state()
    saved = load_state()

    if "tok" not in st.session_state:
        st.session_state.tok = saved.get("token", "")
    if "tg_token" not in st.session_state:
        st.session_state.tg_token = saved.get("tg_token", "")
    if "tg_chat" not in st.session_state:
        st.session_state.tg_chat = saved.get("tg_chat", "")

    st.session_state.logs = bg["logs"]
    if bg["running"]:
        st_autorefresh(interval=30 * 1000, key="qx_ui_sync")

    st.title("⚡ QuantX Pro — Upstox 24/7 Background Algo")
    st.caption(f"Session Date: **{TODAY}** | Institutional High Win-Rate Engine | All NSE & BSE F&O Segments")

    t_bot, t_res, t_oc, t_port, t_bt, t_setup, t_logs = st.tabs([
        "🤖 Algo Engine", "🧠 AI Research", "📊 Option Chain", "💼 Portfolio & Kill-Switch",
        "⏪ Backtester", "🔑 Token & Alerts", "📜 Audit Logs"
    ])

    with t_setup:
        st.subheader("1. Daily Upstox API v2 Authentication")
        c1, c2 = st.columns(2)
        api_key = c1.text_input("Upstox API Key", value=saved.get("api_key", ""), type="password")
        api_secret = c2.text_input("Upstox API Secret", value=saved.get("api_secret", ""), type="password")

        if api_key:
            q = urlencode({"response_type": "code", "client_id": api_key.strip(), "redirect_uri": "https://127.0.0.1"})
            auth_domain = "api" + ".upstox.com"
            login_url = f"https://{auth_domain}/v2/login/authorization/dialog?{q}"
            st.markdown(f"👉 **[Step 1: Click Here to Login to Upstox]({login_url})**")
            st.caption("Copy the `code=...` parameter from the redirected localhost URL bar and paste it below.")

        auth_code = st.text_input("Authorization Code")
        if st.button("Generate & Save Daily Access Token", type="primary"):
            if api_key and api_secret and auth_code:
                try:
                    tok_domain = "api" + ".upstox.com"
                    tok_url = f"https://{tok_domain}/v2/login/authorization/token"
                    headers = {"accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"}
                    payload = {"code": auth_code.strip(), "client_id": api_key.strip(), "client_secret": api_secret.strip(), "redirect_uri": "https://127.0.0.1", "grant_type": "authorization_code"}
                    rj = requests.post(tok_url, headers=headers, data=payload, timeout=15).json()
                    if "access_token" in rj:
                        st.session_state.tok = rj["access_token"]
                        save_state(token=rj["access_token"], api_key=api_key.strip(), api_secret=api_secret.strip())
                        st.success("✅ Access Token saved! Both UI & 24/7 Background Engine are ready.")
                    else:
                        st.error(f"Upstox Response: {rj}")
                except Exception as e:
                    st.error(f"Token Generation Failed: {e}")
            else:
                st.warning("Please enter API Key, API Secret, and Auth Code.")

        st.divider()
        st.subheader("2. Telegram Live Trade Alerts & Remote Control")
        tc1, tc2 = st.columns(2)
        tg_tok = tc1.text_input("Telegram Bot Token", value=st.session_state.tg_token, type="password")
        tg_cid = tc2.text_input("Telegram Chat ID", value=st.session_state.tg_chat)
        if st.button("Save & Test Telegram"):
            st.session_state.tg_token, st.session_state.tg_chat = tg_tok, tg_cid
            save_state(tg_token=tg_tok, tg_chat=tg_cid)
            send_telegram("✅ QuantX Pro 24/7 Background Bot Connected!\nCommands: /status, /balance, /positions, /start_bot, /stop_bot, /kill")
            st.success("Telegram settings saved & test message dispatched.")

    with t_bot:
        tok_input = st.text_input("Active Upstox Access Token", value=st.session_state.tok, type="password")
        if tok_input and tok_input != st.session_state.tok:
            st.session_state.tok = tok_input
            save_state(token=tok_input.strip())

        col1, col2, col3 = st.columns(3)
        with col1:
            mode = st.selectbox("Execution Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
            strategy = st.selectbox("Algo Strategy", [
                "Institutional Triple-Lock (Highest Accuracy)",
                "Connors RSI-2 Pullback (High Win-Rate)",
                "Triple-Confluence Momentum",
                "Hybrid Dual-Engine",
                "Mean Reversion (25-MA + RSI)",
                "Momentum Breakout (EMA + BB)"
            ])
            prod_type = st.selectbox("Equity Product", ["Intraday (MIS - I)", "Delivery (CNC - D)"])
        with col2:
            capital = st.number_input("Equity Capital (₹)", min_value=5000, value=12000, step=1000)
            risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
            lots = st.number_input("Index Option Lots", min_value=1, max_value=20, value=1)
        with col3:
            stk_dev = st.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
            idx_dev = st.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
            max_trades = st.number_input("Max Trades / Session", min_value=1, max_value=10, value=1)

        with st.expander("⚙️ Advanced Risk, ATR, PCR & Auto-Exit Filters"):
            ac1, ac2, ac3, ac4 = st.columns(4)
            rsi_low = ac1.number_input("Oversold RSI", value=32.0, step=1.0)
            rsi_high = ac2.number_input("Overbought RSI", value=68.0, step=1.0)
            sl_pct = ac3.number_input("Fixed / Option SL (%)", value=5.0, step=0.5)
            rr_ratio = ac4.number_input("Target Risk:Reward", value=2.0, step=0.5)
            fc1, fc2, fc3, fc4 = st.columns(4)
            use_atr = fc1.checkbox("Use ATR Dynamic SL", value=True)
            atr_mult = fc2.number_input("ATR Multiplier", value=1.5, step=0.25)
            use_pcr = fc3.checkbox("Institutional PCR Filter", value=True)
            auto_sq = fc4.checkbox("Auto Square-Off (3:15 PM)", value=True)

        bg["params"] = {
            "mode": mode, "strategy": strategy, "prod_type": prod_type, "capital": capital,
            "risk_pct": risk_pct, "lots": lots, "stk_dev": stk_dev, "idx_dev": idx_dev,
            "max_trades": max_trades, "rsi_low": rsi_low, "rsi_high": rsi_high,
            "sl_pct": sl_pct, "rr_ratio": rr_ratio, "use_atr": use_atr, "atr_mult": atr_mult,
            "use_pcr": use_pcr, "auto_sq": auto_sq
        }

        st.divider()
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("▶️ START 24/7 ENGINE", type="primary", use_container_width=True):
            if not st.session_state.tok:
                st.error("Missing Access Token! Go to 'Token & Alerts' tab.")
            else:
                bg["running"], bg["auto_sq_done"] = True, False
                st.rerun()
        if b2.button("⏹️ STOP ENGINE", use_container_width=True):
            bg["running"] = False
            st.rerun()
        if b3.button("🔄 RESET SESSION", use_container_width=True):
            bg["exec_syms"], bg["logs"], bg["auto_sq_done"] = list(), list(), False
            st.rerun()
        if b4.button("🧪 1-CLICK LIVE TEST (1 Qty ITC)", use_container_width=True):
            if not st.session_state.tok:
                st.error("Enter Access Token first!")
            else:
                try:
                    cl = get_api_client()
                    q_api = upstox_client.MarketQuoteApi(cl)
                    itc_key = "NSE_EQ|INE154A01025"
                    ltp_res = q_api.ltp(symbol=itc_key, api_version="2.0").data
                    itc_ltp = float(list(ltp_res.values())[0].last_price)
                    test_msg = place_bracket_order(mode, None, 1, "I", itc_key, "ITC-TEST", itc_ltp, itc_ltp * 0.99, itc_ltp * 1.02, tag="QX_TEST")
                    bg["logs"].insert(0, test_msg)
                    st.success(f"Test Executed: {test_msg}")
                except Exception as e:
                    st.error(f"Test Order Failed: {e}")

        if bg["running"]:
            st.success("🟢 24/7 Background Engine RUNNING — Safe to close browser! Stop anytime via UI or Telegram `/stop_bot`.")
            if bg["logs"]:
                st.subheader("⚡ Recent Executions")
                for lg in bg["logs"][:5]:
                    st.info(lg)
            if bg["last_scan"] is not None and not bg["last_scan"].empty:
                st.dataframe(bg["last_scan"].drop(columns=["Token"]), use_container_width=True, hide_index=True)
            else:
                st.caption("Background scanner warming up (updates every 60s)...")
        else:
            st.info("Background Engine is currently IDLE. Click **START 24/7 ENGINE** to run continuously.")

    with t_res:
        show_research_tab()
    with t_oc:
        show_oc_tab()
    with t_port:
        show_port_tab()
    with t_bt:
        show_bt_tab()
    with t_logs:
        show_logs_tab()
