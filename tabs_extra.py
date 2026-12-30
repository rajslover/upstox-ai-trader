import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import streamlit as st
import core
import scanner
import optchain
import research
from market_multi import (
    SEGMENT_UNIVERSE,
    SECTOR_HEATMAP_TILES,
    fetch_ohlcv_with_indicators,
    compute_ai_prediction,
    fetch_heatmap_snapshot,
    fetch_upstox_orders_positions_holdings,
    resolve_segment_contract,
    execute_multi_segment_proxy_order,
)


def render_pro_chart_and_ai(access_token: str, live_mode: bool):
    st.markdown('<div class="upx-section-title">📈 Pro Terminal Chart & AI Prediction</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns([1.3, 1.3, 0.9, 1.5])
    seg = c1.selectbox("Segment", list(SEGMENT_UNIVERSE.keys()), key="chart_seg")
    sym = c2.selectbox("Instrument", list(SEGMENT_UNIVERSE[seg].keys()), key="chart_sym")
    tf = c3.selectbox("Timeframe", ["5m", "15m", "1h", "1d"], index=1, key="chart_tf")
    pmap = {"5m": "5d", "15m": "10d", "1h": "1mo", "1d": "1y"}
    df = fetch_ohlcv_with_indicators(SEGMENT_UNIVERSE[seg][sym]["yf"], period=pmap[tf], interval=tf)
    ai = compute_ai_prediction(df)
    bcls = "upx-pill-green" if ("BUY" in ai["direction"] or "BULL" in ai["direction"]) else ("upx-pill-red" if ("SELL" in ai["direction"] or "BEAR" in ai["direction"]) else "upx-pill-purple")
    c4.markdown(f'<div style="padding-top:26px;"><span class="{bcls}">🤖 AI: {ai["direction"]} ({ai["confidence"]}%)</span></div>', unsafe_allow_html=True)
    if df.empty:
        st.warning("Live feed temporarily unavailable.")
        return

    last_row, prev_row = df.iloc[-1], (df.iloc[-2] if len(df) > 1 else df.iloc[-1])
    ltp = float(last_row["Close"])
    chg = ltp - float(prev_row["Close"])
    pct = (chg / float(prev_row["Close"])) * 100 if float(prev_row["Close"]) else 0.0
    opt_side = "CE" if ("BUY" in ai["direction"] or "BULL" in ai["direction"]) else "PE"
    inst_token, r_sym, r_lot = resolve_segment_contract(seg, sym, ltp, opt_side)

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(f"{sym} Spot", f"₹{ltp:,.2f}", f"{chg:+.2f} ({pct:+.2f}%)")
    m2.metric("AI Target", f"₹{ai['target_price']:,.2f}", f"{ai['expected_move_pct']:+.2f}%")
    m3.metric("AI Stop-Loss", f"₹{ai['stop_loss']:,.2f}", ai["regime"])
    m4.metric("RSI-14 / RSI-2", f"{last_row['RSI_14']:.1f} / {last_row['RSI_2']:.1f}", "Momentum")
    m5.metric("Lot Size", f"{r_lot}", r_sym[:18])

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.74, 0.26])
    fig.add_trace(go.Candlestick(x=df["Timestamp"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], increasing_line_color="#00C076", decreasing_line_color="#FF4D4D", name="Price"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_9"], line=dict(color="#A78BFA", width=1.4), name="EMA 9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_21"], line=dict(color="#F59E0B", width=1.4), name="EMA 21"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_200"], line=dict(color="#38BDF8", width=1.8), name="EMA 200"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["RSI_14"], line=dict(color="#7C3AED", width=1.6), name="RSI 14"), row=2, col=1)
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=20, b=10), paper_bgcolor="#121016", plot_bgcolor="#17141F", font=dict(color="#E5E7EB", size=11), xaxis_rangeslider_visible=False)
    st.plotly_chart(fig, use_container_width=True)

    c_ai, c_ord = st.columns([1.15, 1.0])
    with c_ai:
        st.markdown(f"**🧠 QuantX AI Breakdown — {ai['direction']}**")
        for f in ai["factors"]:
            st.markdown(f"• {f}")
    with c_ord:
        o1, o2, o3 = st.columns(3)
        qty = o1.number_input("Qty", min_value=1, value=r_lot, step=r_lot, key="quick_qty")
        prod = o2.selectbox("Product", ["I (Intraday)", "D (Delivery)"], key="quick_prod")
        otype = o3.selectbox("Type", ["MARKET", "LIMIT"], key="quick_otype")
        if seg == "Options (CE / PE)":
            leg = st.radio("Leg", ["CE", "PE"], index=0 if opt_side == "CE" else 1, horizontal=True, key="opt_leg_pick")
            inst_token, r_sym, _ = resolve_segment_contract(seg, sym, ltp, leg)
        b1, b2 = st.columns(2)
        pcode = "I" if prod.startswith("I") else "D"
        if b1.button("🟢 BUY", use_container_width=True, key="btn_q_buy"):
            st.info(f"[PAPER] BUY {qty} {r_sym}") if not live_mode else st.write(execute_multi_segment_proxy_order(inst_token, r_sym, qty, "BUY", otype, pcode, ltp))
        if b2.button("🔴 SELL", use_container_width=True, key="btn_q_sell"):
            st.info(f"[PAPER] SELL {qty} {r_sym}") if not live_mode else st.write(execute_multi_segment_proxy_order(inst_token, r_sym, qty, "SELL", otype, pcode, ltp))


def render_heatmaps_and_views():
    st.markdown('<div class="upx-section-title">🟩 Market Heatmaps & Multi-Asset Grid</div>', unsafe_allow_html=True)
    mode = st.radio("View", ["Upstox Tile Grid", "Interactive Treemap", "Multi-Segment Summary"], horizontal=True, key="hm_mode")
    sec_tiles = fetch_heatmap_snapshot(SECTOR_HEATMAP_TILES)
    stk_tiles = fetch_heatmap_snapshot([(k, v["yf"]) for k, v in list(SEGMENT_UNIVERSE["Equity (NSE/BSE)"].items())[:9]])
    if mode == "Upstox Tile Grid":
        cols = st.columns(3)
        for idx, item in enumerate(sec_tiles + stk_tiles):
            bg, bd, tc = ("#123828", "#00C076", "#00E68A") if item["pct"] >= 0 else ("#3B1519", "#FF4D4D", "#FF6B6B")
            cols[idx % 3].markdown(f'<div style="background:{bg};border:1px solid {bd};border-radius:10px;padding:10px;margin-bottom:10px;text-align:center;"><div style="font-size:11px;font-weight:700;color:#E5E7EB;">{item["name"]}</div><div style="font-size:16px;font-weight:800;color:#FFF;">{item["ltp"]:,.2f}</div><div style="font-size:11px;color:{tc};">{item["chg"]:+.2f} ({item["pct"]:+.2f}%)</div></div>', unsafe_allow_html=True)
    elif mode == "Interactive Treemap":
        tdf = pd.DataFrame(sec_tiles + stk_tiles)
        tdf["Size"] = tdf["pct"].abs() + 0.5
        tdf["Group"] = ["Indices"] * len(sec_tiles) + ["Equities"] * len(stk_tiles)
        fig = px.treemap(tdf, path=["Group", "name"], values="Size", color="pct", color_continuous_scale=["#8B1E24", "#262133", "#00A86B"], color_continuous_midpoint=0)
        fig.update_layout(height=450, margin=dict(l=5, r=5, t=20, b=5), paper_bgcolor="#121016", font=dict(color="#FFF"))
        st.plotly_chart(fig, use_container_width=True)
    else:
        rows = [{"Segment": s_name, "Symbol": s, "Key": m["upstox"], "Lot": m["lot"], "LTP": round(fetch_heatmap_snapshot([(s, m["yf"])])[0]["ltp"], 2)} for s_name, syms in SEGMENT_UNIVERSE.items() for s, m in list(syms.items())[:3]]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_portfolio_pnl_and_history(access_token: str, funds: dict):
    st.markdown('<div class="upx-section-title">💼 Portfolio, Real-Time P&L & Trade History</div>', unsafe_allow_html=True)
    data = fetch_upstox_orders_positions_holdings(access_token)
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


def render_extra_tabs(tab_chart, tab_heatmap, tab_portfolio, tab_optchain, tab_research, tab_backtest, tab_logs):
    tok = st.session_state.get("tok", "")
    live = st.session_state.get("live_trading_mode", False)
    funds = st.session_state.get("upx_funds", {})
    with tab_chart:
        render_pro_chart_and_ai(tok, live)
    with tab_heatmap:
        render_heatmaps_and_views()
    with tab_portfolio:
        render_portfolio_pnl_and_history(tok, funds)
    with tab_optchain:
        optchain.render_option_chain(tok)
    with tab_research:
        research.render_research()
    with tab_backtest:
        all_syms = {**getattr(core, "INDICES", {}), **getattr(core, "STOCKS", {})}
        c1, c2, c3, c4 = st.columns(4)
        bt_sym = c1.selectbox("Symbol", list(all_syms.keys()), key="bt_sym")
        bt_strat = c2.selectbox("Strategy", ["Institutional Triple-Lock (Highest Accuracy)", "Connors RSI-2 Pullback", "Mean Reversion"], key="bt_strat")
        bt_sl = c3.number_input("SL %", 0.5, 10.0, 1.5, 0.25, key="bt_sl")
        bt_rr = c4.number_input("R:R", 1.0, 5.0, 2.0, 0.5, key="bt_rr")
        if st.button("🚀 Run 90-Day Backtest", type="primary") and tok:
            tdf = scanner.run_backtest(all_syms[bt_sym], 1.5, 32.0, bt_sl, bt_rr, bt_strat)
