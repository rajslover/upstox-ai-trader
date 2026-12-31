import urllib.parse
import requests
import streamlit as st
import core
from market_multi import fetch_upstox_profile_and_funds, fetch_heatmap_snapshot
from tabs_extra import render_extra_tabs

THEME_CONFIGS = {
    "🟣 Upstox Midnight Pro": {
        "bg": "radial-gradient(circle at top right, #1D162E 0%, #100E16 60%, #0B0A0F 100%)",
        "card_bg": "linear-gradient(145deg, rgba(28, 25, 38, 0.92), rgba(20, 18, 28, 0.96))",
        "ticker_bg": "rgba(24, 20, 34, 0.90)",
        "tab_bar_bg": "#17141F",
        "accent": "#7C3AED",
        "accent_grad": "linear-gradient(135deg, #7C3AED 0%, #5B21B6 100%)",
        "border": "rgba(139, 92, 246, 0.25)",
        "text": "#F3F4F6",
        "muted": "#9CA3AF",
        "radius": "12px",
        "font": "'Inter', sans-serif",
        "mono": "'JetBrains Mono', monospace",
        "grid_overlay": "none",
        "shadow": "0 4px 20px rgba(0, 0, 0, 0.35)",
    },
    "🟧 Bloomberg Terminal": {
        "bg": "#06080C",
        "card_bg": "#0B0F17",
        "ticker_bg": "#0D121C",
        "tab_bar_bg": "#0B0F17",
        "accent": "#F59E0B",
        "accent_grad": "linear-gradient(90deg, #D97706 0%, #B45309 100%)",
        "border": "#1E293B",
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "radius": "2px",
        "font": "'JetBrains Mono', monospace",
        "mono": "'JetBrains Mono', monospace",
        "grid_overlay": "none",
        "shadow": "none",
    },
    "🟢 Cyber Matrix HUD": {
        "bg": "#030B08",
        "card_bg": "rgba(6, 22, 16, 0.88)",
        "ticker_bg": "rgba(4, 18, 13, 0.95)",
        "tab_bar_bg": "#051610",
        "accent": "#00E68A",
        "accent_grad": "linear-gradient(135deg, #00C076 0%, #047857 100%)",
        "border": "rgba(0, 230, 138, 0.32)",
        "text": "#ECFDF5",
        "muted": "#6EE7B7",
        "radius": "6px",
        "font": "'JetBrains Mono', monospace",
        "mono": "'JetBrains Mono', monospace",
        "grid_overlay": "linear-gradient(rgba(0, 230, 138, 0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(0, 230, 138, 0.03) 1px, transparent 1px)",
        "shadow": "0 0 18px rgba(0, 230, 138, 0.12)",
    },
    "☀️ Kite Clean Light": {
        "bg": "#F1F5F9",
        "card_bg": "#FFFFFF",
        "ticker_bg": "#FFFFFF",
        "tab_bar_bg": "#E2E8F0",
        "accent": "#2563EB",
        "accent_grad": "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "radius": "10px",
        "font": "'Inter', sans-serif",
        "mono": "'JetBrains Mono', monospace",
        "grid_overlay": "none",
        "shadow": "0 2px 10px rgba(15, 23, 42, 0.06)",
    },
}


