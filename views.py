import streamlit as st
import requests
from urllib.parse import urlencode
from streamlit_autorefresh import st_autorefresh
from core import (
    TODAY, load_state, save_state, get_api_client,
    place_bracket_order, send_telegram, check_auto_squareoff
)
from scanner import run_live_scanner
from tabs_extra import (
    show_oc_tab, show_port_tab, show_bt_tab,
    show_logs_tab, show_research_tab
)

def render():
    st.set_page_config(page_title="QuantX Pro | Upstox AI Algo", page_icon="⚡", layout="wide")

    saved = load_state()
    defaults = {
        "bot_running": False,
        "auto_sq_done": False,
        "exec_syms": [],
        "logs": [],
        "tok": saved.get("token", ""),
        "tg_token": saved.get("tg_token", ""),
        "tg_chat": saved.get("tg_chat", ""),
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    if st.session_state.bot_running:
        st_autorefresh(interval=60 * 1000, key="qx_autorefresh")

    st.title("⚡ QuantX Pro — Upstox AI Algo Suite")
    st.caption(f"Session Date: **{TODAY}** | Institutional 3-Leg Bracket, AI Research & Auto-Risk Engine")

    t_bot, t_res, t_oc, t_port, t_bt, t_setup, t_logs = st.tabs([
        "🤖 Algo Engine", "🧠 AI Research", "📊 Option Chain",
        "💼 Portfolio & Kill-Switch", "⏪ Backtester",
        "🔑 Token & Alerts", "📜 Audit Logs"
    ])

    # ==========================================
    # TAB 6: TOKEN & TELEGRAM SETUP
    # ==========================================
    with t_setup:
        st.subheader("1. Daily Upstox API v2 Authentication")
        c1, c2 = st.columns(2)
        api_key = c1.text_input("Upstox API Key", value=saved.get("api_key", ""), type="password")
        api_secret = c2.text_input("Upstox API Secret", value=saved.get("api_secret", ""), type="password")

        if api_key:
            q = urlencode({
                "response_type": "code",
                "client_id": api_key.strip(),
                "redirect_uri": "https://127.0.0.1"
            })
            auth_domain = "api" + ".upstox.com"

            auth_path = "/v2/login/authorization/dialog"
            login_url = f"https://{auth_domain}{auth_path}?{q}"
            st.markdown(f"👉 **[Step 1: Click Here to Login to Upstox]({login_url})**")
            st.caption("Copy the `code=...` parameter from the redirected localhost URL bar and paste it below.")

        auth_code = st.text_input("Authorization Code")
                if st.button("Generate & Save Daily Access Token", type="primary"):
            if api_key and api_secret and auth_code:
                try:
                    tok_domain = "api" + ".upstox.com"
                    tok_url = f"https://{tok_domain}/v2/login/authorization/token"
                    headers = {
                        "accept": "application/json",
                        "Content-Type": "application/x-www-form-urlencoded",
                    }
                    payload = {
                        "code": auth_code.strip(),
                        "client_id": api_key.strip(),
                        "client_secret": api_secret.strip(),
                        "redirect_uri": "https://127.0.0.1",
                        "grant_type": "authorization_code",
                    }
                    r = requests.post(tok_url, headers=headers, data=payload, timeout=15)
                    rj = r.json()
                    if "access_token" in rj:
                        st.session_state.tok = rj["access_token"]
                        save_state(token=rj["access_token"], api_key=api_key.strip(), api_secret=api_secret.strip())
                        st.success("✅ Access Token generated and saved for today!")
                    else:
                        st.error(f"Upstox Response: {rj}")
                except Exception as e:
                    st.error(f"Token Generation Failed: {e}")
            else:
                st.warning("Please enter API Key, API Secret, and Auth Code.")

            if api_key and api_secret and auth_code:
                try:
                    res = uptox_client.LoginApi().token(
                        api_version="2.0", code=auth_code.strip(),
                        client_id=api_key.strip(), client_secret=api_secret.strip(),
                        redirect_uri="https://127.0.0.1", grant_type="authorization_code"
                    )
                    st.session_state.tok = res.access_token
                    save_state(token=res.access_token, api_key=api_key.strip(), api_secret=api_secret.strip())
                    st.success("✅ Access Token generated and saved for today!")
                except Exception as e:
                    st.error(f"Token Generation Failed: {e}")
            else:
                st.warning("Please enter API Key, API Secret, and Auth Code.")

        st.divider()
        st.subheader("2. Telegram Live Trade Alerts (Optional)")
        tc1, tc2 = st.columns(2)
        tg_tok = tc1.text_input("Telegram Bot Token", value=st.session_state.tg_token, type="password")
        tg_cid = tc2.text_input("Telegram Chat ID", value=st.session_state.tg_chat)
        if st.button("Save & Test Telegram"):
            st.session_state.tg_token = tg_tok
            st.session_state.tg_chat = tg_cid
            save_state(tg_token=tg_tok, tg_chat=tg_cid)
            send_telegram("✅ QuantX Pro Telegram Alerts Connected!")
            st.success("Telegram settings saved & test message dispatched.")

    # ==========================================
    # TAB 1: MAIN ALGO ENGINE
    # ==========================================
    with t_bot:
        tok_input = st.text_input("Active Upstox Access Token", value=st.session_state.tok, type="password")
        if tok_input and tok_input != st.session_state.tok:
            st.session_state.tok = tok_input
            save_state(token=tok_input.strip())

        col1, col2, col3 = st.columns(3)
        with col1:
            mode = st.selectbox("Execution Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
            strategy = st.selectbox("Algo Strategy", [
                "Hybrid Dual-Engine",
                "Mean Reversion (25-MA + RSI)",
                "Momentum Breakout (EMA + BB)"
            ])
            prod_type = st.selectbox("Equity Product", ["Intraday (MIS - I)", "Delivery (CNC - D)"])

        with col2:
            capital = st.number_input("Equity Capital (₹)", min_value=5000, value=100000, step=5000)
            risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
            lots = st.number_input("Index Option Lots", min_value=1, max_value=20, value=1)

        with col3:
            stk_dev = st.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
            idx_dev = st.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
            max_trades = st.number_input("Max Trades / Session", min_value=1, max_value=10, value=2)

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

        st.divider()
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("▶️ START ENGINE", type="primary", use_container_width=True):
            if not st.session_state.tok:
                st.error("Missing Access Token! Go to 'Token & Alerts' tab.")
            else:
                st.session_state.bot_running = True
                st.session_state.auto_sq_done = False
                st.rerun()

        if b2.button("⏹️ STOP ENGINE", use_container_width=True):
            st.session_state.bot_running = False
            st.rerun()

        if b3.button("🔄 RESET SESSION", use_container_width=True):
            st.session_state.exec_syms = []
            st.session_state.logs = []
            st.session_state.auto_sq_done = False
            st.rerun()

        if b4.button("🧪 1-CLICK LIVE TEST (1 Qty ITC)", use_container_width=True):
            if not st.session_state.tok:
                st.error("Enter Access Token first!")
            else:
                try:
                    cl = get_api_client()
                    q_api = upstox_client.MarketQuoteApi(cl)
                    o_api = upstox_client.OrderApi(cl)
                    itc_key = "NSE_EQ|INE154A01025"
                    ltp_res = q_api.ltp(symbol=itc_key, api_version="2.0").data
                    itc_ltp = float(list(ltp_res.values())[0].last_price)
                    test_msg = place_bracket_order(
                        mode, o_api, 1, "I", itc_key, "ITC-TEST",
                        itc_ltp, itc_ltp * 0.99, itc_ltp * 1.02, tag="QX_TEST"
                    )
                    st.session_state.logs.insert(0, test_msg)
                    st.success(f"Test Executed: {test_msg}")
                except Exception as e:
                    st.error(f"Test Order Failed: {e}")

        if st.session_state.bot_running:
            if auto_sq and mode == "Live Trading (Real Money)":
                sq_res = check_auto_squareoff()
                if sq_res is not None:
                    st.warning("⏰ 3:15 PM IST Reached — All intraday orders cancelled and positions squared off!")
                    st.rerun()

            st.success("🟢 QuantX Pro Engine Running — Scanning NIFTY, BANKNIFTY & Liquid Stocks every 60s...")
            params = {
                "mode": mode, "strategy": strategy, "prod_type": prod_type,
                "capital": capital, "risk_pct": risk_pct, "lots": lots,
                "stk_dev": stk_dev, "idx_dev": idx_dev, "max_trades": max_trades,
                "rsi_low": rsi_low, "rsi_high": rsi_high, "sl_pct": sl_pct,
                "rr_ratio": rr_ratio, "use_atr": use_atr, "atr_mult": atr_mult,
                "use_pcr": use_pcr
            }
            try:
                scan_df = run_live_scanner(params)
                if st.session_state.logs:
                    st.subheader("⚡ Recent Executions")
                    for lg in st.session_state.logs[:5]:
                        st.info(lg)
                if not scan_df.empty:
                    st.dataframe(scan_df.drop(columns=["Token"]), use_container_width=True, hide_index=True)
            except Exception as e:
                st.error(f"Scanner Cycle Error: {e}")
        else:
            st.info("Engine is currently idle. Configure parameters above and click **START ENGINE**.")

    # ==========================================
    # EXTRA TABS
    # ==========================================
    with t_res:
        show_research_tab()
    with t_oc:
        show_oc_tab()
    with t_port:
        show_port_tab()
    with t_bt:
        show_bt_tab()
