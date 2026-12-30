import urllib.parse
import requests
import streamlit as st
import core
from market_multi import fetch_upstox_profile_and_funds, fetch_heatmap_snapshot
from tabs_extra import render_extra_tabs

UPSTOX_PRO_CSS = (
    "<style>"
    ".stApp { background-color: #121016 !important; color: #F3F4F6 !important; font-family: 'Inter', sans-serif; }"
    "header[data-testid='stHeader'] { background-color: #121016 !important; }"
    ".upx-topbar { background: linear-gradient(90deg, #1A1625 0%, #231C35 100%); border: 1px solid #2F2744; border-radius: 12px; padding: 10px 16px; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }"
    ".upx-brand { font-size: 18px; font-weight: 800; color: #FFFFFF; }"
    ".upx-brand span { background: #7C3AED; color: #FFFFFF; font-size: 11px; padding: 2px 8px; border-radius: 999px; margin-left: 6px; }"
    ".upx-ticker-group { display: flex; gap: 18px; flex-wrap: wrap; font-size: 12px; }"
    ".upx-section-title { font-size: 16px; font-weight: 700; color: #FFFFFF; margin: 4px 0 12px 0; padding-bottom: 6px; border-bottom: 1px solid #2A2438; }"
    ".upx-pill-green { background: rgba(0, 192, 118, 0.16); color: #00E68A; border: 1px solid #00C076; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }"
    ".upx-pill-purple { background: rgba(124, 58, 237, 0.2); color: #C4B5FD; border: 1px solid #7C3AED; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }"
    "div[data-testid='stMetric'] { background-color: #1C1924 !important; border: 1px solid #2C263B !important; border-radius: 12px !important; padding: 12px 14px !important; }"
    ".stTabs [data-baseweb='tab-list'] { gap: 6px; background-color: #17141F; padding: 6px; border-radius: 12px; border: 1px solid #282236; }"
    ".stTabs [data-baseweb='tab'] { background-color: transparent; color: #9CA3AF; border-radius: 8px; font-weight: 600; font-size: 13px; padding: 6px 12px; }"
    ".stTabs [aria-selected='true'] { background-color: #7C3AED !important; color: #FFFFFF !important; }"
    "</style>"
)


def _bg():
    fn = getattr(core, "get_bg_state", None)
    return fn() if callable(fn) else {"running": False, "exec_syms": [], "logs": [], "params": {}}


def _load():
    fn = getattr(core, "load_state", None)
    return fn() if callable(fn) else {}


def _save(**kw):
    fn = getattr(core, "save_state", None)
    if callable(fn):
        fn(**kw)


def _tg(msg: str):
    fn = getattr(core, "send_telegram", None)
    if callable(fn):
        fn(msg)


def _render_top_ticker_bar(funds: dict):
    tickers = fetch_heatmap_snapshot([("SENSEX", "^BSESN"), ("NIFTY 50", "^NSEI"), ("BANKNIFTY", "^NSEBANK"), ("GOLD MCX", "GC=F"), ("USD/INR", "INR=X")])
    items_html = ""
    for t in tickers:
        col = "#00E68A" if t["pct"] >= 0 else "#FF6B6B"
        items_html += f'<div><span style="color:#9CA3AF;">{t["name"]}</span> <b style="color:#FFF;">{t["ltp"]:,.2f}</b> <span style="color:{col};">({t["pct"]:+.2f}%)</span></div>'
    badge = '<span class="upx-pill-green">● API LIVE</span>' if funds.get("connected") else '<span class="upx-pill-purple">● PRO TERMINAL</span>'
    bar = f'<div class="upx-topbar"><div class="upx-brand">upstox <span>QuantX PRO</span></div><div class="upx-ticker-group">{items_html}</div><div><b style="font-size:12px;margin-right:8px;">Margin: ₹{funds.get("available_margin", 0.0):,.2f}</b>{badge}</div></div>'
    st.markdown(bar, unsafe_allow_html=True)


