import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import streamlit as st
import core
import scanner
import optchain
import research
import market_multi as mm

def _place_ticket_order(inst_token: str, r_sym: str, qty: int, side: str, prod: str, price: float, live_mode: bool):
    if not live_mode:
        st.info(f"[PAPER] {side} {qty} {r_sym} @ ₹{price:,.2f}")
        return
    try:
        sl_p = price * 0.985 if side == "BUY" else price * 1.015
        tgt_p = price * 1.03 if side == "BUY" else price * 0.97
        msg = core.place_bracket_order("LIVE", None, qty, prod, inst_token, r_sym, price, sl_p, tgt_p, tag="QX_PRO")
        st.success(msg)
    except Exception as e:
        st.error(str(e))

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
        st.warning("Live chart feed temporarily unavailable for this symbol.")
        return

    last_row, prev_row = df.iloc[-1], (df.iloc[-2] if len(df) > 1 else df.iloc[-1])
    ltp = float(last_row["Close"])
    chg = ltp - float(prev_row["Close"])
    pct = (chg / float(prev_row["Close"])) * 100 if float(prev_row["Close"]) else 0.0

    inst_token, r_sym, r_lot = ukey, sym, 1
    if seg == "Option Chain":
        oc1, oc2, oc3 = st.columns(3)
        exps = optchain.get_all_expiries(ukey) if hasattr(optchain, "get_all_expiries") else []
        sel_exp = oc1.selectbox("Expiry", exps if exps else ["Nearest"], key="pt_oc_exp")
        leg = oc2.radio("Option Type", ["CE", "PE"], horizontal=True, key="pt_oc_leg")
        opt_c = core.get_opt(sym, ltp, leg) if hasattr(core, "get_opt") else None
        if opt_c:
            inst_token = opt_c["instrument_key"]
            r_sym = opt_c.get("trading_symbol", f"{sym} {leg}")
            r_lot = int(opt_c.get("lot_size", 1))
            oc3.metric("Selected Strike", f"{opt_c.get('strike_price', 0)}", f"Lot: {r_lot}")
        if access_token and exps:
            with st.expander(f"⛓️ View Full {sym} Option Chain ({sel_exp})", expanded=False):
                oc_df, oc_meta = optchain.get_option_chain_data(ukey, sel_exp)
                if oc_df is not None and not oc_df.empty:
                    st.caption(f"PCR: {oc_meta.get('pcr')} | Support: {oc_meta.get('support')} | Resistance: {oc_meta.get('resistance')} | Max Pain: {oc_meta.get('max_pain')}")
                    st.dataframe(oc_df, use_container_width=True, hide_index=True, height=260)
    elif seg in ("Futures", "MCX") and hasattr(core, "get_nearest_future"):
        fut_c = core.get_nearest_future(sym)
        if fut_c:
            inst_token = fut_c["instrument_key"]
            r_sym = fut_c.get("trading_symbol", f"{sym} FUT")
            r_lot = int(fut_c.get("lot_size", 1))

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(f"{sym} Spot", f"₹{ltp:,.2f}", f"{chg:+.2f} ({pct:+.2f}%)")
    m2.metric("AI Signal", ai["direction"], f"Conf: {ai['confidence']}%")
    m3.metric("AI Target", f"₹{ai['target_price']:,.2f}", f"{ai['expected_move_pct']:+.2f}%")
    m4.metric("AI Stop-Loss", f"₹{ai['stop_loss']:,.2f}", f"RSI: {last_row['RSI_14']:.1f}")
    m5.metric("Contract Lot", f"{r_lot}", r_sym[:18])

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.74, 0.26])
    fig.add_trace(go.Candlestick(x=df["Timestamp"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], increasing_line_color="#00C076", decreasing_line_color="#FF4D4D", name="Price"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_9"], line=dict(color="#A78BFA", width=1.4), name="EMA 9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_21"], line=dict(color="#F59E0B", width=1.4), name="EMA 21"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_200"], line=dict(color="#38BDF8", width=1.8), name="EMA 200"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["RSI_14"], line=dict(color="#7C3AED", width=1.6), name="RSI 14"), row=2, col=1)
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=20, b=10), paper_bgcolor="#121016", plot_bgcolor="#17141F", font=dict(color="#E5E7EB", size=11), xaxis_rangeslider_visible=False)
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
            _place_ticket_order(inst_token, r_sym, qty, "BUY", pcode, ltp, live_mode)
        if b2.button("🔴 SELL", use_container_width=True, key="btn_q_sell"):
            _place_ticket_order(inst_token, r_sym, qty, "SELL", pcode, ltp, live_mode)

def render_heatmaps_and_views():
    st.markdown('<div class="upx-section-title">🟩 Market Heatmaps & Sector Grid</div>', unsafe_allow_html=True)
    mode = st.radio("View", ["Upstox Tile Grid", "Interactive Treemap"], horizontal=True, key="hm_mode")
    tiles = mm.fetch_heatmap_snapshot(getattr(mm, "SECTOR_HEATMAP_TILES", [("NIFTY 50", "^NSEI")]))
    if mode == "Upstox Tile Grid":
        cols = st.columns(3)
        for idx, item in enumerate(tiles):
            bg, bd, tc = ("#123828", "#00C076", "#00E68A") if item["pct"] >= 0 else ("#3B1519", "#FF4D4D", "#FF6B6B")
            cols[idx % 3].markdown(f'<div style="background:{bg};border:1px solid {bd};border-radius:10px;padding:10px;margin-bottom:10px;text-align:center;"><div style="font-size:11px;font-weight:700;color:#E5E7EB;">{item["name"]}</div><div style="font-size:16px;font-weight:800;color:#FFF;">{item["ltp"]:,.2f}</div><div style="font-size:11px;color:{tc};">{item["chg"]:+.2f} ({item["pct"]:+.2f}%)</div></div>', unsafe_allow_html=True)
    else:
        tdf = pd.DataFrame(tiles)
        tdf["Size"] = tdf["pct"].abs() + 0.5
        fig = px.treemap(tdf, path=["name"], values="Size", color="pct", color_continuous_scale=["#8B1E24", "#262133", "#00A86B"], color_continuous_midpoint=0)
        fig.update_layout(height=440, margin=dict(l=5, r=5, t=20, b=5), paper_bgcolor="#121016", font=dict(color="#FFF"))
        st.plotly_chart(fig, use_container_width=True)

def render_portfolio_pnl_and_history(access_token: str, funds: dict):
    st.markdown('<div class="upx-section-title">💼 Portfolio, Real-Time P&L & Trade History</div>', unsafe_allow_html=True)
    data = mm.fetch_upstox_orders_positions_holdings(access_token)
    positions, orders, holdings = data["positions"], data["orders"], data["holdings"]
    realised = sum(float(p.get("realised", 0.0) or 0.0) for p in positions)
    unrealised = sum(float(p.get("unrealised", 0.0) or 0.0) for p in positions)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Available Margin", f"₹{funds.get('available_margin', 0.0):,.2f}", f"Used: ₹{funds.get('used_margin', 0.0):,.2f}")
    c2.metric("Day's Total P&L", f"₹{realised + unrealised:+,.2f}", "All Segments")
    c3.metric("Realised P&L", f"₹{realised:+,.2f}", "Booked")
    c4.metric("Unrealised MTM", f"₹{unrealised:+,.2f}", "Open")
    t1, t2, t3 = st.tabs(["📊 Positions", "🧾 Trade History", "🏦 Demat Holdings (Safe)"])
    with t1:
        st.dataframe(pd.DataFrame(positions), use_container_width=True, hide_index=True) if positions else st.info("No positions today.")
        if st.button("🚨 EMERGENCY KILL-SWITCH", type="primary") and hasattr(core, "emergency_exit_all"):
            st.warning(f"Executed: {core.emergency_exit_all()}")
    with t2:
        st.dataframe(pd.DataFrame(orders), use_container_width=True, hide_index=True) if orders else st.info("No orders today.")
    with t3:
        st.caption("🛡️ Demat holdings are strictly protected and excluded from Kill-Switch & 3:15 PM Auto Square-Off.")
        st.dataframe(pd.DataFrame(holdings), use_container_width=True, hide_index=True) if holdings else st.info("No Demat holdings.")