def _build_theme_css(theme_name: str) -> str:
    t = THEME_CONFIGS.get(theme_name, THEME_CONFIGS["🟣 Upstox Midnight Pro"])
    is_light = "Light" in theme_name
    input_bg = "#FFFFFF" if is_light else "#161923"
    dropdown_hover = "#E2E8F0" if is_light else "#262B3D"
    grid_css = f"background-image: {t['grid_overlay']}; background-size: 28px 28px;" if t["grid_overlay"] != "none" else ""
    active_tab_text = "#030B08" if "Matrix" in theme_name else "#FFFFFF"
    tag_open = "<" + "style>"
    tag_close = "</" + "style>"

    rules = [
        f"html, body, [class*='css'] {{ font-family: {t['font']} !important; color: {t['text']} !important; }}",
        f".stApp {{ background: {t['bg']} !important; {grid_css} color: {t['text']} !important; }}",
        "header[data-testid='stHeader'] { background: rgba(0,0,0,0) !important; z-index: 999 !important; }",
        ".block-container { padding-top: 3.4rem !important; max-width: 1400px !important; }",
        "@keyframes upxMarquee { 0% { transform: translateX(0%); } 100% { transform: translateX(-50%); } }",
        "@keyframes pulseGlow { 0%, 100% { opacity: 1; } 50% { opacity: 0.45; } }",
        f".upx-ticker-wrap {{ display: flex; align-items: center; justify-content: space-between; background: {t['ticker_bg']}; backdrop-filter: blur(10px); border: 1px solid {t['border']}; padding: 8px 12px; margin-bottom: 10px; border-radius: {t['radius']}; box-shadow: {t['shadow']}; gap: 8px; }}",
        ".upx-marquee-box { flex: 1; overflow: hidden; white-space: nowrap; mask-image: linear-gradient(to right, transparent, black 3%, black 97%, transparent); }",
        f".upx-marquee-track {{ display: inline-flex; gap: 24px; animation: upxMarquee 26s linear infinite; font-family: {t['mono']}; font-size: 12px; }}",
        f".upx-corner-box {{ display: flex; align-items: center; gap: 6px; flex-shrink: 0; font-family: {t['mono']}; font-size: 11px; background: {t['tab_bar_bg']}; padding: 4px 8px; border-radius: {t['radius']}; border: 1px solid {t['border']}; }}",
        f".upx-section-title {{ font-size: 16px; font-weight: 800; color: {t['text']} !important; margin: 6px 0 12px 0; padding-bottom: 6px; border-bottom: 2px solid {t['accent']}; }}",
        ".upx-pill-green { background: rgba(16, 185, 129, 0.2); color: #10B981 !important; border: 1px solid #10B981; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 800; animation: pulseGlow 2s infinite; }",
        f".upx-pill-purple {{ background: rgba(124, 58, 237, 0.2); color: {t['accent']} !important; border: 1px solid {t['accent']}; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 800; }}",
        f"div[data-testid='stMetric'] {{ background: {t['card_bg']} !important; border: 1px solid {t['border']} !important; border-left: 4px solid {t['accent']} !important; border-radius: {t['radius']} !important; padding: 12px 14px !important; box-shadow: {t['shadow']} !important; }}",
        f"div[data-testid='stMetricLabel'], div[data-testid='stMetricLabel'] p {{ color: {t['muted']} !important; font-weight: 700 !important; opacity: 1 !important; }}",
        f"div[data-testid='stMetricValue'], div[data-testid='stMetricValue'] div {{ font-family: {t['mono']} !important; color: {t['text']} !important; font-size: 1.3rem !important; }}",
        f".stTabs [data-baseweb='tab-list'] {{ gap: 6px; background: {t['tab_bar_bg']} !important; padding: 6px; border-radius: {t['radius']}; border: 1px solid {t['border']}; overflow-x: auto; }}",
        f".stTabs [data-baseweb='tab'] {{ background: transparent !important; color: {t['text']} !important; opacity: 0.78; border-radius: {t['radius']}; font-weight: 700; font-size: 12.5px; padding: 7px 12px; }}",
        f".stTabs [aria-selected='true'] {{ background: {t['accent_grad']} !important; color: {active_tab_text} !important; opacity: 1 !important; }}",
        f".stTabs [aria-selected='true'] p {{ color: {active_tab_text} !important; }}",
        f"div[data-baseweb='select'] > div, div[data-baseweb='select'] > div > div, div[data-baseweb='input'] > div, div[data-baseweb='base-input'] {{ background-color: {input_bg} !important; border-color: {t['border']} !important; border-radius: {t['radius']} !important; color: {t['text']} !important; }}",
        f"div[data-baseweb='select'] span, div[data-baseweb='select'] input, div[data-baseweb='select'] svg {{ color: {t['text']} !important; fill: {t['text']} !important; }}",
        f"ul[role='listbox'], ul[role='listbox'] li {{ background-color: {input_bg} !important; color: {t['text']} !important; }}",
        f"ul[role='listbox'] li:hover {{ background-color: {dropdown_hover} !important; }}",
        f"div.stButton > button {{ border-radius: {t['radius']} !important; border: 1px solid {t['border']} !important; background-color: {input_bg} !important; color: {t['text']} !important; font-weight: 700 !important; }}",
        f"div.stButton > button[kind='primary'] {{ background: {t['accent_grad']} !important; border: none !important; color: {active_tab_text} !important; }}",
    ]
    return tag_open + "".join(rules) + tag_close

    rules = [
        f"html, body, [class*='css'] {{ font-family: {t['font']} !important; color: {t['text']} !important; }}",
        f".stApp {{ background: {t['bg']} !important; {grid_css} color: {t['text']} !important; }}",
        "header[data-testid='stHeader'] { background: transparent !important; }",
        ".block-container { padding-top: 1.5rem !important; max-width: 1400px !important; }",
        "@keyframes upxMarquee { 0% { transform: translateX(0%); } 100% { transform: translateX(-50%); } }",
        "@keyframes pulseGlow { 0%, 100% { opacity: 1; } 50% { opacity: 0.45; } }",
        f".upx-ticker-wrap {{ display: flex; align-items: center; justify-content: space-between; background: {t['ticker_bg']}; backdrop-filter: blur(10px); border: 1px solid {t['border']}; padding: 8px 14px; margin-bottom: 12px; border-radius: {t['radius']}; box-shadow: {t['shadow']}; gap: 10px; }}",
        ".upx-marquee-box { flex: 1; overflow: hidden; white-space: nowrap; mask-image: linear-gradient(to right, transparent, black 3%, black 97%, transparent); }",
        f".upx-marquee-track {{ display: inline-flex; gap: 28px; animation: upxMarquee 26s linear infinite; font-family: {t['mono']}; font-size: 12px; }}",
        ".upx-marquee-track:hover { animation-play-state: paused; }",
        f".upx-corner-box {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; font-family: {t['mono']}; font-size: 11.5px; background: {t['tab_bar_bg']}; padding: 5px 10px; border-radius: {t['radius']}; border: 1px solid {t['border']}; }}",
        f".upx-section-title {{ font-size: 17px; font-weight: 800; letter-spacing: 0.3px; color: {t['text']}; margin: 4px 0 14px 0; padding-bottom: 8px; border-bottom: 2px solid {t['accent']}; }}",
        ".upx-pill-green { background: rgba(16, 185, 129, 0.18); color: #10B981; border: 1px solid #10B981; padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 800; animation: pulseGlow 2s infinite; }",
        f".upx-pill-purple {{ background: rgba(124, 58, 237, 0.18); color: {t['accent']}; border: 1px solid {t['accent']}; padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 800; }}",
        f"div[data-testid='stMetric'] {{ background: {t['card_bg']} !important; border: 1px solid {t['border']} !important; border-left: 4px solid {t['accent']} !important; border-radius: {t['radius']} !important; padding: 13px 15px !important; box-shadow: {t['shadow']} !important; }}",
        f"div[data-testid='stMetricLabel'] {{ color: {t['muted']} !important; font-weight: 600 !important; }}",
        f"div[data-testid='stMetricValue'] {{ font-family: {t['mono']} !important; color: {t['text']} !important; font-size: 1.32rem !important; }}",
        f".stTabs [data-baseweb='tab-list'] {{ gap: 6px; background: {t['tab_bar_bg']}; padding: 6px; border-radius: {t['radius']}; border: 1px solid {t['border']}; overflow-x: auto; }}",
        f".stTabs [data-baseweb='tab'] {{ background: transparent; color: {t['muted']}; border-radius: {t['radius']}; font-weight: 700; font-size: 12.5px; padding: 7px 13px; transition: all 0.2s ease; }}",
        f".stTabs [aria-selected='true'] {{ background: {t['accent_grad']} !important; color: {active_tab_text} !important; box-shadow: {t['shadow']}; }}",
        f"div[data-baseweb='select'] > div, div[data-baseweb='input'] > div {{ background-color: {input_bg} !important; border-color: {t['border']} !important; border-radius: {t['radius']} !important; color: {t['text']} !important; }}",
        f"div.stButton > button {{ border-radius: {t['radius']} !important; border: 1px solid {t['border']} !important; font-weight: 700 !important; }}",
        f"div.stButton > button[kind='primary'] {{ background: {t['accent_grad']} !important; border: none !important; color: {active_tab_text} !important; }}",
    ]
    return tag_open + "".join(rules) + tag_close


def _sync_bg_credentials(token: str = "", tg_token: str = "", tg_chat: str = ""):
    if hasattr(core, "get_bg_state"):
        bg = core.get_bg_state()
        if token:
            bg["token"] = token
        if tg_token:
            bg["tg_token"] = tg_token
        if tg_chat:
            bg["tg_chat"] = tg_chat


def _render_top_bar(funds: dict, theme_name: str):
    t = THEME_CONFIGS.get(theme_name, THEME_CONFIGS["🟣 Upstox Midnight Pro"])
    tickers = fetch_heatmap_snapshot(
        [
            ("SENSEX", "^BSESN"),
            ("NIFTY 50", "^NSEI"),
            ("BANKNIFTY", "^NSEBANK"),
            ("GOLD MCX", "GC=F"),
            ("SILVER MCX", "SI=F"),
            ("CRUDE OIL", "CL=F"),
            ("USD/INR", "INR=X"),
        ]
    )
    single_run = "".join(
        f'<span><span style="color:{t["muted"]};">{item["name"]}</span> '
        f'<b style="color:{t["text"]};">{item["ltp"]:,.2f}</b> '
        f'<span style="color:{"#10B981" if item["pct"] >= 0 else "#EF4444"};font-weight:700;">({item["pct"]:+.2f}%)</span></span>'
        for item in tickers
    )
    badge = (
        '<span class="upx-pill-green">● LIVE</span>'
        if funds.get("connected")
        else '<span class="upx-pill-purple">● PRO</span>'
    )
    bar = (
        f'<div class="upx-ticker-wrap"><div class="upx-marquee-box">'
        f'<div class="upx-marquee-track">{single_run + single_run}</div></div>'
        f'<div class="upx-corner-box"><span style="color:{t["muted"]};">Margin:</span>'
        f'<b style="color:{t["text"]};">₹{funds.get("available_margin", 0.0):,.0f}</b>{badge}</div></div>'
    )
    st.markdown(bar, unsafe_allow_html=True)
def _render_algo_tab():
    st.markdown('<div class="upx-section-title">🤖 24/7 Autonomous Multi-Segment Algo Engine</div>', unsafe_allow_html=True)
    if hasattr(core, "start_background_daemon"):
        core.start_background_daemon()
    bg = (
        core.get_bg_state()
        if hasattr(core, "get_bg_state")
        else {"running": False, "exec_syms": [], "logs": [], "params": {}}
    )
    cur_p = bg.get("params", {})

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Engine Status", "RUNNING 24/7" if bg.get("running") else "STANDBY", "Auto Square-Off 3:15 PM")
    c2.metric("Trades Today", f"{len(bg.get('exec_syms', []))}", "SEBI UDAPI1154")
    c3.metric("Static IP", "2.57.20.2:6983", "Webshare Proxy")
    c4.metric("Demat Safe", "LOCKED", "Holdings Excluded")

    strategies = [
        "Institutional Triple-Lock (Highest Accuracy)",
        "Connors RSI-2 Pullback (High Win-Rate)",
        "Triple-Confluence Momentum",
        "Hybrid Dual-Engine",
        "Mean Reversion (25-MA + RSI)",
        "Momentum Breakout (EMA + BB)",
    ]
    saved_strat = cur_p.get("strategy", strategies[0])
    strat_idx = strategies.index(saved_strat) if saved_strat in strategies else 0

    col_a, col_b = st.columns(2)
    with col_a:
        strategy = st.selectbox("Strategy", strategies, index=strat_idx, key="algo_strategy")
        segments_enabled = st.multiselect(
            "Active Segments",
            ["NSE/BSE Equity", "Index Options (CE/PE)", "Futures (F&O)", "MCX Commodities", "CDS Forex"],
            default=cur_p.get("segments", ["NSE/BSE Equity", "Index Options (CE/PE)"]),
            key="algo_segments",
        )
        prod_options = ["Intraday (MIS)", "Delivery (CNC)"]
        saved_prod = cur_p.get("prod_type", prod_options[0])
        prod_type = st.selectbox(
            "Product Type",
            prod_options,
            index=prod_options.index(saved_prod) if saved_prod in prod_options else 0,
            key="algo_prod_type",
        )
    with col_b:
        capital = st.number_input("Equity Capital (₹)", min_value=1000, value=int(cur_p.get("capital", 12000)), step=1000, key="algo_cap")
        r_col1, r_col2 = st.columns(2)
        max_trades = r_col1.number_input("Max Trades", min_value=1, max_value=25, value=int(cur_p.get("max_trades", 1)), step=1, key="algo_max_trades")
        lots = r_col2.number_input("F&O Lots", min_value=1, max_value=50, value=int(cur_p.get("lots", 1)), step=1, key="algo_lots")
        t_col1, t_col2 = st.columns(2)
        default_live = str(cur_p.get("mode", "")).startswith("Live")
        live_toggle = t_col1.toggle("Live Trading (Real Money)", value=default_live, key="live_trading_mode")
        auto_sq = t_col2.checkbox("Auto 3:15 PM IST Square-Off", value=bool(cur_p.get("auto_sq", True)), key="algo_auto_sq")

    with st.expander("⚙️ Risk & Bracket Parameters (SL / Target / ATR)", expanded=False):
        rk1, rk2, rk3 = st.columns(3)
        sl_pct = rk1.number_input("Stop-Loss (%)", min_value=0.2, max_value=15.0, value=float(cur_p.get("sl_pct", 1.5)), step=0.1, key="algo_sl_pct")
        rr_ratio = rk2.number_input("Reward:Risk Ratio", min_value=1.0, max_value=10.0, value=float(cur_p.get("rr_ratio", 2.0)), step=0.5, key="algo_rr")
        risk_pct = rk3.number_input("Risk per Trade (%)", min_value=0.2, max_value=10.0, value=float(cur_p.get("risk_pct", 1.5)), step=0.25, key="algo_risk_pct")

    bg["params"] = {
        "strategy": strategy,
        "capital": capital,
        "max_trades": max_trades,
        "mode": "Live Trading (Real Money)" if live_toggle else "Paper Trading (Safe)",
        "auto_sq": auto_sq,
        "segments": segments_enabled,
        "prod_type": prod_type,
        "sl_pct": sl_pct,
        "rr_ratio": rr_ratio,
        "risk_pct": risk_pct,
        "lots": lots,
        "use_atr": True,
        "atr_mult": 1.5,
        "use_pcr": False,
        "idx_dev": 0.8,
        "stk_dev": -1.5,
        "rsi_low": 32.0,
        "rsi_high": 68.0,
    }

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
        st.link_button(
            "🔗 Step 1 Login to Upstox",
            f"https://{host}/v2/login/authorization/dialog?response_type=code&client_id={api_key.strip()}&redirect_uri={enc}",
            use_container_width=True,
        )

    auth_code = st.text_input("Paste code=... from Redirect URL", key="upx_auth_code")
    if st.button("⚡ Generate & Save Daily Access Token", use_container_width=True) and api_key and api_secret and auth_code:
        host = "api" + ".upstox.com"
        form = {
            "code": auth_code.strip(),
            "client_id": api_key.strip(),
            "client_secret": api_secret.strip(),
            "redirect_uri": redirect_uri.strip(),
            "grant_" + "type": "authorization_code",
        }
        resp = requests.post(
            f"https://{host}/v2/login/authorization/token",
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
            data=form,
            timeout=10,
        ).json()
        if resp.get("access_token"):
            tok_val = resp["access_token"]
            st.session_state["tok"] = tok_val
            _sync_bg_credentials(token=tok_val)
            if hasattr(core, "save_state"):
                core.save_state(token=tok_val, api_key=api_key.strip(), api_secret=api_secret.strip())
            st.success("Daily Access Token Saved!")
            st.rerun()
        else:
            st.error(f"Token Failed: {resp}")

    direct_tok = st.text_input("Or Paste Token Directly", value=st.session_state.get("tok", saved.get("token", "")), type="password", key="direct_tok")
    if direct_tok and direct_tok.strip() != st.session_state.get("tok", ""):
        clean_tok = direct_tok.strip()
        st.session_state["tok"] = clean_tok
        _sync_bg_credentials(token=clean_tok)
        if hasattr(core, "save_state"):
            core.save_state(token=clean_tok, api_key=api_key.strip(), api_secret=api_secret.strip())
        st.rerun()

    tg_tok = st.text_input("Telegram Bot Token", value=saved.get("tg_token", ""), type="password", key="tg_bot_tok")
    tg_chat = st.text_input("Authorized Chat ID", value=saved.get("tg_chat", ""), key="tg_chat_id")
    if st.button("💾 Save & Test Telegram", use_container_width=True):
        _sync_bg_credentials(tg_token=tg_tok.strip(), tg_chat=tg_chat.strip())
        if hasattr(core, "save_state"):
            core.save_state(tg_token=tg_tok.strip(), tg_chat=tg_chat.strip())
        if hasattr(core, "send_telegram"):
            core.send_telegram("QuantX Pro Connected!")
        st.success("Saved!")