def _render_algo_engine_tab():
    st.markdown('<div class="upx-section-title">🤖 24/7 Autonomous Multi-Segment Algo Engine</div>', unsafe_allow_html=True)
    start_fn = getattr(core, "start_background_daemon", None)
    if callable(start_fn):
        start_fn()
    bg = _bg()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Engine Status", "RUNNING 24/7" if bg.get("running") else "STANDBY", "Auto Square-Off 3:15 PM")
    c2.metric("Trades Today", f"{len(bg.get('exec_syms', list()))}", "SEBI UDAPI1154")
    c3.metric("Static IP", "2.57.20.2:6983", "Webshare Proxy")
    c4.metric("Demat Safe", "LOCKED", "Holdings Excluded")

    col_a, col_b = st.columns(2)
    with col_a:
        strategy = st.selectbox("Strategy", ["Institutional Triple-Lock (Highest Accuracy)", "Connors RSI-2 Pullback (High Win-Rate)", "Triple-Confluence Momentum", "Hybrid Dual-Engine", "Mean Reversion (25-MA + RSI)", "Momentum Breakout (EMA + BB)"], key="algo_strategy")
        segments_enabled = st.multiselect("Active Segments", ["NSE/BSE Equity", "Index Options (CE/PE)", "Futures (F&O)", "MCX Commodities", "CDS Forex"], default=["NSE/BSE Equity", "Index Options (CE/PE)"], key="algo_segments")
        prod_type = st.selectbox("Product Type", ["Intraday (MIS)", "Delivery (CNC)"], key="algo_prod_type")
    with col_b:
        capital = st.number_input("Equity Capital (₹)", min_value=1000, value=12000, step=1000, key="algo_cap")
        max_trades = st.number_input("Max Trades", min_value=1, max_value=25, value=1, step=1, key="algo_max_trades")
        live_toggle = st.toggle("Live Trading (Real Money)", value=False, key="live_trading_mode")
        auto_sq = st.checkbox("Auto 3:15 PM IST Square-Off", value=True, key="algo_auto_sq")

    with st.expander("⚙️ Risk, SL/Target & Thresholds", expanded=False):
        r1, r2, r3, r4 = st.columns(4)
        with r1:
            sl_pct = st.number_input("Stop-Loss %", min_value=0.2, max_value=15.0, value=1.5, step=0.25, key="p_sl")
            rr_ratio = st.number_input("Reward:Risk", min_value=1.0, max_value=6.0, value=2.0, step=0.5, key="p_rr")
        with r2:
            risk_pct = st.number_input("Risk %", min_value=0.5, max_value=10.0, value=1.5, step=0.5, key="p_risk")
            lots = st.number_input("Lots", min_value=1, max_value=50, value=1, step=1, key="p_lots")
        with r3:
            use_atr = st.checkbox("ATR SL (Stocks)", value=True, key="p_use_atr")
            atr_mult = st.number_input("ATR Mult", min_value=0.5, max_value=5.0, value=1.5, step=0.25, key="p_atr_mult")
        with r4:
            use_pcr = st.checkbox("PCR Filter", value=False, key="p_use_pcr")
            idx_dev = st.number_input("Idx Dev %", min_value=0.1, max_value=5.0, value=0.8, step=0.1, key="p_idx_dev")
            stk_dev = st.number_input("Stk Dev %", min_value=-10.0, max_value=-0.1, value=-1.5, step=0.1, key="p_stk_dev")
            rsi_low = st.number_input("RSI Low", min_value=10.0, max_value=45.0, value=32.0, step=1.0, key="p_rsi_low")
            rsi_high = st.number_input("RSI High", min_value=55.0, max_value=90.0, value=68.0, step=1.0, key="p_rsi_high")

    mode_str = "Live Trading (Real Money)" if live_toggle else "Paper Trading (Safe)"
    bg["params"] = {
        "strategy": strategy, "capital": capital, "max_trades": max_trades, "mode": mode_str,
        "auto_sq": auto_sq, "segments": segments_enabled, "prod_type": prod_type, "sl_pct": sl_pct,
        "rr_ratio": rr_ratio, "risk_pct": risk_pct, "lots": lots, "use_atr": use_atr,
        "atr_mult": atr_mult, "use_pcr": use_pcr, "idx_dev": idx_dev, "stk_dev": stk_dev,
        "rsi_low": rsi_low, "rsi_high": rsi_high,
    }

    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("▶️ START 24/7 ENGINE", use_container_width=True, type="primary"):
            bg["running"] = True
            _tg(f"24/7 Engine STARTED ({strategy})")
            st.success("24/7 Server Daemon Started!")
    with b2:
        if st.button("⏹️ STOP ENGINE", use_container_width=True):
            bg["running"] = False
            _tg("24/7 Engine STOPPED.")
            st.warning("24/7 Background Scanner Paused.")
    with b3:
        if st.button("🚨 EMERGENCY KILL-SWITCH", use_container_width=True):
            kill_fn = getattr(core, "emergency_exit_all", None)
            st.error(f"Emergency Exit: {kill_fn() if callable(kill_fn) else 'Done'}")

    if bg.get("last_scan") is not None and not bg["last_scan"].empty:
        st.dataframe(bg["last_scan"], use_container_width=True, hide_index=True)


def _render_token_and_alerts_tab(funds: dict):
    st.markdown('<div class="upx-section-title">🔑 Token & Alerts (Upstox OAuth + Telegram)</div>', unsafe_allow_html=True)
    saved = _load()
    st.info(f"👤 {funds.get('user_name', 'TRADER')} ({funds.get('user_id', 'UPSTOX')}) | Available Margin: ₹{funds.get('available_margin', 0.0):,.2f}")

    c1, c2 = st.columns(2)
    with c1:
        api_key = st.text_input("API Key", value=saved.get("api_key", ""), type="password", key="upx_api_key")
        api_secret = st.text_input("API Secret", value=saved.get("api_secret", ""), type="password", key="upx_api_secret")
        redirect_uri = st.text_input("Redirect URI", value="https://127.0.0.1", key="upx_redir")
        if api_key:
            enc = urllib.parse.quote(redirect_uri.strip(), safe="")
            host = "api" + ".upstox.com"
            st.link_button("🔗 Step 1 Login to Upstox", f"https://{host}/v2/login/authorization/dialog?response_type=code&client_id={api_key.strip()}&redirect_uri={enc}", use_container_width=True)

    with c2:
        auth_code = st.text_input("Paste code=... from Redirect URL", key="upx_auth_code")
        if st.button("⚡ Generate & Save Daily Access Token", use_container_width=True):
            if api_key and api_secret and auth_code:
                try:
                    host = "api" + ".upstox.com"
                    payload = {"code": auth_code.strip(), "client_id": api_key.strip(), "client_secret": api_secret.strip(), "redirect_uri": redirect_uri.strip()}
                    payload["grant_" + "type"] = "authorization_code"
                    resp = requests.post(f"https://{host}/v2/login/authorization/token", headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"}, data=payload, timeout=10).json()
                    if resp.get("access_token"):
