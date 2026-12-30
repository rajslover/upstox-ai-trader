import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import streamlit as st

from core import INDICES, STOCKS, emergency_exit_all, get_bg_state
from scanner import run_backtest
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
    st.markdown('<div class="upx-section-title">📈 Pro Terminal Chart & AI Prediction Engine</div>', unsafe_allow_html=True)

    c1, c2, c3, c4 = st.columns([1.3, 1.3, 0.9, 1.5])
    with c1:
        segment = st.selectbox("Market Segment", list(SEGMENT_UNIVERSE.keys()), key="chart_seg")
    with c2:
        symbol_name = st.selectbox("Instrument / Contract", list(SEGMENT_UNIVERSE[segment].keys()), key="chart_sym")
    with c3:
        timeframe = st.selectbox("Timeframe", ["5m", "15m", "1h", "1d"], index=1, key="chart_tf")
    with c4:
        period_map = {"5m": "5d", "15m": "10d", "1h": "1mo", "1d": "1y"}
        df = fetch_ohlcv_with_indicators(
            SEGMENT_UNIVERSE[segment][symbol_name]["yf"],
            period=period_map[timeframe],
            interval=timeframe,
        )
        ai = compute_ai_prediction(df)
        badge_cls = "upx-pill-purple"
        if "BUY" in ai["direction"] or "BULL" in ai["direction"]:
            badge_cls = "upx-pill-green"
        elif "SELL" in ai["direction"] or "BEAR" in ai["direction"]:
            badge_cls = "upx-pill-red"
        st.markdown(
            f'<div style="padding-top:26px;"><span class="{badge_cls}">🤖 AI: {ai["direction"]} ({ai["confidence"]}%)</span></div>',
            unsafe_allow_html=True,
        )

    if df.empty:
        st.warning("Live feed temporarily unavailable for this contract. Try another timeframe or symbol.")
        return

    last_row = df.iloc[-1]
    prev_row = df.iloc[-2] if len(df) > 1 else last_row
    ltp = float(last_row["Close"])
    chg = ltp - float(prev_row["Close"])
    pct = (chg / float(prev_row["Close"])) * 100 if float(prev_row["Close"]) else 0.0
    color_hex = "#00C076" if chg >= 0 else "#FF4D4D"

    opt_side = "CE" if ("BUY" in ai["direction"] or "BULL" in ai["direction"]) else "PE"
    inst_token, resolved_symbol, resolved_lot = resolve_segment_contract(segment, symbol_name, ltp, opt_side)

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric(f"{symbol_name} Spot", f"₹{ltp:,.2f}", f"{chg:+.2f} ({pct:+.2f}%)")
    m2.metric("AI Target", f"₹{ai['target_price']:,.2f}", f"{ai['expected_move_pct']:+.2f}%")
    m3.metric("AI Stop-Loss", f"₹{ai['stop_loss']:,.2f}", ai["regime"])
    m4.metric("RSI-14 / RSI-2", f"{last_row['RSI_14']:.1f} / {last_row['RSI_2']:.1f}", "Momentum")
    m5.metric("Resolved Lot", f"{resolved_lot}", resolved_symbol[:18])

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.04, row_heights=[0.74, 0.26])
    fig.add_trace(
        go.Candlestick(
            x=df["Timestamp"],
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            increasing_line_color="#00C076",
            decreasing_line_color="#FF4D4D",
            name="Price",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_9"], line=dict(color="#A78BFA", width=1.4), name="EMA 9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_21"], line=dict(color="#F59E0B", width=1.4), name="EMA 21"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["EMA_200"], line=dict(color="#38BDF8", width=1.8), name="EMA 200"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["Timestamp"], y=df["RSI_14"], line=dict(color="#7C3AED", width=1.6), name="RSI 14"), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="#FF4D4D", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="#00C076", row=2, col=1)

    fig.update_layout(
        height=480,
        margin=dict(l=10, r=10, t=20, b=10),
        paper_bgcolor="#121016",
        plot_bgcolor="#17141F",
        font=dict(color="#E5E7EB", size=11),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor="#262133", showgrid=True)
    fig.update_yaxes(gridcolor="#262133", showgrid=True)
    st.plotly_chart(fig, use_container_width=True)

    left_ai, right_exec = st.columns([1.15, 1.0])
    with left_ai:
        st.markdown('<div class="upx-card">', unsafe_allow_html=True)
        st.markdown(f"**🧠 QuantX AI Signal Breakdown — <span style='color:{color_hex};'>{ai['direction']}</span>**", unsafe_allow_html=True)
        for f in ai["factors"]:
            st.markdown(f"• {f}")
        st.caption(f"Resolved Upstox Contract: `{resolved_symbol}` (`{inst_token}`)")
        st.markdown("</div>", unsafe_allow_html=True)

    with right_exec:
        st.markdown('<div class="upx-card">', unsafe_allow_html=True)
        st.markdown("**⚡ Multi-Segment Order Ticket (Routed via Static IP Proxy)**")
        o1, o2, o3 = st.columns(3)
        with o1:
            qty = st.number_input("Qty / Lots", min_value=1, value=resolved_lot, step=resolved_lot, key="quick_qty")
        with o2:
            prod = st.selectbox("Product", ["I (Intraday)", "D (Delivery/NRML)"], key="quick_prod")
        with o3:
            otype = st.selectbox("Type", ["MARKET", "LIMIT"], key="quick_otype")

        if segment == "Options (CE / PE)":
            chosen_opt = st.radio("Option Leg", ["CE", "PE"], index=0 if opt_side == "CE" else 1, horizontal=True, key="opt_leg_pick")
            inst_token, resolved_symbol, _ = resolve_segment_contract(segment, symbol_name, ltp, chosen_opt)

        b1, b2 = st.columns(2)
        prod_code = "I" if prod.startswith("I") else "D"
        with b1:
            if st.button("🟢 BUY / LONG", use_container_width=True, key="btn_quick_buy"):
                if not live_mode:
                    st.info(f"[PAPER ORDER] BUY {qty} {resolved_symbol} @ ₹{ltp:,.2f}")
                else:
                    res = execute_multi_segment_proxy_order(inst_token, resolved_symbol, qty, "BUY", otype, prod_code, ltp)
                    st.success(res["message"]) if res["status"] == "success" else st.error(res["message"])
        with b2:
            if st.button("🔴 SELL / SHORT", use_container_width=True, key="btn_quick_sell"):
                if not live_mode:
                    st.info(f"[PAPER ORDER] SELL {qty} {resolved_symbol} @ ₹{ltp:,.2f}")
                else:
                    res = execute_multi_segment_proxy_order(inst_token, resolved_symbol, qty, "SELL", otype, prod_code, ltp)
                    st.success(res["message"]) if res["status"] == "success" else st.error(res["message"])
        st.markdown("</div>", unsafe_allow_html=True)


def render_heatmaps_and_views():
    st.markdown('<div class="upx-section-title">🟩 Market Heatmaps & Multi-Asset Grid</div>', unsafe_allow_html=True)
    view_mode = st.radio(
        "Select Display Mode",
        ["Upstox Tile Grid (Sectors & Watchlist)", "Interactive Market Treemap", "Multi-Segment Summary Table"],
        horizontal=True,
        key="heatmap_mode",
    )

    sector_tiles = fetch_heatmap_snapshot(SECTOR_HEATMAP_TILES)
    watchlist_pairs = [(k, v["yf"]) for k, v in list(SEGMENT_UNIVERSE["Equity (NSE/BSE)"].items())[:12]]
    stock_tiles = fetch_heatmap_snapshot(watchlist_pairs)

    if view_mode == "Upstox Tile Grid (Sectors & Watchlist)":
        st.caption("Sectoral Indices Heatmap (Live Snapshot)")
        cols = st.columns(3)
        for idx, item in enumerate(sector_tiles):
            is_pos = item["pct"] >= 0
            bg = "#123828" if is_pos else "#3B1519"
            border = "#00C076" if is_pos else "#FF4D4D"
            txt_col = "#00E68A" if is_pos else "#FF6B6B"
            with cols[idx % 3]:
                card = (
                    f'<div style="background:{bg};border:1px solid {border};border-radius:10px;padding:12px;margin-bottom:10px;text-align:center;">'
                    f'<div style="font-size:11px;font-weight:700;color:#E5E7EB;">{item["name"]}</div>'
                    f'<div style="font-size:18px;font-weight:800;color:#FFFFFF;margin:4px 0;">{item["ltp"]:,.2f}</div>'
                    f'<div style="font-size:12px;font-weight:600;color:{txt_col};">{item["chg"]:+.2f} ({item["pct"]:+.2f}%)</div></div>'
                )
                st.markdown(card, unsafe_allow_html=True)

        st.caption("Top Watchlist Movers Heatmap")
        scols = st.columns(3)
        for idx, item in enumerate(stock_tiles):
            is_pos = item["pct"] >= 0
            bg = "#123828" if is_pos else "#3B1519"
            border = "#00C076" if is_pos else "#FF4D4D"
            txt_col = "#00E68A" if is_pos else "#FF6B6B"
            with scols[idx % 3]:
                scard = (
                    f'<div style="background:{bg};border:1px solid {border};border-radius:10px;padding:10px;margin-bottom:10px;text-align:center;">'
                    f'<div style="font-size:12px;font-weight:700;color:#FFFFFF;">{item["name"]}</div>'
                    f'<div style="font-size:16px;font-weight:800;color:#FFFFFF;margin:2px 0;">₹{item["ltp"]:,.2f}</div>'
                    f'<div style="font-size:11px;font-weight:600;color:{txt_col};">{item["chg"]:+.2f} ({item["pct"]:+.2f}%)</div></div>'
                )
                st.markdown(scard, unsafe_allow_html=True)

    elif view_mode == "Interactive Market Treemap":
        all_items = sector_tiles + stock_tiles
        tdf = pd.DataFrame(all_items)
        tdf["Size"] = tdf["pct"].abs() + 0.5
