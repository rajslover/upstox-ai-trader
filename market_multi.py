import datetime
import pytz
import requests
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st

IST = pytz.timezone("Asia/Kolkata")

SEGMENT_UNIVERSE = {
    "Equity (NSE/BSE)": {
        "RELIANCE": {"upstox": "NSE_EQ|INE002A01018", "yf": "RELIANCE.NS", "lot": 1},
        "TCS": {"upstox": "NSE_EQ|INE467B01029", "yf": "TCS.NS", "lot": 1},
        "HDFCBANK": {"upstox": "NSE_EQ|INE040A01034", "yf": "HDFCBANK.NS", "lot": 1},
        "ICICIBANK": {"upstox": "NSE_EQ|INE090A01021", "yf": "ICICIBANK.NS", "lot": 1},
        "INFY": {"upstox": "NSE_EQ|INE009A01021", "yf": "INFY.NS", "lot": 1},
        "SBIN": {"upstox": "NSE_EQ|INE062A01020", "yf": "SBIN.NS", "lot": 1},
        "BHARTIARTL": {"upstox": "NSE_EQ|INE397D01024", "yf": "BHARTIARTL.NS", "lot": 1},
        "ITC": {"upstox": "NSE_EQ|INE154A01025", "yf": "ITC.NS", "lot": 1},
        "POWERGRID": {"upstox": "NSE_EQ|INE752E01010", "yf": "POWERGRID.NS", "lot": 1},
        "M&MFIN": {"upstox": "NSE_EQ|INE774D01024", "yf": "M&MFIN.NS", "lot": 1},
        "BPCL": {"upstox": "NSE_EQ|INE029A01011", "yf": "BPCL.NS", "lot": 1},
        "CANBK": {"upstox": "NSE_EQ|INE476A01022", "yf": "CANBK.NS", "lot": 1},
        "COALINDIA": {"upstox": "NSE_EQ|INE522F01014", "yf": "COALINDIA.NS", "lot": 1},
        "YESBANK": {"upstox": "NSE_EQ|INE528G01035", "yf": "YESBANK.NS", "lot": 1},
        "VEDL": {"upstox": "NSE_EQ|INE205A01025", "yf": "VEDL.NS", "lot": 1},
        "GMRAIRPORT": {"upstox": "NSE_EQ|INE776C01039", "yf": "GMRAIRPORT.NS", "lot": 1}
    },
    "Indices & Futures (F&O)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANK NIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "FIN NIFTY": {"upstox": "NSE_INDEX|Nifty Fin Service", "yf": "NIFTY_FIN_SERVICE.NS", "lot": 65},
        "MIDCAP NIFTY": {"upstox": "NSE_INDEX|NIFTY MID SELECT", "yf": "NIFTY_MID_SELECT.NS", "lot": 120},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
        "BANKEX": {"upstox": "BSE_INDEX|BANKEX", "yf": "^BSESN", "lot": 30}
    },
    "Options (CE / PE)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANK NIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
        "FIN NIFTY": {"upstox": "NSE_INDEX|Nifty Fin Service", "yf": "NIFTY_FIN_SERVICE.NS", "lot": 65},
        "RELIANCE": {"upstox": "NSE_EQ|INE002A01018", "yf": "RELIANCE.NS", "lot": 250},
        "HDFCBANK": {"upstox": "NSE_EQ|INE040A01034", "yf": "HDFCBANK.NS", "lot": 550}
    },
    "MCX Commodities": {
        "GOLD (MCX)": {"upstox": "MCX_FO|GOLD", "yf": "GC=F", "lot": 100},
        "SILVER (MCX)": {"upstox": "MCX_FO|SILVER", "yf": "SI=F", "lot": 30},
        "CRUDE OIL (MCX)": {"upstox": "MCX_FO|CRUDEOIL", "yf": "CL=F", "lot": 100},
        "NATURAL GAS (MCX)": {"upstox": "MCX_FO|NATURALGAS", "yf": "NG=F", "lot": 1250},
        "COPPER (MCX)": {"upstox": "MCX_FO|COPPER", "yf": "HG=F", "lot": 2500}
    },
    "Forex / Currency (CDS)": {
        "USD/INR": {"upstox": "NSE_CD|USDINR", "yf": "INR=X", "lot": 1000},
        "EUR/INR": {"upstox": "NSE_CD|EURINR", "yf": "EURINR=X", "lot": 1000},
        "GBP/INR": {"upstox": "NSE_CD|GBPINR", "yf": "GBPINR=X", "lot": 1000},
        "JPY/INR": {"upstox": "NSE_CD|JPYINR", "yf": "JPYINR=X", "lot": 1000},
        "EUR/USD (Global Spot)": {"upstox": "NSE_CD|EURUSD", "yf": "EURUSD=X", "lot": 1000}
    }
}

SECTOR_HEATMAP_TILES = [
    ("NIFTY OIL & GAS", "^CNXENERGY"),
    ("NIFTY IT", "^CNXIT"),
    ("NIFTY PSU BANK", "^CNXPSUBANK"),
    ("NIFTY PHARMA", "^CNXPHARMA"),
    ("NIFTY BANK", "^NSEBANK"),
    ("NIFTY 50", "^NSEI"),
    ("NIFTY AUTO", "^CNXAUTO"),
    ("NIFTY PVT BANK", "NIFTY_PVT_BANK.NS"),
    ("NIFTY ENERGY", "^CNXENERGY"),
    ("NIFTY FIN SERVICE", "NIFTY_FIN_SERVICE.NS"),
    ("NIFTY FMCG", "^CNXFMCG"),
    ("INDIA VIX", "^INDIAVIX")
]


def _get_headers(access_token: str) -> dict:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {access_token}"
    }


def fetch_upstox_profile_and_funds(access_token: str) -> dict:
    if not access_token:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}
    try:
        headers = _get_headers(access_token)
        funds_resp = requests.get(
            "https://upstox.com",
            headers=headers,
            timeout=6
        )
        prof_resp = requests.get(
            "https://upstox.com",
            headers=headers,
            timeout=6
        )
        avail, used = 0.0, 0.0
        if funds_resp.status_code == 200:
            eq = funds_resp.json().get("data", {}).get("equity", {})
            avail = float(eq.get("available_margin", 0.0))
            used = float(eq.get("used_margin", 0.0))
        uname, uid = "TRADER", "UPSTOX"
        if prof_resp.status_code == 200:
            pdata = prof_resp.json().get("data", {})
            uname = pdata.get("user_name", "TRADER")
            uid = pdata.get("user_id", "UPSTOX")
        return {
            "connected": funds_resp.status_code == 200,
            "available_margin": avail,
            "used_margin": used,
            "user_name": uname,
            "user_id": uid
        }
    except Exception:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}


def fetch_upstox_orders_positions_holdings(access_token: str) -> dict:
    result = {"orders": [], "positions": [], "holdings": []}
    if not access_token:
        return result
    headers = _get_headers(access_token)
    endpoints = {
        "orders": "https://upstox.com",
        "positions": "https://upstox.com",
        "holdings": "https://upstox.com"
    }
    for key, url in endpoints.items():
        try:
            r = requests.get(url, headers=headers, timeout=6)
            if r.status_code == 200:
                result[key] = r.json().get("data", []) or []
        except Exception:
            result[key] = []
    return result


@st.cache_data(ttl=45)
def fetch_ohlcv_with_indicators(yf_symbol: str, period: str = "5d", interval: str = "15m") -> pd.DataFrame:
    try:
        df = yf.download(yf_symbol, period=period, interval=interval, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        df = df.reset_index()
        time_col = "Datetime" if "Datetime" in df.columns else "Date"
        df.rename(columns={time_col: "Timestamp"}, inplace=True)

        close = df["Close"].astype(float)
        df["EMA_9"] = close.ewm(span=9, adjust=False).mean()
        df["EMA_21"] = close.ewm(span=21, adjust=False).mean()
        df["EMA_200"] = close.ewm(span=200, adjust=False).mean()

        sma20 = close.rolling(window=20).mean()
        std20 = close.rolling(window=20).std()
        df["BB_UPPER"] = sma20 + (2 * std20)
        df["BB_LOWER"] = sma20 - (2 * std20)

        delta = close.diff()
        gain = delta.clip(lower=0).rolling(window=14).mean()
        loss = (-delta.clip(upper=0)).rolling(window=14).mean()
        rs = gain / loss.replace(0, np.nan)
        df["RSI_14"] = 100 - (100 / (1 + rs))

        gain2 = delta.clip(lower=0).rolling(window=2).mean()
        loss2 = (-delta.clip(upper=0)).rolling(window=2).mean()
        rs2 = gain2 / loss2.replace(0, np.nan)
        df["RSI_2"] = 100 - (100 / (1 + rs2))

        high_low = df["High"] - df["Low"]
        high_close = (df["High"] - close.shift()).abs()
        low_close = (df["Low"] - close.shift()).abs()
        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df["ATR_14"] = tr.rolling(window=14).mean()

        return df.dropna(subset=["Close"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def compute_ai_prediction(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 25:
        return {
            "direction": "NEUTRAL",
            "confidence": 50.0,
            "target_price": 0.0,
            "stop_loss": 0.0,
            "expected_move_pct": 0.0,
            "regime": "INSUFFICIENT DATA",
            "factors": ["Waiting for sufficient intraday bars"]
        }

    last = df.iloc[-1]
    prev = df.iloc[-2]
    price = float(last["Close"])
    ema9 = float(last["EMA_9"])
    ema21 = float(last["EMA_21"])
    ema200 = float(last["EMA_200"])
    rsi14 = float(last["RSI_14"]) if pd.notna(last["RSI_14"]) else 50.0
    rsi2 = float(last["RSI_2"]) if pd.notna(last["RSI_2"]) else 50.0
    atr = float(last["ATR_14"]) if pd.notna(last["ATR_14"]) else price * 0.005

    score = 0.0
    factors = []

    if price > ema200:
        score += 22
        factors.append("Macro Trend Bullish: Price trading above 200-EMA")
    else:
        score -= 22
        factors.append("Macro Trend Bearish: Price trading below 200-EMA")

    if ema9 > ema21:
        score += 20
        factors.append("Short-Term Momentum: EMA-9 crossed above EMA-21")
    else:
        score -= 20
        factors.append("Short-Term Weakness: EMA-9 below EMA-21")

    if rsi2 <= 15 and price > ema200:
        score += 25
        factors.append(f"Institutional Triple-Lock Pullback: RSI-2 oversold ({rsi2:.1f}) in uptrend")
    elif rsi2 >= 85 and price < ema200:
        score -= 25
        factors.append(f"Overbought Bounce Exhaustion: RSI-2 at {rsi2:.1f} in downtrend")
    elif 55 <= rsi14 <= 72:
        score += 15
        factors.append(f"Healthy Momentum Zone: RSI-14 at {rsi14:.1f}")
    elif rsi14 > 75:
