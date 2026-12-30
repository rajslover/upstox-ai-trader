import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import core
import scanner
import optchain
import research
import market_multi as mm

def _get_strike_contract(sym: str, ukey: str, strike: float, leg: str):
    nm_map = {"NIFTY 50": "NIFTY", "BANKNIFTY": "BANKNIFTY", "FINNIFTY": "FINNIFTY", "MIDCPNIFTY": "MIDCPNIFTY", "SENSEX": "SENSEX", "BANKEX": "BANKEX"}
    nm = nm_map.get(sym, sym)
    for x in (core.cached_fo() or list()):
        if (x.get("underlying_key") == ukey or x.get("name") == nm or x.get("underlying_symbol") == nm) and x.get("instrument_type") == leg:
            if abs(float(x.get("strike_price", 0)) - float(strike)) < 0.01:
                return x
    return core.get_opt(sym, strike, leg) if hasattr(core, "get_opt") else None

def render_pro_chart_and_ai(access_token: str, live_mode: bool):
    st.markdown('<div class="upx-section-title">📈 Pro Terminal Chart & AI Prediction</div>', unsafe_allow_html=True)
    c1, c2 = st.columns([1.2, 1.0])
    seg = c1.selectbox("1️⃣ Select Segment", ["Equity", "Option Chain", "Futures", "MCX"], key="chart_seg")
    tf = c2.selectbox("Timeframe", ["5m", "15m", "1h", "1d"], index=1, key="chart_tf")

    if seg == "Equity":
        universe = mm.get_all_nse_cash_stocks() if hasattr(mm, "get_all_nse_cash_stocks") else dict(getattr(core, "STOCKS", {}))
        sym_lbl = "2️⃣ Select Cash Share (All NSE Equities)"
    elif seg in ("Option Chain", "Futures"):
        universe = mm.get_all_fno_underlyings() if hasattr(mm, "get_all_fno_underlyings") else dict(getattr(core, "INDICES", {}))
        sym_lbl = f"2️⃣ Select Share / Index for {seg}"
    else:
        mcx = getattr(mm, "MCX_MAP", {"GOLD (MCX)": {"upstox": "MCX_FO|GOLD", "yf": "GC=F", "lot": 100}})
        universe = {k: v["upstox"] for k, v in mcx.items()}
        sym_lbl = "2️⃣ Select MCX Commodity"

    keys = list(universe.keys())
    def_idx = keys.index("RELIANCE") if ("RELIANCE" in keys and seg == "Equity") else (keys.index("NIFTY 50") if "NIFTY 50" in keys else 0)
    sym = st.selectbox(sym_lbl, keys, index=def_idx, key="chart_sym")
    ukey = universe[sym]

    pmap = {"5m": "5d", "15m": "10d", "1h": "1mo", "1d": "1y"}
    yf_sym = mm.resolve_yf_symbol(seg, sym) if hasattr(mm, "resolve_yf_symbol") else f"{sym}.NS"
    df = mm.fetch_ohlcv_with_indicators(yf_sym, period=pmap[tf], interval=tf)
    ai = mm.compute_ai_prediction(df)
    if df.empty:
        st.warning("Live chart feed temporarily unavailable.")
        return

    last_row, prev_row = df.iloc[-1], (df.iloc[-2] if len(df) > 1 else df.iloc[-1])
    ltp = float(last_row["Close"])
    chg, pct = ltp - float(prev_row["Close"]), ((ltp - float(prev_row["Close"])) / max(float(prev_row["Close"]), 1e-6)) * 100
    inst_token, r_sym, r_lot = ukey, sym, 1

    if seg == "Option Chain":
        oc1, oc2, oc3 = st.columns([1.2, 1.2, 0.9])
        exps = optchain.get_all_expiries(ukey) if hasattr(optchain, "get_all_expiries") else list()
        sel_exp = oc1.selectbox("3️⃣ Expiry", exps if exps else ["Nearest"], key="pt_oc_exp")
        strikes = sorted(list({float(x["strike_price"]) for x in (core.cached_fo() or list()) if x.get("underlying_key") == ukey and x.get("strike_price")})) or [round(ltp, 0)]
        atm_idx = min(range(len(strikes)), key=lambda i: abs(strikes[i] - ltp))
        sel_strike = oc2.selectbox("4️⃣ Strike Price", strikes, index=atm_idx, key="pt_oc_strike")
        leg = oc3.radio("5️⃣ Type", ["CE", "PE"], horizontal=True, key="pt_oc_leg")
        opt_c = _get_strike_contract(sym, ukey, sel_strike, leg)
        if opt_c:
            inst_token, r_sym, r_lot = opt_c["instrument_key"], opt_c.get("trading_symbol", f"{sym} {sel_strike} {leg}"), int(opt_c.get("lot_size", 1))
        if access_token and exps:
            with st.expander(f"⛓️ Full {sym} Option Chain ({sel_exp})", expanded=False):
                oc_df, oc_meta = optchain.get_option_chain_data(ukey, sel_exp)
                if oc_df is not None and not oc_df.empty:
                    st.caption(f"PCR: {oc_meta.get('pcr')} | Support: {oc_meta.get('support')} | Resistance: {oc_meta.get('resistance')} | Max Pain: {oc_meta.get('max_pain')}")
                    st.dataframe(oc_df, use_container_width=True, hide_index=True, height=230)
    elif seg in ("Futures", "MCX") and hasattr(core, "get_nearest_future"):
        fut_c = core.get_nearest_future(sym)
        if fut_c:
            inst_token, r_sym, r_lot = fut_c["instrument_key"], fut_c.get("trading_symbol", f"{sym} FUT"), int(fut_c.get("lot_size", 1))

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(f"{sym} Spot", f"₹{ltp:,.2f}", f"{chg:+.2f} ({pct:+.2f}%)")
    m2.metric("AI Signal", ai["direction"], f"Conf: {ai['confidence']}%")
    m3.metric("AI Target", f"₹{ai['target_price']:,.2f}", f"{ai['expected_move_pct']:+.2f}%")
    m4.metric("AI Stop-Loss", f"₹{ai['stop_loss']:,.2f}", f"RSI: {last_row['RSI_14']:.1f}")
    m5.metric("Contract Lot", f"{r_lot}", r_sym[:20])

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.74, 0.26])
    fig.add_trace(go.Candlestick(x=df["Timestamp"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], increasing_line_color="#00C076", decreasing_line_color="#FF4D4D", name="Price"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_9"], line=dict(color="#A78BFA", width=1.4), name="EMA 9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_21"], line=dict(color="#F59E0B", width=1.4), name="EMA 21"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_200"], line=dict(color="#38BDF8", width=1.8), name="EMA 200"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["RSI_14"], line=dict(color="#7C3AED", width=1.6), name="RSI 14"), row=2, col=1)
    fig.update_layout(height=390, margin=dict(l=10, r=10, t=20, b=10), paper_bgcolor="#121016", plot_bgcolor="#17141F", font=dict(color="#E5E7EB", size=11), xaxis_rangeslider_visible=False)
    st.plotly_chart(fig, use_container_width=True)

    c_ai, c_ord = st.columns([1.15, 1.0])
    with c_ai:
        st.markdown(f"**🧠 QuantX AI Breakdown — {ai['direction']}**")
        for f in ai["factors"]:
            st.markdown(f"• {f}")
    with c_ord:
        o1, o2 = st.columns(2)
        qty = o1.number_input("Qty / Lots", min_value=1, value=r_lot, step=r_lot, key="quick_qty")
        prod = o2.selectbox("Product", ["I (Intraday)", "D (Delivery)"], key="quick_prod")
        pcode = "I" if prod.startswith("I") else "D"
        b1, b2 = st.columns(2)
        if b1.button("🟢 BUY", use_container_width=True, key="btn_q_buy"):
            st.info(f"[PAPER] BUY {qty} {r_sym}") if not live_mode else st.success(core.place_bracket_order("LIVE", None, qty, pcode, inst_token, r_sym, ltp, ltp * 0.985, ltp * 1.03, tag="QX_PRO"))
        if b2.button("🔴 SELL", use_container_width=True, key="btn_q_sell"):
            st.info(f"[PAPER] SELL {qty} {r_sym}") if not live_mode else st.success(core.place_bracket_order("LIVE", None, qty, pcode, inst_token, r_sym, ltp, ltp * 1.015, ltp * 0.97, tag="QX_PRO"))

def render_extra_tabs(tab_chart, tab_heatmap, tab_portfolio, tab_optchain, tab_research, tab_backtest, tab_logs):
    tok, live, funds = st.session_state.get("tok", ""), st.session_state.get("live_trading_mode", False), st.session_state.get("upx_funds", {})
    with tab_chart:
        render_pro_chart_and_ai(tok, live)
    with tab_heatmap:
        tiles = mm.fetch_heatmap_snapshot(getattr(mm, "SECTOR_HEATMAP_TILES", [("NIFTY 50", "^NSEI")]))
        cols = st.columns(3)
        for idx, item in enumerate(tiles):
            bg, bd, tc = ("#123828", "#00C076", "#00E68A") if item["pct"] >= 0 else ("#3B1519", "#FF4D4D", "#FF6B6B")
            cols[idx % 3].markdown(f'<div style="background:{bg};border:1px solid {bd};border-radius:10px;padding:10px;margin-bottom:10px;text-align:center;"><div style="font-size:11px;font-weight:700;color:#E5E7EB;">{item["name"]}</div><div style="font-size:16px;font-weight:800;color:#FFF;">{item["ltp"]:,.2f}</div><div style="font-size:11px;color:{tc};">{item["chg"]:+.2f} ({item["pct"]:+.2f}%)</div></div>', unsafe_allow_html=True)
    with tab_portfolio:
        data = mm.fetch_upstox_orders_positions_holdings(tok)
        st.metric("Available Margin", f"₹{funds.get('available_margin', 0.0):,.2f}")
        st.dataframe(pd.DataFrame(data["positions"]), use_container_width=True) if data["positions"] else st.info("No positions today.")
        st.dataframe(pd.DataFrame(data["orders"]), use_container_width=True) if data["orders"] else st.info("No orders today.")
        st.dataframe(pd.DataFrame(data["holdings"]), use_container_width=True) if data["holdings"] else st.info("No Demat holdings.")
    with tab_optchain:
        optchain.render_option_chain(tok)
    with tab_research:
        research.render_research()
    with tab_backtest:
        all_syms = {**getattr(core, "INDICES", {}), **getattr(core, "STOCKS", {})}
        bt_sym = st.selectbox("Symbol", list(all_syms.keys()), key="bt_sym")
        if st.button("🚀 Run 90-Day Backtest", type="primary") and tok:
            tdf = scanner.run_backtest(all_syms[bt_sym], 1.5, 32.0, 1.5, 2.0, "Institutional Triple-Lock (Highest Accuracy)")
            st.dataframe(tdf, use_container_width=True) if not tdf.empty else st.info("No signals in last 90 days.")
    with tab_logs:
        logs = core.get_bg_state().get("logs", list()) if hasattr(core, "get_bg_state") else list()
        st.code("\n".join(str(x) for x in logs[:80]), language="text") if logs else st.info("No logs yet today.")
