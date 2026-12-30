import pandas as pd
import numpy as np
import yfinance as yf
import upstox_client
from datetime import datetime, timedelta
from core import IST, TODAY, get_api_client

def get_seasonality_matrix(token_key: str):
    """Calculates 5-year monthly return & win-rate seasonality using Upstox historical candles."""
    hist_api = upstox_client.HistoryApi(get_api_client())
    from_date = (datetime.now(IST) - timedelta(days=365 * 5)).strftime("%Y-%m-%d")
    raw = hist_api.get_historical_candle_data1(
        instrument_key=token_key, interval="month",
        to_date=TODAY, from_date=from_date, api_version="2.0"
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
            summary.append({
                "Month": m_name,
                "Years Sampled": len(sub),
                "Avg Return (%)": round(avg_ret, 2),
                "Win Rate (%)": round(win_rate, 1),
                "Best (%)": round(best_ret, 2),
                "Worst (%)": round(worst_ret, 2),
                "Bias": "BULLISH 🟢" if (win_rate >= 60 and avg_ret > 0) else ("BEARISH 🔴" if win_rate <= 40 else "NEUTRAL ⚪")
            })
    return pd.DataFrame(summary)

def compare_stocks_fundamentals(sym1: str, sym2: str):
    """Fetches & compares institutional fundamental metrics for two NSE stocks."""
    def fetch_metrics(sym):
        ticker = yf.Ticker(f"{sym}.NS")
        info = ticker.info or {}
        pe = info.get("trailingPE")
        roe = info.get("returnOnEquity")
        roe_pct = round(roe * 100, 2) if roe else None
        de = info.get("debtToEquity")
        pm = info.get("profitMargins")
        pm_pct = round(pm * 100, 2) if pm else None
        mcap_cr = round(info.get("marketCap", 0) / 1e7, 0) if info.get("marketCap") else None

        # Simple Fundamental Quality Score (out of 100)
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
                "Sector", "Market Cap (₹ Cr)", "Trailing P/E",
                "ROE (%)", "Debt-to-Equity", "Profit Margin (%)",
                "52W High (₹)", "52W Low (₹)", "Fundamental Score (/100)"
            ],
            sym: [
                info.get("sector", "N/A"),
                f"₹{mcap_cr:,.0f}" if mcap_cr else "N/A",
                round(pe, 2) if pe else "N/A",
                f"{roe_pct}%" if roe_pct is not None else "N/A",
                round(de, 2) if de is not None else "N/A",
                f"{pm_pct}%" if pm_pct is not None else "N/A",
                info.get("fiftyTwoWeekHigh", "N/A"),
                info.get("fiftyTwoWeekLow", "N/A"),
                f"{score}/100"
            ]
        }

    d1 = fetch_metrics(sym1)
    d2 = fetch_metrics(sym2)
    comp_df = pd.DataFrame({
        "Metric": d1["Metric"],
        sym1: d1[sym1],
        sym2: d2[sym2]
    })
    return comp_df

