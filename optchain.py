import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import upstox_client
from datetime import datetime
from core import cached_fo, get_api_client, INDICES, get_opt
from market_multi import execute_multi_segment_proxy_order


def get_fo_underlyings():
    """Returns sorted dictionary of NIFTY, BANKNIFTY, SENSEX, BANKEX + all NSE/BSE/MCX Option underlyings."""
    mapping = dict(INDICES)
    try:
        fo_data = cached_fo() or []
        for item in fo_data:
            if item.get("instrument_type") not in ("CE", "PE"):
                continue
            sym = item.get("underlying_symbol") or item.get("name")
            ukey = item.get("underlying_key")
            if sym and ukey and sym not in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX"):
                mapping[sym] = ukey
    except Exception:
        pass
    return dict(sorted(mapping.items()))


def get_all_expiries(underlying_key: str):
    fo_data = cached_fo() or []
    expiries = sorted(
        list(
            {
                datetime.fromtimestamp(x["expiry"] / 1000.0).strftime("%Y-%m-%d")
                for x in fo_data
                if x.get("underlying_key") == underlying_key
                and x.get("instrument_type") in ("CE", "PE")
                and x.get("expiry")
            }
        )
    )
    return expiries


def get_nearest_expiry(underlying_key: str):
    expiries = get_all_expiries(underlying_key)
    return expiries[0] if expiries else None


def get_option_chain_data(underlying_key: str, expiry_date: str = None):
    if not expiry_date:
        expiry_date = get_nearest_expiry(underlying_key)
    if not expiry_date:
        return None, {}

    opt_api = upstox_client.OptionsApi(get_api_client())
    resp = opt_api.get_put_call_option_chain(
        instrument_key=underlying_key,
        expiry_date=expiry_date,
    )
    chain = resp.data or []
    if not chain:
        return None, {}

    rows = []
    spot_price = 0.0
    for item in chain:
        spot_price = float(item.underlying_spot_price or spot_price)
        ce = item.call_options
        pe = item.put_options
        rows.append(
            {
                "CE_OI": int(ce.market_data.oi) if (ce and ce.market_data and ce.market_data.oi) else 0,
                "CE_Vol": int(ce.market_data.volume) if (ce and ce.market_data and ce.market_data.volume) else 0,
                "CE_IV": round(float(ce.option_greeks.iv), 2) if (ce and ce.option_greeks and ce.option_greeks.iv) else 0.0,
                "CE_LTP": round(float(ce.market_data.ltp), 2) if (ce and ce.market_data and ce.market_data.ltp) else 0.0,
                "Strike": float(item.strike_price),
                "PE_LTP": round(float(pe.market_data.ltp), 2) if (pe and pe.market_data and pe.market_data.ltp) else 0.0,
                "PE_IV": round(float(pe.option_greeks.iv), 2) if (pe and pe.option_greeks and pe.option_greeks.iv) else 0.0,
                "PE_Vol": int(pe.market_data.volume) if (pe and pe.market_data and pe.market_data.volume) else 0,
                "PE_OI": int(pe.market_data.oi) if (pe and pe.market_data and pe.market_data.oi) else 0,
            }
        )

    df = pd.DataFrame(rows).sort_values("Strike").reset_index(drop=True)
    tot_ce_oi = df["CE_OI"].sum()
    tot_pe_oi = df["PE_OI"].sum()
    pcr = round(tot_pe_oi / tot_ce_oi, 2) if tot_ce_oi > 0 else 1.0

    resistance = df.loc[df["CE_OI"].idxmax(), "Strike"] if tot_ce_oi > 0 else 0
    support = df.loc[df["PE_OI"].idxmax(), "Strike"] if tot_pe_oi > 0 else 0

    strikes = df["Strike"].tolist()
    min_pain = float("inf")
    max_pain_strike = strikes[0]
    for s in strikes:
        ce_loss = ((s - df["Strike"]).clip(lower=0) * df["CE_OI"]).sum()
        pe_loss = ((df["Strike"] - s).clip(lower=0) * df["PE_OI"]).sum()
        total_pain = ce_loss + pe_loss
        if total_pain < min_pain:
            min_pain = total_pain
            max_pain_strike = s

    metrics = {
        "spot": spot_price,
        "expiry": expiry_date,
        "pcr": pcr,
        "support": support,
        "resistance": resistance,
        "max_pain": max_pain_strike,
    }
    return df, metrics


def render_option_chain(access_token: str = ""):
    if not access_token:
        st.warning("Connect your Upstox Daily Access Token in '🔑 Token & Alerts' to stream live Option Chain Greeks & OI.")
        return

    underlyings = get_fo_underlyings()
    keys = list(underlyings.keys())
    default_idx = keys.index("NIFTY 50") if "NIFTY 50" in keys else 0

    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        selected_sym = st.selectbox("Select Underlying (Indices & 180+ F&O)", keys, index=default_idx, key="oc_sym")
        ukey = underlyings[selected_sym]
    with c2:
        expiries = get_all_expiries(ukey)
        selected_exp = st.selectbox("Expiry Date", expiries if expiries else ["N/A"], key="oc_exp")
    with c3:
        strike_span = st.selectbox("Strikes Around ATM", [10, 16, 24, 50], index=1, key="oc_span")

    if not expiries:
        st.info("No active option expiries found for this underlying.")
        return

    try:
        df, metrics = get_option_chain_data(ukey, selected_exp)
    except Exception as e:
        st.error(f"Option Chain API Error: {e}")
        return

    if df is None or df.empty:
        st.info("No option chain rows returned from Upstox right now.")
        return

    spot = metrics.get("spot", 0.0)
    pcr = metrics.get("pcr", 1.0)
    pcr_bias = "Bullish Support" if pcr >= 1.1 else ("Bearish Resistance" if pcr <= 0.8 else "Neutral Range")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Spot LTP", f"₹{spot:,.2f}", selected_exp)
    m2.metric("Put-Call Ratio (PCR)", f"{pcr:.2f}", pcr_bias)
    m3.metric("Major Support (PE OI)", f"{metrics.get('support', 0):,.0f}", "Max Put Writing")
    m4.metric("Major Resistance (CE OI)", f"{metrics.get('resistance', 0):,.0f}", "Max Call Writing")
    m5.metric("Max Pain Strike", f"{metrics.get('max_pain', 0):,.0f}", "Expiry Magnet")

    # Filter around ATM
    atm_idx = (df["Strike"] - spot).abs().idxmin()
    half = strike_span // 2
    low_i = max(0, atm_idx - half)
    high_i = min(len(df), atm_idx + half + 1)
    view_df = df.iloc[low_i:high_i].copy()

    # OI Bar Chart (Upstox Pro Style)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=view_df["Strike"].astype(str),
            y=view_df["CE_OI"],
            name="Call OI (Resistance)",
            marker_color="#FF4D4D",
        )
    )
    fig.add_trace(
        go.Bar(
            x=view_df["Strike"].astype(str),
            y=view_df["PE_OI"],
            name="Put OI (Support)",
            marker_color="#00C076",
        )
    )
    fig.update_layout(
        title=f"{selected_sym} Open Interest Distribution ({selected_exp})",
        barmode="group",
        height=320,
        margin=dict(l=10, r=10, t=36, b=10),
        paper_bgcolor="#121016",
        plot_bgcolor="#17141F",
        font=dict(color="#E5E7EB", size=11),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(gridcolor="#262133")
    fig.update_yaxes(gridcolor="#262133")
    st.plotly_chart(fig, use_container_width=True)

    # Styled Option Chain Table
    def _highlight_atm(row):
        if abs(row["Strike"] - spot) == (view_df["Strike"] - spot).abs().min():
            return ["background-color: #2A2140; font-weight: bold; color: #FFFFFF"] * len(row)
        return [""] * len(row)

    st.dataframe(
        view_df.style.apply(_highlight_atm, axis=1),
        use_container_width=True,
        hide_index=True,
        height=420,
    )

    # Quick ATM Option Execution via Static IP Proxy
    st.markdown('<div class="upx-card">', unsafe_allow_html=True)
    st.markdown("**⚡ One-Click ATM Option Order (Routed via Static IP Proxy)**")
    live_mode = st.session_state.get("live_trading_mode", False)
    o1, o2, o3 = st.columns([1, 1, 2])
    with o1:
        lots = st.number_input("Lots", min_value=1, max_value=50, value=1, step=1, key="oc_lots")
    with o2:
        if st.button("🟢 BUY ATM CE", use_container_width=True):
            opt = get_opt(selected_sym, spot, "CE")
            if opt:
                qty = int(opt.get("lot_size", 1)) * int(lots)
                if not live_mode:
                    st.info(f"[PAPER] BUY {qty} {opt['trading_symbol']}")
                else:
                    res = execute_multi_segment_proxy_order(opt["instrument_key"], opt["trading_symbol"], qty, "BUY")
                    st.success(res["message"]) if res["status"] == "success" else st.error(res["message"])
    with o3:
        if st.button("🔴 BUY ATM PE", use_container_width=True):
            opt = get_opt(selected_sym, spot, "PE")
            if opt:
                qty = int(opt.get("lot_size", 1)) * int(lots)
                if not live_mode:
                    st.info(f"[PAPER] BUY {qty} {opt['trading_symbol']}")
                else:
                    res = execute_multi_segment_proxy_order(opt["instrument_key"], opt["trading_symbol"], qty, "BUY")
                    st.success(res["message"]) if res["status"] == "success" else st.error(res["message"])
    st.markdown("</div>", unsafe_allow_html=True)
