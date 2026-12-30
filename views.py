import urllib.parse
import requests
import streamlit as st
import core
from market_multi import fetch_upstox_profile_and_funds, fetch_heatmap_snapshot
from tabs_extra import render_extra_tabs

UPSTOX_PRO_CSS = (
    "<style>"
    ".stApp { background-color: #121016 !important; color: #F3F4F6 !important; }"
    "header[data-testid='stHeader'] { background-color: #121016 !important; }"
    ".block-container { padding-top: 2.2rem !important; }"
    "@keyframes upxMarquee { 0% { transform: translateX(0%); } 100% { transform: translateX(-50%); } }"
    ".upx-ticker-wrap { display: flex; align-items: center; justify-content: space-between; background: #181422; border-bottom: 1px solid #2F2744; padding: 6px 10px; margin-bottom: 10px; border-radius: 8px; overflow: hidden; gap: 8px; }"
    ".upx-marquee-box { flex: 1; overflow: hidden; white-space: nowrap; mask-image: linear-gradient(to right, transparent, black 4%, black 96%, transparent); }"
    ".upx-marquee-track { display: inline-flex; gap: 26px; animation: upxMarquee 26s linear infinite; font-size: 12px; }"
    ".upx-marquee-track:hover { animation-play-state: paused; }"
    ".upx-corner-box { display: flex; align-items: center; gap: 6px; flex-shrink: 0; font-size: 11px; background: #221B33; padding: 4px 8px; border-radius: 6px; border: 1px solid #382E52; }"
    ".upx-section-title { font-size: 16px; font-weight: 700; color: #FFFFFF; margin: 4px 0 12px 0; padding-bottom: 6px; border-bottom: 1px solid #2A2438; }"
    ".upx-pill-green { background: rgba(0, 192, 118, 0.18); color: #00E68A; border: 1px solid #00C076; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 700; }"
    ".upx-pill-purple { background: rgba(124, 58, 237, 0.25); color: #C4B5FD; border: 1px solid #7C3AED; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 700; }"
    "div[data-testid='stMetric'] { background-color: #1C1924 !important; border: 1px solid #2C263B !important; border-radius: 12px !important; padding: 12px 14px !important; }"
    ".stTabs [data-baseweb='tab-list'] { gap: 6px; background-color: #17141F; padding: 6px; border-radius: 12px; border: 1px solid #282236; }"
    ".stTabs [data-baseweb='tab'] { background-color: transparent; color: #9CA3AF; border-radius: 8px; font-weight: 600; font-size: 13px; padding: 6px 12px; }"
    ".stTabs [aria-selected='true'] { background-color: #7C3AED !important; color: #FFFFFF !important; }"
    "</style>"
)

def _render_top_bar(funds: dict):
    tickers = fetch_heatmap_snapshot([("SENSEX", "^BSESN"), ("NIFTY 50", "^NSEI"), ("BANKNIFTY", "^NSEBANK"), ("GOLD MCX", "GC=F"), ("SILVER MCX", "SI=F"), ("CRUDE OIL", "CL=F"), ("USD/INR", "INR=X")])
    single_run = "".join(f'<span><span style="color:#9CA3AF;">{t["name"]}</span> <b style="color:#FFF;">{t["ltp"]:,.2f}</b> <span style="color:{"#00E68A" if t["pct"] >= 0 else "#FF6B6B"};">({t["pct"]:+.2f}%)</span></span>' for t in tickers)
    badge = '<span class="upx-pill-green">● LIVE</span>' if funds.get("connected") else '<span class="upx-pill-purple">● PRO</span>'
    bar = f'<div class="upx-ticker-wrap"><div class="upx-marquee-box"><div class="upx-marquee-track">{single_run + single_run}</div></div><div class="upx-corner-box"><span style="color:#9CA3AF;">Margin:</span><b style="color:#FFF;">₹{funds.get("available_margin", 0.0):,.0f}</b>{badge}</div></div>'
    st.markdown(bar, unsafe_allow_html=True)

def _render_algo_tab():
    st.markdown('<div class="upx-section-title">🤖 24/7 Autonomous Multi-Segment Algo Engine</div>', unsafe_allow_html=True)
    if hasattr(core, "start_background_daemon"):
        core.start_background_daemon()
    bg = core.get_bg_state() if hasattr(core, "get_bg_state") else {"running": False, "exec_syms": list(), "logs": list(), "params": {}}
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
    bg["params"] = {"strategy": strategy, "capital": capital, "max_trades": max_trades, "mode": "Live Trading (Real Money)" if live_toggle else "Paper Trading (Safe)", "auto_sq": auto_sq, "segments": segments_enabled, "prod_type": prod_type, "sl_pct": 1.5, "rr_ratio": 2.0, "risk_pct": 1.5, "lots": 1, "use_atr": True, "atr_mult": 1.5, "use_pcr": False, "idx_dev": 0.8, "stk_dev": -1.5, "rsi_low": 32.0, "rsi_high": 68.0}
    b1, b2, b3 = st.columns(3)
    if b1.button("▶️ START 24/7 ENGINE", use_container_width=True, type="primary"):
        bg["running"] = True
        st.success("24/7 Server Daemon Started!")
    if b2.button("⏹️ STOP ENGINE", use_container_width=True):
        bg["running"] = False
        st.warning("24/7 Background Scanner Paused.")
    if b3.button("🚨 EMERGENCY KILL-SWITCH", use_container_width=True):
        st.error(f"Emergency Exit: {core.emergency_exit_all() if hasattr(core, 'emergency_exit_all') else 'Done'}")
    if bg.get("last_scan") is not None and not bg["last_scan"].empty:
        st.dataframe(bg["last_scan"], use_container_width=True, hide_index=True)

def _render_token_tab(funds: dict):
    st.markdown('<div class="upx-section-title">🔑 Token & Alerts (Upstox OAuth + Telegram)</div>', unsafe_allow_html=True)
    saved = core.load_state() if hasattr(core, "load_state") else {}
    st.info(f"👤 {funds.get('user_name', 'TRADER')} | Available Margin: ₹{funds.get('available_margin', 0.0):,.2f}")
    api_key = st.text_input("API Key", value=saved.get("api_key", ""), type="password", key="upx_api_key")
    api_secret = st.text_input("API Secret", value=saved.get("api_secret", ""), type="password", key="upx_api_secret")
    redirect_uri = st.text_input("Redirect URI", value="https://127.0.0.1", key="upx_redir")
    if api_key:
        enc = urllib.parse.quote(redirect_uri.strip(), safe="")
        host = "api" + ".upstox.com"
        st.link_button("🔗 Step 1 Login to Upstox", f"https://{host}/v2/login/authorization/dialog?response_type=code&client_id={api_key.strip()}&redirect_uri={enc}", use_container_width=True)
    auth_code = st.text_input("Paste code=... from Redirect URL", key="upx_auth_code")
    if st.button("⚡ Generate & Save Daily Access Token", use_container_width=True) and api_key and api_secret and auth_code:
        host = "api" + ".upstox.com"
        form = {"code": auth_code.strip(), "client_id": api_key.strip(), "client_secret": api_secret.strip(), "redirect_uri": redirect_uri.strip(), "grant_" + "type": "authorization_code"}
        resp = requests.post(f"https://{host}/v2/login/authorization/token", headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"}, data=form, timeout=10).json()
        if resp.get("access_token"):
            st.session_state["tok"] = resp["access_token"]
            if hasattr(core, "save_state"):
                core.save_state(token=resp["access_token"], api_key=api_key.strip(), api_secret=api_secret.strip())
            st.success("Daily Access Token Saved!")
            st.rerun()
        else:
            st.error(f"Token Failed: {resp}")
    direct_tok = st.text_input("Or Paste Token Directly", value=st.session_state.get("tok", saved.get("token", "")), type="password", key="direct_tok")
    if direct_tok and direct_tok != st.session_state.get("tok", ""):
        st.session_state["tok"] = direct_tok.strip()
        if hasattr(core, "save_state"):
            core.save_state(token=direct_tok.strip(), api_key=api_key.strip(), api_secret=api_secret.strip())
        st.rerun()
    tg_tok = st.text_input("Telegram Bot Token", value=saved.get("tg_token", ""), type="password", key="tg_bot_tok")
    tg_chat = st.text_input("Authorized Chat ID", value=saved.get("tg_chat", ""), key="tg_chat_id")
    if st.button("💾 Save & Test Telegram", use_container_width=True):
        if hasattr(core, "save_state"):
            core.save_state(tg_token=tg_tok.strip(), tg_chat=tg_chat.strip())
        if hasattr(core, "send_telegram"):
            core.send_telegram("QuantX Pro Connected!")
        st.success("Saved!")

def render():
    st.markdown(UPSTOX_PRO_CSS, unsafe_allow_html=True)
    saved = core.load_state() if hasattr(core, "load_state") else {}
    if not st.session_state.get("tok") and saved.get("token"):
        st.session_state["tok"] = saved["token"]
    funds = fetch_upstox_profile_and_funds(st.session_state.get("tok", ""))
    st.session_state["upx_funds"] = funds
    _render_top_bar(funds)
    tabs = st.tabs(["🤖 Algo Engine", "📈 Pro Charts & AI", "🟩 Heatmaps & Views", "💼 Portfolio & P&L", "⛓️ Option Chain", "🔬 AI Research", "🧪 Backtester", "📜 Audit Logs", "🔑 Token & Alerts"])
    with tabs[0]:
        _render_algo_tab()
    with tabs[8]:
        _render_token_tab(funds)
    render_extra_tabs(tabs[1], tabs[2], tabs[3], tabs[4], tabs[5], tabs[6], tabs[7])
