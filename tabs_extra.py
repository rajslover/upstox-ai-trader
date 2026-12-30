import requests
import streamlit as st
import pandas as pd
import upstox_client
from core import get_api_client, emergency_exit_all, STOCKS, INDICES
from optchain import get_fo_underlyings, get_option_chain_data
from scanner import run_backtest
from research import get_seasonality_matrix, compare_stocks_fundamentals

def show_research_tab():
    st.subheader("🧠 AI Deep Stock Research & Seasonality Matrix")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return
    r_tab1, r_tab2 = st.tabs(["📅 5-Year Monthly Seasonality", "⚖️ Fundamental Stock Comparison"])
    with r_tab1:
        universe = {**INDICES, **STOCKS}
        s_sym = st.selectbox("Select Index or Stock", list(universe.keys()), key="seas_sym")
        if st.button("📊 Analyze Monthly Seasonality", type="primary"):
            with st.spinner("Analyzing 5 years of monthly data..."):
                try:
                    seas_df = get_seasonality_matrix(universe[s_sym])
                    st.dataframe(seas_df, use_container_width=True, hide_index=True) if not seas_df.empty else st.info("Insufficient data.")
                except Exception as e:
                    st.error(f"Seasonality Error: {e}")
    with r_tab2:
        c1, c2 = st.columns(2)
        st1 = c1.selectbox("Stock A", list(STOCKS.keys()), index=0)
        st2 = c2.selectbox("Stock B", list(STOCKS.keys()), index=1)
        if st.button("🔍 Compare Fundamentals", type="primary"):
            with st.spinner(f"Fetching fundamentals for {st1} vs {st2}..."):
                try:
                    st.dataframe(compare_stocks_fundamentals(st1, st2), use_container_width=True, hide_index=True)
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
        holdings = h_res.get("data") or []
        if holdings:
            hold_rows, tot_inv, tot_val = [], 0.0, 0.0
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
        positions = upstox_client.PortfolioApi(client).get_positions(api_version="2.0").data or []
        if positions:
            pos_rows = [{"Symbol": p.trading_symbol, "Product": p.product, "Net Qty": p.quantity, "Avg": round(float(p.average_price or 0), 2), "LTP": round(float(p.last_price or 0), 2), "MTM (₹)": round(float(p.pnl or 0), 2)} for p in positions]
            st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No open positions found today.")

        orders = upstox_client.OrderApi(client).get_order_book(api_version="2.0").data or []
        if orders:
            ord_rows = [{"Time": o.order_timestamp, "Symbol": o.trading_symbol, "Side": o.transaction_type, "Type": o.order_type, "Qty": o.quantity, "Price": o.price, "Status": o.status} for o in orders]
            st.dataframe(pd.DataFrame(ord_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No orders placed today.")
    except Exception as e:
        st.error(f"Portfolio & Funds Fetch Error: {e}")

def show_bt_tab():
    st.subheader("⏪ 90-Day Strategy Backtester")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return
    universe = {**INDICES, **STOCKS}
    c1, c2, c3 = st.columns(3)
    sym = c1.selectbox("Select Asset", list(universe.keys()))
    dev_t = c2.number_input("25-MA Deviation (%)", value=-5.0, step=0.5)
    rsi_t = c3.number_input("Max RSI (14)", value=35.0, step=1.0)
    c4, c5 = st.columns(2)
    sl_p = c4.number_input("Stop-Loss (%)", value=2.5, step=0.5)
    rr = c5.number_input("Risk:Reward Ratio", value=2.0, step=0.5)
    if st.button("🚀 Run 90-Day Backtest", type="primary", use_container_width=True):
        with st.spinner("Simulating 90 days..."):
            try:
                bt_df = run_backtest(universe[sym], dev_t, rsi_t, sl_p, rr)
                if bt_df.empty:
                    st.info("No signals triggered in last 90 days.")
                else:
                    win_rate = (len(bt_df[bt_df["PnL %"] > 0]) / len(bt_df)) * 100
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Total Signals", len(bt_df))
                    m2.metric("Win Rate", f"{win_rate:.1f}%")
                    m3.metric("Net Return", f"{bt_df['PnL %'].sum():.2f}%")
                    st.dataframe(bt_df, use_container_width=True, hide_index=True)
            except Exception as e:
                st.error(f"Backtest Error: {e}")

def show_logs_tab():
    st.subheader("📜 QuantX Pro Audit & Execution Logs")
    logs = st.session_state.get("logs", [])
    if logs:
        for entry in logs:
            st.code(entry, language="text")
    else:
        st.caption("No execution logs recorded in this session yet.")
