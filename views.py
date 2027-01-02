import urllib.parse
import requests
import streamlit as st
import upstox_client
import core
from market_multi import fetch_upstox_profile_and_funds, fetch_heatmap_snapshot, fetch_upstox_orders_positions_holdings
from tabs_extra import render_extra_tabs

THEME_CONFIGS = {
    "☀️ Zerodha Kite Pro": {
        "bg": "#F4F6F9",
        "card_bg": "#FFFFFF",
        "surface": "#FFFFFF",
        "header_bg": "#FFFFFF",
        "tab_bar_bg": "#E2E8F0",
        "accent": "#387ED1",
        "accent_soft": "rgba(56, 126, 209, 0.12)",
        "accent_grad": "linear-gradient(135deg, #387ED1 0%, #2563EB 100%)",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "radius": "8px",
        "font": "'Inter', sans-serif",
        "mono": "'JetBrains Mono', monospace",
        "shadow": "0 2px 6px rgba(15, 23, 42, 0.06)",
    },
    "🟣 Upstox Midnight Pro": {
        "bg": "#110E1B",
        "card_bg": "#1A1529",
        "surface": "#161224",
        "header_bg": "#161224",
        "tab_bar_bg": "#231C38",
        "accent": "#8B5CF6",
        "accent_soft": "rgba(139, 92, 246, 0.20)",
        "accent_grad": "linear-gradient(135deg, #8B5CF6 0%, #6D28D9 100%)",
        "border": "#362C54",
        "text": "#F5F3FF",
        "muted": "#C4B5FD",
        "radius": "10px",
        "font": "'Inter', sans-serif",
        "mono": "'JetBrains Mono', monospace",
        "shadow": "0 4px 16px rgba(0, 0, 0, 0.45)",
    },
    "🟧 Bloomberg Terminal": {
        "bg": "#06080C",
        "card_bg": "#0E121B",
        "surface": "#0B0E16",
        "header_bg": "#0B0E16",
        "tab_bar_bg": "#161C29",
        "accent": "#F59E0B",
        "accent_soft": "rgba(245, 158, 11, 0.18)",
        "accent_grad": "linear-gradient(90deg, #F59E0B 0%, #D97706 100%)",
        "border": "#2A3447",
        "text": "#F8FAFC",
        "muted": "#FCD34D",
        "radius": "2px",
        "font": "'JetBrains Mono', monospace",
        "mono": "'JetBrains Mono', monospace",
        "shadow": "none",
    },
    "🟢 Cyber Matrix HUD": {
        "bg": "#040D0A",
        "card_bg": "#091E17",
        "surface": "#061712",
        "header_bg": "#061712",
        "tab_bar_bg": "#0D2B21",
        "accent": "#00E68A",
        "accent_soft": "rgba(0, 230, 138, 0.16)",
        "accent_grad": "linear-gradient(135deg, #00E68A 0%, #059669 100%)",
        "border": "#155E44",
        "text": "#ECFDF5",
        "muted": "#6EE7B7",
        "radius": "6px",
        "font": "'JetBrains Mono', monospace",
        "mono": "'JetBrains Mono', monospace",
        "shadow": "0 0 14px rgba(0, 230, 138, 0.14)",
    },
}

def _build_theme_css(theme_name: str) -> str:
    t = THEME_CONFIGS.get(theme_name, THEME_CONFIGS["☀️ Zerodha Kite Pro"])
    is_light = "Kite" in theme_name or "Light" in theme_name
    surface = t["surface"]
    hover_bg = "#E2E8F0" if is_light else t["tab_bar_bg"]
    active_txt = "#040D0A" if ("Matrix" in theme_name or "Bloomberg" in theme_name) else "#FFFFFF"
    tag_open = "<" + "style>"
    tag_close = "</" + "style>"

    rules = [
        f"html, body, .stApp {{ font-family: {t['font']} !important; color: {t['text']} !important; background: {t['bg']} !important; }}",
        "header[data-testid='stHeader'], div[data-testid='stToolbar'], div[data-testid='stDecoration'] { display: none !important; height: 0px !important; }",
        ".block-container { padding-top: 0.75rem !important; padding-bottom: 4.5rem !important; max-width: 1420px !important; }",
        f"p, span, label, h1, h2, h3, h4, .stMarkdown, [data-testid='stWidgetLabel'] * {{ color: {t['text']} !important; }}",
        f".stCaption, small {{ color: {t['muted']} !important; }}",
        "@keyframes upxMarquee { 0% { transform: translateX(0%); } 100% { transform: translateX(-50%); } }",
        f".qx-shell {{ background: {t['header_bg']} !important; border: 1px solid {t['border']} !important; border-top: 3px solid {t['accent']} !important; border-radius: {t['radius']}; padding: 10px 14px; margin-bottom: 10px; box-shadow: {t['shadow']}; }}",
        ".qx-top-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding-bottom: 8px; margin-bottom: 8px; border-bottom: 1px solid " + t["border"] + "; }",
        f".qx-brand {{ font-size: 16px; font-weight: 800; letter-spacing: 0.4px; color: {t['text']} !important; display: flex; align-items: center; gap: 8px; }}",
        f".qx-badge {{ background: {t['accent_soft']} !important; color: {t['accent']} !important; border: 1px solid {t['accent']} !important; padding: 2px 8px; border-radius: 999px; font-size: 10.5px; font-weight: 800; font-family: {t['mono']}; }}",
        ".qx-marquee-wrap { overflow: hidden; white-space: nowrap; mask-image: linear-gradient(to right, transparent, black 3%, black 97%, transparent); }",
        f".qx-marquee-track {{ display: inline-flex; gap: 26px; animation: upxMarquee 26s linear infinite; font-family: {t['mono']}; font-size: 12px; }}",
        f".qx-sec-hdr {{ font-size: 15px; font-weight: 800; color: {t['text']} !important; margin: 6px 0 10px 0; padding: 6px 10px; background: {t['accent_soft']}; border-left: 4px solid {t['accent']}; border-radius: {t['radius']}; }}",
        f"[data-testid='stMetric'] {{ background: {t['card_bg']} !important; border: 1px solid {t['border']} !important; border-top: 3px solid {t['accent']} !important; border-radius: {t['radius']} !important; padding: 12px 14px !important; box-shadow: {t['shadow']} !important; }}",
        f"[data-testid='stMetricLabel'] * {{ color: {t['muted']} !important; font-weight: 700 !important; font-size: 11.5px !important; }}",
        f"[data-testid='stMetricValue'] * {{ font-family: {t['mono']} !important; color: {t['text']} !important; font-size: 1.3rem !important; }}",
        f"[data-testid='stMetricDelta'] * {{ color: {t['accent']} !important; font-weight: 700 !important; }}",
        f".stTabs [data-baseweb='tab-list'] {{ gap: 6px; background: {t['tab_bar_bg']} !important; padding: 6px; border-radius: {t['radius']}; border: 1px solid {t['border']}; overflow-x: auto; }}",
        f".stTabs [data-baseweb='tab'] {{ background: transparent !important; border-radius: {t['radius']}; padding: 7px 12px; }}",
        f".stTabs [data-baseweb='tab'] * {{ color: {t['text']} !important; font-weight: 700 !important; font-size: 12.5px !important; }}",
        f".stTabs [aria-selected='true'] {{ background: {t['accent_grad']} !important; }}",
        f".stTabs [aria-selected='true'] * {{ color: {active_txt} !important; }}",
        f"[data-baseweb='select'] > div, [data-baseweb='input'] > div, [data-baseweb='base-input'] {{ background-color: {surface} !important; border: 1px solid {t['border']} !important; border-radius: {t['radius']} !important; color: {t['text']} !important; }}",
        f"[data-baseweb='select'] span, [data-baseweb='select'] input, [data-baseweb='select'] svg, [data-baseweb='input'] input {{ color: {t['text']} !important; fill: {t['text']} !important; -webkit-text-fill-color: {t['text']} !important; }}",
        f"[data-baseweb='tag'] {{ background-color: {t['accent_soft']} !important; border: 1px solid {t['accent']} !important; }}",
        f"[data-baseweb='tag'] * {{ color: {t['text']} !important; }}",
        f"[data-baseweb='popover'], [data-baseweb='popover'] > div, ul[role='listbox'], ul[role='listbox'] li {{ background-color: {surface} !important; color: {t['text']} !important; }}",
        f"ul[role='listbox'] li:hover {{ background-color: {hover_bg} !important; }}",
        f"[data-testid='stExpander'] {{ background-color: {t['card_bg']} !important; border: 1px solid {t['border']} !important; border-radius: {t['radius']} !important; }}",
        f"[data-testid='stDataFrame'] {{ background-color: {t['card_bg']} !important; border: 1px solid {t['border']} !important; border-radius: {t['radius']} !important; }}",
        f".stButton > button {{ border-radius: {t['radius']} !important; border: 1px solid {t['border']} !important; background: {surface} !important; }}",
        f".stButton > button * {{ color: {t['text']} !important; font-weight: 700 !important; }}",
        f".stButton > button[kind='primary'] {{ background: {t['accent_grad']} !important; border: none !important; }}",
        f".stButton > button[kind='primary'] * {{ color: {active_txt} !important; }}",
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

def _render_terminal_header(funds: dict, theme_name: str, engine_running: bool):
    t = THEME_CONFIGS.get(theme_name, THEME_CONFIGS["☀️ Zerodha Kite Pro"])
    tickers = fetch_heatmap_snapshot([("SENSEX", "^BSESN"), ("NIFTY 50", "^NSEI"), ("BANKNIFTY", "^NSEBANK"), ("GOLD MCX", "GC=F"), ("SILVER MCX", "SI=F"), ("CRUDE OIL", "CL=F"), ("USD/INR", "INR=X")])
    run_html = "".join(f'<span><span style="color:{t["muted"]};">{item["name"]}</span> <b style="color:{t["text"]};">{item["ltp"]:,.2f}</b> <span style="color:{"#10B981" if item["pct"] >= 0 else "#EF4444"};font-weight:700;">({item["pct"]:+.2f}%)</span></span>' for item in tickers)
    conn_txt = "● API LIVE" if funds.get("connected") else "● STANDBY"
    eng_txt = "⚡ ALGO ON" if engine_running else "⏸ ALGO OFF"
def _render_breadth_orb_hud(bg: dict):
    """Renders live 9:30 AM Market Breadth (Advances vs Declines) & 15-Min ORB status cards."""
    st.markdown('<div class="qx-sec-hdr">📡 9:30 AM Market Breadth & 15-Minute ORB Live Monitor</div>', unsafe_allow_html=True)

    col_hdr1, col_hdr2 = st.columns([3, 1])
    with col_hdr1:
        st.caption("Rule 1: Wait till 9:30 AM | Rule 2: 35+ Stocks in 1 Direction | Rule 3: 15m High/Low Breakout | Rule 4: Opposite SL & 1:2 Target")
    with col_hdr2:
        if st.button("🔄 Refresh 9:30 Breadth & ORB", use_container_width=True, key="btn_refresh_orb_hud"):
            tok = core._active_token() if hasattr(core, "_active_token") else st.session_state.get("tok", "")
            if not tok:
                st.warning("Connect Upstox Token first!")
            else:
                try:
                    from breadth_orb_engine import BreadthORBEngine, NIFTY_50_KEYS, BANK_NIFTY_KEYS
                    def _ctx():
                        state = core.get_bg_state()
                        state["access_token"] = tok
                        state["PROXIES"] = core.PROXIES
                        return state

                    eng = BreadthORBEngine(get_bg_state=_ctx, proxies=core.PROXIES)
                    for idx_key, sym_lbl, c_keys in [
                        ("NSE_INDEX|Nifty 50", "nifty", NIFTY_50_KEYS),
                        ("NSE_INDEX|Nifty Bank", "banknifty", BANK_NIFTY_KEYS),
                    ]:
                        br = eng.fetch_market_breadth(tok, core.PROXIES, c_keys)
                        orb = eng.fetch_first_15m_candle(tok, core.PROXIES, idx_key)
                        rng = round(orb["high"] - orb["low"], 2)
                        adv_ok = br["advances"] >= int(br["total"] * 0.70)
                        dec_ok = br["declines"] >= int(br["total"] * 0.70)
                        bias = "BUY (CE)" if adv_ok else ("SELL (PE)" if dec_ok else "NO_TRADE")
                        bg[f"breadth_orb_{sym_lbl}"] = {
                            "status": "ARMED" if bias != "NO_TRADE" else "NO_TRADE",
                            "bias": bias,
                            "breadth": br,
                            "orb_high": round(orb["high"], 2),
                            "orb_low": round(orb["low"], 2),
                            "entry_trigger": round(orb["high"] if adv_ok else orb["low"], 2),
                            "stop_loss": round(orb["low"] if adv_ok else orb["high"], 2),
                            "target_1_2": round((orb["high"] + 2 * rng) if adv_ok else (orb["low"] - 2 * rng), 2),
                            "date": orb.get("date", ""),
                        }
                except Exception as e:
                    st.error(f"Breadth Fetch Error: {e}")

    c_nifty, c_bnf = st.columns(2)
    for col_box, title, state_key in [
        (c_nifty, "NIFTY 50 (50 Stocks)", "breadth_orb_nifty"),
        (c_bnf, "BANK NIFTY (Banking Stocks)", "breadth_orb_banknifty"),
    ]:
        with col_box:
            info = bg.get(state_key)
            if not info:
                st.info(f"**{title}:** Waiting for 9:30 AM evaluation (or click Refresh above).")
                continue

            br = info.get("breadth") or {}
            adv = br.get("advances", 0)
            dec = br.get("declines", 0)
            tot = br.get("total", 0)
            status = info.get("status", "WAIT")
            bias = info.get("bias", "-")

            m1, m2, m3 = st.columns(3)
            m1.metric(f"{title}", f"{status}", f"Bias: {bias}")
            m2.metric("Advances 🟢", f"{adv} / {tot}", f"Intraday >Open: {br.get('intraday_advances', 0)}")
            m3.metric("Declines 🔴", f"{dec} / {tot}", f"Intraday <Open: {br.get('intraday_declines', 0)}")

            if "orb_high" in info:
                st.caption(
                    f"15m Range: **High {info['orb_high']}** | **Low {info['orb_low']}** | "
                    f"Trigger: **{info.get('entry_trigger')}** | Spot SL: **{info.get('stop_loss')}** | "
                    f"1:2 Target: **{info.get('target_1_2')}**"
                )
            elif info.get("reason"):
                st.caption(f"ℹ️ {info['reason']}")

def _render_algo_tab():
    st.markdown('<div class="qx-sec-hdr">🤖 QuantX Pro Dual-Engine (Paper Sandbox + Real Money Live)</div>', unsafe_allow_html=True)
    if hasattr(core, "start_background_daemon"):
        core.start_background_daemon()
    bg = core.get_bg_state() if hasattr(core, "get_bg_state") else {"running": False, "exec_syms": [], "logs": [], "params": {}}
    cur_p = bg.get("params", {})
    paper_syms = bg.setdefault("paper_exec_syms", [])
    live_syms = bg.setdefault("live_exec_syms", [])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Server Daemon", "RUNNING 24/7" if bg.get("running") else "STANDBY", "Auto Square-Off 3:15 PM")
    c2.metric("Paper Trades", f"{len(paper_syms)} / {cur_p.get('max_paper_trades', 5)}", "Virtual Sandbox")
    c3.metric("Live Real Trades", f"{len(live_syms)} / {cur_p.get('max_live_trades', 1)}", "Real Money Orders")
    c4.metric("Static IP & Demat", "2.57.20.2", "Holdings Locked")

    engine_modes = [
        "Both (9:30 ORB + Main Scanner)",
        "Only 9:30 AM Breadth + 15m ORB",
        "Only Main Scanner (Triple-Lock / RSI-2)",
    ]
    saved_eng_mode = cur_p.get("orb_engine_mode", engine_modes[0])
    eng_mode_idx = engine_modes.index(saved_eng_mode) if saved_eng_mode in engine_modes else 0

    strategies = ["Institutional Triple-Lock (Highest Accuracy)", "Connors RSI-2 Pullback (High Win-Rate)", "Triple-Confluence Momentum", "Hybrid Dual-Engine", "Mean Reversion (25-MA + RSI)", "Momentum Breakout (EMA + BB)"]
    saved_strat = cur_p.get("strategy", strategies[0])
    strat_idx = strategies.index(saved_strat) if saved_strat in strategies else 0

    s0, s1, s2, s3 = st.columns(4)
    orb_engine_mode = s0.selectbox("Active Engine Mode", engine_modes, index=eng_mode_idx, key="algo_orb_eng_mode")
    strategy = s1.selectbox("Scanner Strategy", strategies, index=strat_idx, key="algo_strategy")
    segments_enabled = s2.multiselect("Active Segments", ["NSE/BSE Equity", "Index Options (CE/PE)", "Futures (F&O)", "MCX Commodities", "CDS Forex"], default=cur_p.get("segments", ["NSE/BSE Equity", "Index Options (CE/PE)"]), key="algo_segments")
    prod_options = ["Intraday (MIS)", "Delivery (CNC)"]
    saved_prod = cur_p.get("prod_type", prod_options[0])
    prod_type = s3.selectbox("Product Type", prod_options, index=prod_options.index(saved_prod) if saved_prod in prod_options else 0, key="algo_prod_type")

    box_paper, box_live = st.columns(2)
    with box_paper:
        st.markdown('<div class="qx-sec-hdr">🧪 BOX 1: Paper Trading (24/7 Continuous)</div>', unsafe_allow_html=True)
        paper_enabled = st.toggle("Enable Continuous Paper Trading", value=bool(cur_p.get("paper_enabled", True)), key="paper_mode_toggle")
        p_c1, p_c2 = st.columns(2)
        paper_cap = p_c1.number_input("Virtual Capital (₹)", min_value=5000, value=int(cur_p.get("paper_capital", 50000)), step=5000, key="paper_cap")
        max_paper_trades = p_c2.number_input("Max Paper Trades", min_value=1, max_value=50, value=int(cur_p.get("max_paper_trades", 5)), step=1, key="paper_max_t")
        if st.button("🔄 Reset Paper Counter", use_container_width=True, key="btn_rst_paper"):
            bg["paper_exec_syms"] = []
            st.info("Paper trade counter reset to 0.")

    with box_live:
        st.markdown('<div class="qx-sec-hdr">💰 BOX 2: Real Money Live Trading</div>', unsafe_allow_html=True)
        live_enabled = st.toggle("🔴 ACTIVATE LIVE REAL-MONEY AUTO-TRADE", value=bool(cur_p.get("live_enabled", False)), key="live_trading_mode")
        l_c1, l_c2, l_c3 = st.columns(3)
        capital = l_c1.number_input("Real Capital (₹)", min_value=1000, value=int(cur_p.get("capital", 12000)), step=1000, key="algo_cap")
        max_live_trades = l_c2.number_input("Max Live Trades", min_value=1, max_value=25, value=int(cur_p.get("max_live_trades", 1)), step=1, key="algo_max_trades")
        lots = l_c3.number_input("Live Lots", min_value=1, max_value=50, value=int(cur_p.get("lots", 1)), step=1, key="algo_lots")
        if st.button("🔄 Reset Live Counter", use_container_width=True, key="btn_rst_live"):
            bg["live_exec_syms"] = []
            bg["exec_syms"] = []
            bg["peak_prices"] = {}
            bg["orb_active_legs"] = {}
            st.info("Live trade counter reset to 0.")

    with st.expander("⚙️ Risk, Trailing SL & Peak Profit Exit Settings", expanded=False):
        rk1, rk2, rk3, rk4 = st.columns(4)
        sl_pct = rk1.number_input("Trailing / Initial SL (%)", min_value=0.2, max_value=15.0, value=float(cur_p.get("sl_pct", 1.5)), step=0.1, key="algo_sl_pct")
        rr_ratio = rk2.number_input("Reward:Risk Ratio", min_value=1.0, max_value=10.0, value=float(cur_p.get("rr_ratio", 2.0)), step=0.5, key="algo_rr")
        risk_pct = rk3.number_input("Risk per Trade (%)", min_value=0.2, max_value=10.0, value=float(cur_p.get("risk_pct", 1.5)), step=0.25, key="algo_risk_pct")
        auto_sq = rk4.checkbox("Auto 3:15 PM Square-Off", value=bool(cur_p.get("auto_sq", True)), key="algo_auto_sq")

    bg["params"] = {
        "orb_engine_mode": orb_engine_mode,
        "strategy": strategy,
        "segments": segments_enabled,
        "prod_type": prod_type,
        "paper_enabled": paper_enabled,
        "paper_capital": paper_cap,
        "max_paper_trades": max_paper_trades,
        "paper_lots": 1,
        "live_enabled": live_enabled,
        "capital": capital,
        "max_live_trades": max_live_trades,
        "max_trades": max_live_trades,
        "lots": lots,
        "mode": "Live Trading (Real Money)" if live_enabled else "Paper Trading (Safe)",
        "auto_sq": auto_sq,
        "sl_pct": sl_pct,
        "rr_ratio": rr_ratio,
        "risk_pct": risk_pct,
        "use_atr": True,
        "atr_mult": 1.5,
        "use_pcr": False,
    }

    b1, b2, b3, b4 = st.columns(4)
    if b1.button("▶️ START 24/7 ENGINE", use_container_width=True, type="primary"):
        bg["running"] = True
        st.success("24/7 Dual-Engine Daemon Started!")
    if b2.button("🔍 SCAN NOW", use_container_width=True):
        import scanner
        if st.session_state.get("tok"):
            with st.spinner("Scanning live market..."):
                bg["last_scan"] = scanner.run_live_scanner(bg["params"])
        else:
            st.warning("Connect Upstox Token first!")
    if b3.button("⏹️ STOP ENGINE", use_container_width=True):
        bg["running"] = False
        st.warning("24/7 Background Scanner Paused.")
    if b4.button("🚨 EMERGENCY KILL-SWITCH", use_container_width=True):
        st.error(f"Emergency Exit: {core.emergency_exit_all() if hasattr(core, 'emergency_exit_all') else 'Done'}")

    _render_breadth_orb_hud(bg)

    st.markdown('<div class="qx-sec-hdr">⚡ Active Live Trades & Trailing Profit Monitor</div>', unsafe_allow_html=True)
    tok = st.session_state.get("tok", "")
    active_rows, closed_pos_rows = [], []
    if tok:
        try:
            port_data = fetch_upstox_orders_positions_holdings(tok)
            peaks = bg.get("peak_prices", {})
            for p in port_data.get("positions", []):
                qty = int(p.get("Qty", 0))
                sym = str(p.get("Symbol", "")).strip()
                buy_p = float(p.get("Buy Price", 0.0))
                sell_p = float(p.get("Sell Price", 0.0))
                ltp = float(p.get("LTP", 0.0))
                pnl = float(p.get("P&L", 0.0))
                if not sym:
                    continue
                if qty != 0:
                    gain_pct = ((ltp - buy_p) / buy_p * 100.0) if buy_p > 0 else 0.0
                    peak_p = max(peaks.get(p.get("Token", ""), buy_p), ltp)
                    tsl_state = "PEAK WATCH (RSI>80)" if gain_pct >= 6.0 else ("TRAILING SL ACTIVE" if gain_pct >= 1.2 else "INITIAL SL")
                    active_rows.append({"Symbol": sym, "Qty": qty, "Entry (₹)": round(buy_p, 2), "LTP (₹)": round(ltp, 2), "Peak (₹)": round(peak_p, 2), "PnL %": f"{gain_pct:+.2f}%", "Net P&L (₹)": round(pnl, 2), "Bot Protection": tsl_state})
                elif buy_p > 0 or sell_p > 0:
                    closed_pos_rows.append({"Symbol": sym, "Buy Avg (₹)": round(buy_p, 2), "Sell Avg (₹)": round(sell_p, 2), "Realized P&L (₹)": round(pnl, 2), "Status": "COMPLETED ✅"})
        except Exception:
            pass

    if active_rows:
        st.dataframe(active_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No live real-money positions open right now. Toggle ON 'Box 2: Real Money Live Trading' whenever you want live execution.")

    st.markdown('<div class="qx-sec-hdr">✅ Completed Real Trades & Paper Sandbox Executions</div>', unsafe_allow_html=True)
    if closed_pos_rows:
        st.dataframe(closed_pos_rows, use_container_width=True, hide_index=True)
    trade_logs = [str(x) for x in bg.get("logs", []) if any(k in str(x) for k in ("[LIVE]", "[PAPER]", "[ORB", "[TRAIL SL]", "[PEAK EXIT]", "KILL-SWITCH", "AUTO 3:15"))]
    if trade_logs:
        st.dataframe([{"Execution / Profit Lock Log": line} for line in trade_logs[:20]], use_container_width=True, hide_index=True)
    elif not closed_pos_rows:
        st.caption("No completed real or paper executions yet in this session.")

    st.markdown('<div class="qx-sec-hdr">📊 Live Scanned Shares & Signals</div>', unsafe_allow_html=True)
    last_scan = bg.get("last_scan")
    if last_scan is not None and not last_scan.empty:
        st.dataframe(last_scan, use_container_width=True, hide_index=True)
        sig_df = last_scan[last_scan["Signal"] != "WAIT"]
        if not sig_df.empty and tok:
            m1, m2 = st.columns([2, 1])
            pick_sym = m1.selectbox("⚡ Manual Live Execute Any Active Signal Now:", sig_df["Symbol"].tolist(), key="man_live_sym")
            m2.markdown("<div style='padding-top:28px;'></div>", unsafe_allow_html=True)
            if m2.button("🚀 EXECUTE LIVE NOW", use_container_width=True, type="primary", key="btn_man_live_exec"):
                row = sig_df[sig_df["Symbol"] == pick_sym].iloc[0]
                sl_d = float(row["ATR"]) * 1.5
                ltp_v = float(row["LTP"])
                rr_v = float(cur_p.get("rr_ratio", 2.0))
                if row["Segment"] == "INDEX":
                    opt = core.get_opt(pick_sym, ltp_v, "CE" if "CE" in row["Signal"] else "PE")
                    if opt:
                        q_api = upstox_client.MarketQuoteApi(core.get_api_client())
                        oltp = float(list(q_api.ltp(symbol=opt["instrument_key"], api_version="2.0").data.values())[0].last_price)
                        qty = int(opt["lot_size"]) * int(lots)
                        msg = core.place_bracket_order("Live Trading (Real Money)", None, qty, "I", opt["instrument_key"], opt["trading_symbol"], oltp, oltp * (1 - sl_pct / 100), oltp * (1 + (sl_pct * rr_v) / 100), tag="QX_MAN")
                        bg["logs"].insert(0, msg)
                        live_syms.append(pick_sym)
                        st.success(msg)
                else:
                    qty = max(1, int((float(capital) * (float(risk_pct) / 100)) / max(sl_d, 1.0)))
                    p_code = "D" if "Delivery" in prod_type else "I"
                    msg = core.place_bracket_order("Live Trading (Real Money)", None, qty, p_code, row["Token"], pick_sym, ltp_v, ltp_v - sl_d, ltp_v + (sl_d * rr_v), tag="QX_MAN")
                    bg["logs"].insert(0, msg)
                    live_syms.append(pick_sym)
                    st.success(msg)
    else:
        st.info("Click '🔍 SCAN NOW' or '▶️ START 24/7 ENGINE' to populate the live shares & signals table.")

def _render_token_tab(funds: dict):
    st.markdown('<div class="qx-sec-hdr">🔑 Token & Alerts (Upstox OAuth + Telegram)</div>', unsafe_allow_html=True)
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
    _sync_bg_credentials(token=st.session_state.get("tok", ""), tg_token=saved.get("tg_token", ""), tg_chat=saved.get("tg_chat", ""))

    bg = core.get_bg_state() if hasattr(core, "get_bg_state") else {}
    theme_keys = list(THEME_CONFIGS.keys())
    saved_theme = st.session_state.get("ui_theme") or saved.get("ui_theme") or theme_keys[0]
    if saved_theme not in theme_keys:
        saved_theme = theme_keys[0]

    funds = fetch_upstox_profile_and_funds(st.session_state.get("tok", ""))
    st.session_state["upx_funds"] = funds

    st.markdown(_build_theme_css(saved_theme), unsafe_allow_html=True)
    _render_terminal_header(funds, saved_theme, bool(bg.get("running")))

    ctrl_l, ctrl_r = st.columns(2)
    with ctrl_l:
        selected_theme = st.selectbox("🎨 Color & Terminal Theme", theme_keys, index=theme_keys.index(saved_theme), key="ui_theme_selector", label_visibility="collapsed")
    with ctrl_r:
        nav_mode = st.selectbox("📐 Navigation View", ["📑 Top Tab Bar", "🧭 Dropdown Menu View"], index=0, key="ui_nav_mode", label_visibility="collapsed")

    if selected_theme != st.session_state.get("ui_theme"):
        st.session_state["ui_theme"] = selected_theme
        if hasattr(core, "save_state"):
            try:
                core.save_state(ui_theme=selected_theme)
            except Exception:
                pass
        st.rerun()

    tab_names = ["🤖 Algo Engine", "📈 Pro Charts & AI", "🟩 Heatmaps & Views", "💼 Portfolio & P&L", "⛓️ Option Chain", "🔬 AI Research", "🧪 Backtester", "📜 Audit Logs", "🔑 Token & Alerts"]

    if nav_mode == "🧭 Dropdown Menu View":
        active_sec = st.selectbox("Select Terminal Module", tab_names, key="ui_module_jump")
        idx = tab_names.index(active_sec)
        if idx == 0:
            _render_algo_tab()
        elif idx == 8:
            _render_token_tab(funds)
        else:
            slots = [st.container() if i == (idx - 1) else st.empty() for i in range(7)]
            render_extra_tabs(*slots)
    else:
        tab_algo, tab_chart, tab_heat, tab_port, tab_oc, tab_res, tab_bt, tab_logs, tab_tok = st.tabs(tab_names)
        with tab_algo:
            _render_algo_tab()
        with tab_tok:
            _render_token_tab(funds)
        render_extra_tabs(tab_chart, tab_heat, tab_port, tab_oc, tab_res, tab_bt, tab_logs)