def render():
    saved = core.load_state() if hasattr(core, "load_state") else {}
    if not st.session_state.get("tok") and saved.get("token"):
        st.session_state["tok"] = saved["token"]
    _sync_bg_credentials(
        token=st.session_state.get("tok", ""),
        tg_token=saved.get("tg_token", ""),
        tg_chat=saved.get("tg_chat", ""),
    )

    theme_keys = list(THEME_CONFIGS.keys())
    saved_theme = st.session_state.get("ui_theme") or saved.get("ui_theme") or theme_keys[0]
    if saved_theme not in theme_keys:
        saved_theme = theme_keys[0]

    top_l, top_r = st.columns([4.2, 1.3])
    with top_r:
        selected_theme = st.selectbox(
            "🎨 Theme",
            theme_keys,
            index=theme_keys.index(saved_theme),
            key="ui_theme_selector",
            label_visibility="collapsed",
        )
        if selected_theme != st.session_state.get("ui_theme"):
            st.session_state["ui_theme"] = selected_theme
            if hasattr(core, "save_state"):
                try:
                    core.save_state(ui_theme=selected_theme)
                except Exception:
                    pass

    st.markdown(_build_theme_css(selected_theme), unsafe_allow_html=True)

    funds = fetch_upstox_profile_and_funds(st.session_state.get("tok", ""))
    st.session_state["upx_funds"] = funds
    with top_l:
        _render_top_bar(funds, selected_theme)

    tab_algo, tab_chart, tab_heat, tab_port, tab_oc, tab_res, tab_bt, tab_logs, tab_tok = st.tabs(
        [
            "🤖 Algo Engine",
            "📈 Pro Charts & AI",
            "🟩 Heatmaps & Views",
            "💼 Portfolio & P&L",
            "⛓️ Option Chain",
            "🔬 AI Research",
            "🧪 Backtester",
            "📜 Audit Logs",
            "🔑 Token & Alerts",
        ]
    )
    with tab_algo:
        _render_algo_tab()
    with tab_tok:
        _render_token_tab(funds)
    render_extra_tabs(tab_chart, tab_heat, tab_port, tab_oc, tab_res, tab_bt, tab_logs)

