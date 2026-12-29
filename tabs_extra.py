import streamlit as st
import pandas as pd
import numpy as np
import core, scanner, optchain

def render_extra_tabs(t_oc, t2, t3, t5, mode, s_dev, r_low, sl_pct, tgt_pct):
    with t_oc:
        st.subheader("⛓️ Live Option Chain (All Indices & F&O Stocks)")
        try:
            fo_syms = optchain.get_fo_underlyings()
        except Exception:
            fo_syms = ["NIFTY", "BANKNIFTY"]
        oc_sym = st.selectbox("Select Index or F&O Stock (Type to Search)", fo_syms)
        if st.button("Refresh Option Chain") or st.session_state.tok:
            if not st.session_state.tok:
                st.warning("Pehle Access Token daalein.")
            else:
                try:
                    oc = optchain.get_option_chain_data(st.session_state.tok, oc_sym, 8)
                    if oc:
                        st.caption(f"Symbol: {oc_sym} | Expiry: {oc['expiry']} | Spot: {oc['spot']:.2f} | ATM: {oc['atm']}")
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Live PCR", f"{oc['pcr']}", "Bullish" if oc['pcr'] > 1.05 else ("Bearish" if oc['pcr'] < 0.95 else "Neutral"))
                        m2.metric("Support (Put OI)", f"{oc['support']}")
                        m3.metric("Resistance (Call OI)", f"{oc['resistance']}")
                        m4.metric("Max Pain", f"{oc['max_pain']}")
                        st.dataframe(oc["df"], use_container_width=True, hide_index=True)
                    else:
                        st.warning("Option chain data nahi mila.")
                except Exception as oce:
                    st.error(f"Option Chain Error: {oce}")

    with t2:
        st.subheader("Live Upstox Account, MTM & Kill-Switch")
        max_loss = st.number_input("Daily Max Loss Kill-Switch (Rs)", min_value=500, value=3000, step=500)
        if st.session_state.tok:
            try:
                _, _, o_api, p_api, u_api = core.get_clients(st.session_state.tok)
                avail = float(u_api.get_user_fund_margin("2.0").data["equity"].available_margin)
                pos = p_api.get_positions("2.0").data or []
                pnl = sum(float(p.pnl) for p in pos)
                m1, m2, m3 = st.columns(3)
                m1.metric("Available Margin", f"Rs.{avail:,.2f}")
                m2.metric("Live MTM P&L", f"Rs.{pnl:,.2f}")
                m3.metric("Open Positions", sum(1 for p in pos if p.quantity != 0))
                if pnl <= -abs(max_loss) and mode == "Live Trading (Real Money)":
                    st.session_state.kill_triggered = True
                    st.session_state.bot_running = False
                    core.emergency_exit_all(o_api, p_api)
                    st.error(f"DAILY MAX LOSS (Rs.{max_loss}) HIT! Bot locked.")
                if st.button("PANIC EXIT ALL POSITIONS", type="primary"):
                    c = core.emergency_exit_all(o_api, p_api)
                    st.session_state.bot_running = False
                    st.warning(f"Emergency Exit complete! {c} positions closed.")
                if pos:
                    st.dataframe([{"Symbol": p.trading_symbol, "Product": p.product, "Qty": p.quantity, "Avg": p.average_price, "LTP": p.last_price, "P&L": p.pnl} for p in pos], use_container_width=True)
                else:
                    st.caption("Aaj koi open/closed position nahi hai.")
            except Exception as pe:
                st.error(f"Portfolio Error: {pe}")

    with t3:
        st.subheader("90-Day Strategy Backtester")
        bt_sym = st.selectbox("Select Stock", list(core.STOCKS.keys()))
        if st.button("Run Backtest") and st.session_state.tok:
            try:
                tr_l = scanner.run_backtest(core.STOCKS[bt_sym], s_dev, r_low, sl_pct, tgt_pct)
                if tr_l:
                    st.metric("Win Rate", f"{(sum(1 for x in tr_l if x > 0) / len(tr_l)) * 100:.1f}%", f"Net Return: {sum(tr_l):.2f}%")
                    st.line_chart(pd.Series(np.cumsum(tr_l), name="Cumulative Return (%)"))
                else:
                    st.info("Is trigger par pichle 90 din mein koi signal nahi bana.")
            except Exception as be:
                st.error(f"Backtest Error: {be}")

    with t5:
        st.subheader("Complete Audit Logs")
        if st.session_state.logs:
            for lg in st.session_state.logs:
                st.write(lg)
        else:
            st.caption("Abhi tak koi trade execute nahi hua hai.")
