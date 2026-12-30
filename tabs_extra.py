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
        s_sym = st.selectbox("Select Index or Stock for 5-Year Seasonality", list(universe.keys()), key="seas_sym")
        if st.button("📊 Analyze Monthly Seasonality", type="primary"):
            with st.spinner("Analyzing 5 years of monthly price action..."):
                try:
                    seas_df = get_seasonality_matrix(universe[s_sym])
                    if seas_df.empty:
                        st.info("Insufficient monthly historical data.")
                    else:
                        st.dataframe(seas_df, use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Seasonality Error: {e}")

    with r_tab2:
        c1, c2 = st.columns(2)
        st1 = c1.selectbox("Stock A", list(STOCKS.keys()), index=0)
        st2 = c2.selectbox("Stock B", list(STOCKS.keys()), index=1)
        if st.button("🔍 Compare Fundamentals", type="primary"):
            with st.spinner(f"Fetching institutional fundamentals for {st1} vs {st2}..."):
                try:
                    cdf = compare_stocks_fundamentals(st1, st2)
                    st.dataframe(cdf, use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Fundamental Fetch Error: {e}")

def show_oc_tab():
    st.subheader("📊 Live F&O Option Chain & OI Analytics")
    if not st.session_state.get("tok"):
        st.warning("Please configure your Upstox Access Token first.")
        return

    underlyings = get_fo_underlyings()
    selected = st.selectbox("Select Index or F&O Stock (180+ Supported)", list(underlyings.keys()))
    ukey = underlyings[selected]

    if st.button("🔄 Refresh Option Chain", use_container_width=True):
        st.rerun()

    try:
        df, meta = get_option_chain_data(ukey)
        if df is None or df.empty:
            st.info("No Option Chain data returned for this symbol.")
            return

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Spot Price", f"₹{meta['spot']}")
        c2.metric("PCR (OI)", f"{meta['pcr']}")
        c3.metric("Support (Put OI)", f"₹{meta['support']}")
        c4.metric("Resistance (Call OI)", f"₹{meta['resistance']}")
        c5.metric("Max Pain", f"₹{meta['max_pain']}")
        st.caption(f"Nearest Expiry: **{meta['expiry']}**")

        spot = meta["spot"]
        df["dist"] = (df["Strike"] - spot).abs()
        near_df = df.nsmallest(24, "dist").sort_values("Strike").drop(columns=["dist"])
        st.dataframe(near_df, use_container_width=True, hide_index=True)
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

        # 1. Live Capital & Margin Balance
        f_res = requests.get(f"https://{api_host}/v2/user/get-funds-and-margin", headers=hdrs, timeout=10).json()
        eq_funds = f_res.get("data", {}).get("equity", {})
        avail_margin = float(eq_funds.get("available_margin", 0.0) or 0.0)
        used_margin = float(eq_funds.get("used_margin", 0.0) or 0.0)
        payin = float(eq_funds.get("payin_amount", 0.0) or 0.0)

        f1, f2, f3 = st.columns(3)
        f1.metric("💰 Available Capital", f"₹{avail_margin:,.2f}")
        f2.metric("🔒 Used Margin", f"₹{used_margin:,.2f}")
        f3.metric("📥 Today's Pay-in", f"₹{payin:,.2f}")

        st.divider()
        st.error("⚠️ Emergency Risk Control")
        if st.button("🚨 KILL-SWITCH: CANCEL ALL ORDERS & SQUARE OFF POSITIONS", type="primary", use_container_width=True):
            with st.spinner("Executing Emergency Exit..."):
                res = emergency_exit_all()
                for line in res:
                    st.warning(line)

        st.divider()

        # 2. Demat Long-Term Holdings
        st.subheader("🏦 Demat Holdings (Delivery Portfolio)")
        h_res = requests.get(f"https://{api_host}/v2/portfolio/long-term-holdings", headers=hdrs, timeout=10).json()
        holdings = h_res.get("data") or []
        if holdings:
            hold_rows = []
            tot_inv = 0.0
            tot_val = 0.0
            for h in holdings:
                qty = int(h.get("quantity", 0) or 0)
                avg_p = float(h.get("average_price", 0.0) or 0.0)
                ltp = float(h.get("last_price", 0.0) or 0.0)
                pnl = float(h.get("pnl", 0.0) or 0.0)
                inv_v = qty * avg_p
                cur_v = qty * ltp
                tot_inv += inv_v
                tot_val += cur_v
                hold_rows.append({
                    "Symbol": h.get("tradingsymbol") or h.get("trading_symbol", ""),
                    "Qty": qty,
                    "Avg Price (₹)": round(avg_p, 2),
                    "LTP (₹)": round(ltp, 2),
                    "Invested (₹)": round(inv_v, 2),
                    "Current Val (₹)": round(cur_v, 2),
                    "P&L (₹)": round(pnl, 2),
                })
            hm1, hm2, hm3 = st.columns(3)
            hm1.metric("Total Invested", f"₹{tot_inv:,.2f}")
            hm2.metric("Current Value", f"₹{tot_val:,.2f}")
            hm3.metric("Holdings P&L", f"₹{(tot_val - tot_inv):,.2f}")
            st.dataframe(pd.DataFrame(hold_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No Demat holdings found in your Upstox account.")

        st.divider()

        # 3. Today's Intraday / F&O Positions
        st.subheader("📈 Today's Open Positions")
        client = get_api_client()
        port_api = upstox_client.PortfolioApi(client)
        order_api = upstox_client.OrderApi(client)

        positions = port_api.get_positions(api_version="2.0").data or []
        if positions:
            pos_rows = []
            total_mtm = 0.0
            for p in positions:
                pnl = float(p.pnl or 0.0)
                total_mtm += pnl
                pos_rows.append({
                    "Symbol": p.trading_symbol,
                    "Product": p.product,
                    "Net Qty": p.quantity,
                    "Avg Price": round(float(p.average_price or 0), 2),
                    "LTP": round(float(p.last_price or 0), 2),
                    "MTM P&L (₹)": round(pnl, 2),
                })
            st.metric("Total Intraday / Positional MTM", f"₹{total_mtm:,.2f}")
            st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No open positions found today.")

        # 4. Today's Order Book
        st.subheader("📋 Today's Order Book")
        orders = order_api.get_order_book(api_version="2.0").data or []
        if orders:
            ord_rows = [{
                "Time": o.order_timestamp,
                "Symbol": o.trading_symbol,
                "Side": o.transaction_type,
                "Type": o.order_type,
                "Qty": o.quantity,
                "Price": o.price,
                "Trigger": o.trigger_price,
                "Status": o.status
            } for o in orders]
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
        with st.spinner("Simulating 90 days of historical candles..."):
            try:
                bt_df = run_backtest(universe[sym], dev_t, rsi_t, sl_p, rr)
                if bt_df.empty:
                    st.info("No historical signals triggered with these thresholds in the last 90 days.")
                else:
                    wins = len(bt_df[bt_df["PnL %"] > 0])
                    win_rate = (wins / len(bt_df)) * 100
                    net_ret = bt_df["PnL %"].sum()
                    max_dd = bt_df["PnL %"].cumsum().min()
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Total Signals", len(bt_df))
                    m2.metric("Win Rate", f"{win_rate:.1f}%")
                    m3.metric("Cumulative Return", f"{net_ret:.2f}%")
                    m4.metric("Max Drawdown", f"{min(0.0, max_dd):.2f}%")
                    st.dataframe(bt_df, use_container_width=True, hide_index=True)
            except Exception as e:
