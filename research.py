import gzip
import json
import requests
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.express as px
import streamlit as st
import upstox_client
from datetime import datetime, timedelta
from core import IST, INDICES, STOCKS, get_api_client, get_bg_state


def get_seasonality_matrix(token_key: str):
    """Calculates 5-year monthly return & win-rate seasonality using Upstox historical candles."""
    hist_api = upstox_client.HistoryApi(get_api_client())
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=365 * 5)).strftime("%Y-%m-%d")
    raw = hist_api.get_historical_candle_data1(
        instrument_key=token_key,
        interval="month",
        to_date=today_str,
        from_date=from_date,
        api_version="2.0",
    ).data.candles

    if not raw:
        return pd.DataFrame()

    df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
    df = df.iloc[::-1].reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["ts"])
    df["Month_Num"] = df["dt"].dt.month
    df["Month"] = df["dt"].dt.strftime("%b")
    df["Return %"] = ((df["close"] - df["open"]) / df["open"]) * 100

    summary = []
    for m_num in range(1, 13):
        sub = df[df["Month_Num"] == m_num]
        if not sub.empty:
            m_name = sub["Month"].iloc[0]
            avg_ret = sub["Return %"].mean()
            win_rate = (len(sub[sub["Return %"] > 0]) / len(sub)) * 100
            best_ret = sub["Return %"].max()
            worst_ret = sub["Return %"].min()
            summary.append(
                {
                    "Month": m_name,
                    "Years Sampled": len(sub),
                    "Avg Return (%)": round(avg_ret, 2),
                    "Win Rate (%)": round(win_rate, 1),
                    "Best (%)": round(best_ret, 2),
                    "Worst (%)": round(worst_ret, 2),
                    "Bias": (
                        "BULLISH 🟢"
                        if (win_rate >= 60 and avg_ret > 0)
                        else ("BEARISH 🔴" if win_rate <= 40 else "NEUTRAL ⚪")
                    ),
                }
            )
    return pd.DataFrame(summary)


def get_weekday_edge(token_key: str):
    """Calculates 1-year Mon-Fri day-of-week return & win-rate edge."""
    hist_api = upstox_client.HistoryApi(get_api_client())
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=365)).strftime("%Y-%m-%d")
    raw = hist_api.get_historical_candle_data1(
        instrument_key=token_key,
        interval="day",
        to_date=today_str,
        from_date=from_date,
        api_version="2.0",
    ).data.candles

    if not raw:
        return pd.DataFrame()

    df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
    df = df.iloc[::-1].reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["ts"])
    df["Day_Num"] = df["dt"].dt.dayofweek
    df["Day"] = df["dt"].dt.strftime("%A")
    df["Return %"] = ((df["close"] - df["open"]) / df["open"]) * 100

    rows = []
    for d_num in range(0, 5):
        sub = df[df["Day_Num"] == d_num]
        if not sub.empty:
            avg_ret = sub["Return %"].mean()
            win_rate = (len(sub[sub["Return %"] > 0]) / len(sub)) * 100
            rows.append(
                {
                    "Weekday": sub["Day"].iloc[0],
                    "Sessions": len(sub),
                    "Avg Intraday Return (%)": round(avg_ret, 2),
                    "Win Rate (%)": round(win_rate, 1),
                    "Edge": "BULLISH 🟢" if win_rate >= 55 else ("BEARISH 🔴" if win_rate <= 45 else "NEUTRAL ⚪"),
                }
            )
    return pd.DataFrame(rows)


@st.cache_data(ttl=86400)
def _load_nse_eq_master():
    try:
        fo_domain = "assets" + ".upstox.com"
        resp = requests.get(f"https://{fo_domain}/market-quote/instruments/exchange/NSE.json.gz", timeout=25)
        raw = json.loads(gzip.decompress(resp.content))
        return {
            x["trading_symbol"].upper(): x["instrument_key"]
            for x in raw
            if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ" and x.get("trading_symbol")
        }
    except Exception:
        return {}


def resolve_nse_equity_key(symbol: str):
    sym = symbol.strip().upper().replace(".NS", "")
    if sym in STOCKS:
        return STOCKS[sym]
    master = _load_nse_eq_master()
    return master.get(sym)


def compare_stocks_fundamentals(sym1: str, sym2: str):
    """Fetches & compares institutional fundamental metrics for two NSE stocks."""

    def fetch_metrics(sym):
        clean_sym = sym.strip().upper().replace(".NS", "")
        ticker = yf.Ticker(f"{clean_sym}.NS")
        info = ticker.info or {}
        pe = info.get("trailingPE")
        roe = info.get("returnOnEquity")
        roe_pct = round(roe * 100, 2) if roe else None
        de = info.get("debtToEquity")
        pm = info.get("profitMargins")
        pm_pct = round(pm * 100, 2) if pm else None
        mcap_cr = round(info.get("marketCap", 0) / 1e7, 0) if info.get("marketCap") else None

        score = 50
        if pe and 0 < pe < 35:
            score += 15
        if roe_pct and roe_pct > 15:
            score += 15
        if de is not None and de < 80:
            score += 10
        if pm_pct and pm_pct > 10:
            score += 10

        return {
            "Metric": [
                "Sector",
                "Market Cap (₹ Cr)",
                "Trailing P/E",
                "ROE (%)",
                "Debt-to-Equity",
                "Profit Margin (%)",
                "52W High (₹)",
                "52W Low (₹)",
                "Fundamental Score (/100)",
            ],
            clean_sym: [
                info.get("sector", "N/A"),
                f"₹{mcap_cr:,.0f}" if mcap_cr else "N/A",
                round(pe, 2) if pe else "N/A",
                f"{roe_pct}%" if roe_pct is not None else "N/A",
                round(de, 2) if de is not None else "N/A",
                f"{pm_pct}%" if pm_pct is not None else "N/A",
                info.get("fiftyTwoWeekHigh", "N/A"),
                info.get("fiftyTwoWeekLow", "N/A"),
                f"{score}/100",
            ],
        }

    s1 = sym1.strip().upper().replace(".NS", "")
    s2 = sym2.strip().upper().replace(".NS", "")
    d1 = fetch_metrics(s1)
    d2 = fetch_metrics(s2)
    comp_df = pd.DataFrame(
        {
            "Metric": d1["Metric"],
            s1: d1[s1],
            s2: d2[s2],
        }
    )
    return comp_df


def render_research():
    r_tab1, r_tab2, r_tab3 = st.tabs(
        [
            "📅 5-Year Seasonality & Weekday Edge",
            "⚖️ Institutional Fundamental Comparison",
            "➕ Custom Algo Watchlist Bridge",
        ]
    )

    with r_tab1:
        universe = {**INDICES, **STOCKS}
        c1, c2 = st.columns([2, 1])
        with c1:
            sel_sym = st.selectbox("Select Index or Stock", list(universe.keys()), key="res_seas_sym")
        with c2:
            st.markdown("<div style='padding-top:28px;'></div>", unsafe_allow_html=True)
            run_seas = st.button("📊 Analyze Seasonality & Weekday Edge", use_container_width=True, type="primary")

        if run_seas:
            if not st.session_state.get("tok"):
                st.warning("Connect your Upstox Daily Access Token first to fetch 5-year historical candles.")
            else:
                try:
                    sdf = get_seasonality_matrix(universe[sel_sym])
                    wdf = get_weekday_edge(universe[sel_sym])
                    if not sdf.empty:
                        fig = px.bar(
                            sdf,
                            x="Month",
                            y="Avg Return (%)",
                            color="Avg Return (%)",
                            color_continuous_scale=["#FF4D4D", "#262133", "#00C076"],
                            color_continuous_midpoint=0,
                            title=f"{sel_sym} — 5-Year Monthly Seasonality Average Return (%)",
                        )
                        fig.update_layout(
                            height=320,
                            margin=dict(l=10, r=10, t=36, b=10),
                            paper_bgcolor="#121016",
                            plot_bgcolor="#17141F",
                            font=dict(color="#E5E7EB"),
                        )
                        st.plotly_chart(fig, use_container_width=True)
                        st.dataframe(sdf, use_container_width=True, hide_index=True)

                    if not wdf.empty:
                        st.markdown("**Weekly (Mon–Fri) Day-of-Week Edge (Last 1 Year)**")
                        st.dataframe(wdf, use_container_width=True, hide_index=True)
                except Exception as e:
                    st.error(f"Seasonality Error: {e}")

    with r_tab2:
        col1, col2, col3 = st.columns([1.5, 1.5, 1])
        with col1:
            s1 = st.text_input("Stock 1 (NSE Symbol)", value="RELIANCE", key="fund_s1")
        with col2:
            s2 = st.text_input("Stock 2 (NSE Symbol)", value="TCS", key="fund_s2")
        with col3:
            st.markdown("<div style='padding-top:28px;'></div>", unsafe_allow_html=True)
            run_comp = st.button("🔍 Compare Fundamentals", use_container_width=True)

        if run_comp and s1 and s2:
            try:
                cdf = compare_stocks_fundamentals(s1, s2)
                st.dataframe(cdf, use_container_width=True, hide_index=True)
            except Exception as e:
                st.error(f"Fundamental Comparison Error: {e}")

    with r_tab3:
        st.caption("Resolve any NSE Equity symbol and push it straight into the 24/7 Algo Scanner universe.")
