import requests
import streamlit as st
import pandas as pd
import upstox_client
from datetime import datetime
from core import IST, get_api_client, emergency_exit_all, STOCKS, INDICES, get_bg_state
from optchain import get_fo_underlyings, get_option_chain_data
from scanner import run_backtest
from research import (
    get_seasonality_matrix, get_weekday_seasonality,
    compare_stocks_fundamentals, resolve_nse_equity_key
)

def show_research_tab():
    st.subheader("🧠 AI Deep Stock Research & Watchlist Bridge")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return

    bg = get_bg_state()
    if "custom_stocks" not in bg:
        bg["custom_stocks"] = {}

    universe = {**INDICES, **STOCKS, **bg["custom_stocks"]}
    r_tab1, r_tab2, r_tab3 = st.tabs([
        "📆 Weekly Edge & Watchlist",
        "📅 5-Year Monthly Seasonality",
        "⚖️ Fundamental Comparison"
    ])

    with r_tab1:
        w1, w2 = st.columns([2, 1])
        w_sym = w1.selectbox("Select Preset Index or Stock", list(universe.keys()), key="wk_sym")
        custom_w = w2.text_input("Or Type Custom NSE Stock (e.g. HAL, IRCTC)", key="cust_w").strip().upper()
        active_sym = custom_w if custom_w else w_sym

        c_btn1, c_btn2 = st.columns(2)
        if c_btn1.button("📆 Analyze Mon–Fri Pattern", type="primary", use_container_width=True):
            with st.spinner(f"Analyzing weekday edge for {active_sym}..."):
                try:
                    t_key = resolve_nse_equity_key(custom_w) if custom_w else universe[w_sym]
                    if not t_key:
                        st.error(f"Could not find NSE equity instrument for '{custom_w}'.")
                    else:
                        wk_df = get_weekday_seasonality(t_key)
                        if wk_df.empty:
                            st.info("Insufficient historical data.")
                        else:
                            # Highlight Next Trading Day (Thursday) Edge automatically
                            thu_row = wk_df[wk_df["Weekday"] == "Thursday"]
                            if not thu_row.empty:
                                r = thu_row.iloc[0]
                                st.success(f"🎯 **Thursday Live Edge ({active_sym}):** Win Rate **{r['Win Rate (%)']}%** | Avg Move **{r['Avg Move (%)']}%** | Bias: **{r['Day Bias']}**")
                            st.dataframe(wk_df, use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Weekday Pattern Error: {e}")

        if c_btn2.button(f"➕ Add '{active_sym}' to Live Algo Scanner", use_container_width=True):
            if custom_w:
                t_key = resolve_nse_equity_key(custom_w)
                if t_key:
                    bg["custom_stocks"][custom_w] = t_key
                    st.success(f"✅ '{custom_w}' added to 24/7 Live Algo Scanner Watchlist!")
                else:
                    st.error(f"Symbol '{custom_w}' not found on NSE.")
            else:
                st.info(f"'{w_sym}' is already active in your Live Algo Scanner!")

        if bg["custom_stocks"]:
            st.caption(f"Active Custom Watchlist in Scanner: **{', '.join(bg['custom_stocks'].keys())}**")

    with r_tab2:
        c1, c2 = st.columns([2, 1])
        s_sym = c1.selectbox("Select Index or Stock", list(universe.keys()), key="seas_sym")
        custom_m = c2.text_input("Or Type Custom NSE Stock (e.g. BEL)", key="cust_m").strip().upper()
        if st.button("📊 Analyze 5-Year Monthly Seasonality", type="primary"):
            with st.spinner("Analyzing 5 years of monthly candles..."):
                try:
                    t_key = resolve_nse_equity_key(custom_m) if custom_m else universe[s_sym]
                    if not t_key:
                        st.error(f"Symbol '{custom_m}' not found.")
                    else:
                        seas_df = get_seasonality_matrix(t_key)
                        st.dataframe(seas_df, use_container_width=True, hide_index=True) if not seas_df.empty else st.info("Insufficient data.")
                except Exception as e:
                    st.error(f"Seasonality Error: {e}")

    with r_tab3:
        c1, c2 = st.columns(2)
        st1 = c1.selectbox("Preset Stock A", list(STOCKS.keys()), index=0)
        cust_a = c1.text_input("Or Custom Stock A (e.g. HAL)", key="fa").strip().upper()
        st2 = c2.selectbox("Preset Stock B", list(STOCKS.keys()), index=1)
        cust_b = c2.text_input("Or Custom Stock B (e.g. BEL)", key="fb").strip().upper()
        sym_a, sym_b = (cust_a if cust_a else st1), (cust_b if cust_b else st2)
        if st.button("🔍 Compare Fundamentals", type="primary"):
            with st.spinner(f"Fetching fundamentals for {sym_a} vs {sym_b}..."):
                try:
                    st.dataframe(compare_stocks_fundamentals(sym_a, sym_b), use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Fundamental Error: {e}")

def show_oc_tab():
    st.subheader("📊 Live F&O Option Chain & OI Analytics")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return
    underlyings = get_fo_underlyings()
    selected = st.selectbox("Select Index or F&O Stock (180+ Supported)", list(underlyings.keys()))
    if st.button("🔄 Refresh Option Chain", use_container_width=True):
        st.rerun()
    try:
        df, meta = get_option_chain_data(underlyings[selected])
        if df is None or df.empty:
            st.info("No Option Chain data returned.")
            return
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Spot Price", f"₹{meta['spot']}")
        c2.metric("PCR (OI)", f"{meta['pcr']}")
        c3.metric("Support", f"₹{meta['support']}")
        c4.metric("Resistance", f"₹{meta['resistance']}")
        c5.metric("Max Pain", f"₹{meta['max_pain']}")
        st.caption(f"Nearest Expiry: **{meta['expiry']}**")
        df["dist"] = (df["Strike"] - meta["spot"]).abs()
        st.dataframe(df.nsmallest(24, "dist").sort_values("Strike").drop(columns=["dist"]), use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Option Chain Error: {e}")

def show_port_tab():
    st.subheader("💼 Live Capital, Holdings, Positions & Kill-Switch")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return
    try:
        tok = st.session_state.tok.strip()
        api_host = "api" + ".upstox.com"
        hdrs = {"accept": "application/json", "Authorization": f"Bearer {tok}"}

        f_res = requests.get(f"https://{api_host}/v2/user/get-funds-and-margin", headers=hdrs, timeout=10).json()
        eq = f_res.get("data", {}).get("equity", {})
        f1, f2, f3 = st.columns(3)
        f1.metric("💰 Available Capital", f"₹{float(eq.get('available_margin', 0) or 0):,.2f}")
        f2.metric("🔒 Used Margin", f"₹{float(eq.get('used_margin', 0) or 0):,.2f}")
        f3.metric("📥 Today's Pay-in", f"₹{float(eq.get('payin_amount', 0) or 0):,.2f}")

        st.divider()
        st.error("⚠️ Emergency Risk Control")
        if st.button("🚨 KILL-SWITCH: CANCEL ALL ORDERS & SQUARE OFF POSITIONS", type="primary", use_container_width=True):
            with st.spinner("Executing Emergency Exit..."):
                for line in emergency_exit_all():
                    st.warning(line)

        st.divider()
        st.subheader("🏦 Demat Holdings (Delivery Portfolio)")
        h_res = requests.get(f"https://{api_host}/v2/portfolio/long-term-holdings", headers=hdrs, timeout=10).json()
        holdings = h_res.get("data") or list()
        if holdings:
            hold_rows, tot_inv, tot_val = list(), 0.0, 0.0
            for h in holdings:
                qty = int(h.get("quantity", 0) or 0)
                avg_p = float(h.get("average_price", 0.0) or 0.0)
                ltp = float(h.get("last_price", 0.0) or 0.0)
                pnl = float(h.get("pnl", 0.0) or 0.0)
                tot_inv += qty * avg_p
                tot_val += qty * ltp
                hold_rows.append({
                    "Symbol": h.get("tradingsymbol") or h.get("trading_symbol", ""),
                    "Qty": qty, "Avg Price": round(avg_p, 2), "LTP": round(ltp, 2),
                    "Current Val": round(qty * ltp, 2), "P&L (₹)": round(pnl, 2)
                })
            hm1, hm2, hm3 = st.columns(3)
            hm1.metric("Total Invested", f"₹{tot_inv:,.2f}")
            hm2.metric("Current Value", f"₹{tot_val:,.2f}")
            hm3.metric("Holdings P&L", f"₹{(tot_val - tot_inv):,.2f}")
            st.dataframe(pd.DataFrame(hold_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No Demat holdings found in your Upstox account.")

        st.divider()
        st.subheader("📈 Today's Open Positions & Order Book")
        client = get_api_client()
        positions = upstox_client.PortfolioApi(client).get_positions(api_version="2.0").data or list()
        if positions:
            pos_rows = [{"Symbol": p.trading_symbol, "Product": p.product, "Net Qty": p.quantity, "Avg": round(float(p.average_price or 0), 2), "LTP": round(float(p.last_price or 0), 2), "MTM (₹)": round(float(p.pnl or 0), 2)} for p in positions]
            st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No open positions found today.")

        orders = upstox_client.OrderApi(client).get_order_book(api_version="2.0").data or list()
        if orders:
            ord_rows = [{"Time": o.order_timestamp, "Symbol": o.trading_symbol, "Side": o.transaction_type, "Type": o.order_type, "Qty": o.quantity, "Price": o.price, "Status": o.status} for o in orders]
            st.dataframe(pd.DataFrame(ord_rows), use_container_width=True, hide_index=True)
        else:
