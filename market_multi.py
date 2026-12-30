import pytz
import requests
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st
from datetime import datetime

from core import (
    PROXIES,
    MCX_COMMODITIES,
    FOREX_PAIRS,
    _active_token,
    _upstox_headers,
    _send_proxy_order,
    get_opt,
    get_nearest_future,
    send_telegram,
)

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
    },
    "Options (CE / PE)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANKNIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
        "FINNIFTY": {"upstox": "NSE_INDEX|Nifty Fin Service", "yf": "NIFTY_FIN_SERVICE.NS", "lot": 65},
        "MIDCPNIFTY": {"upstox": "NSE_INDEX|NIFTY MID SELECT", "yf": "NIFTY_MID_SELECT.NS", "lot": 120},
        "RELIANCE": {"upstox": "NSE_EQ|INE002A01018", "yf": "RELIANCE.NS", "lot": 250},
        "HDFCBANK": {"upstox": "NSE_EQ|INE040A01034", "yf": "HDFCBANK.NS", "lot": 550},
    },
    "Futures (Index & Stock)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANKNIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
        "RELIANCE": {"upstox": "NSE_EQ|INE002A01018", "yf": "RELIANCE.NS", "lot": 250},
        "SBIN": {"upstox": "NSE_EQ|INE062A01020", "yf": "SBIN.NS", "lot": 750},
    },
    "MCX Commodities": {
        "GOLD (MCX)": {"upstox": MCX_COMMODITIES["GOLD (MCX)"], "yf": "GC=F", "lot": 100},
        "SILVER (MCX)": {"upstox": MCX_COMMODITIES["SILVER (MCX)"], "yf": "SI=F", "lot": 30},
        "CRUDE OIL (MCX)": {"upstox": MCX_COMMODITIES["CRUDE OIL (MCX)"], "yf": "CL=F", "lot": 100},
        "NATURAL GAS (MCX)": {"upstox": MCX_COMMODITIES["NATURAL GAS (MCX)"], "yf": "NG=F", "lot": 1250},
        "COPPER (MCX)": {"upstox": MCX_COMMODITIES["COPPER (MCX)"], "yf": "HG=F", "lot": 2500},
    },
    "Forex / Currency (CDS)": {
        "USD/INR": {"upstox": FOREX_PAIRS["USD/INR"], "yf": "INR=X", "lot": 1000},
        "EUR/INR": {"upstox": FOREX_PAIRS["EUR/INR"], "yf": "EURINR=X", "lot": 1000},
        "GBP/INR": {"upstox": FOREX_PAIRS["GBP/INR"], "yf": "GBPINR=X", "lot": 1000},
        "JPY/INR": {"upstox": FOREX_PAIRS["JPY/INR"], "yf": "JPYINR=X", "lot": 1000},
    },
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
    ("INDIA VIX", "^INDIAVIX"),
]


def fetch_upstox_profile_and_funds(access_token: str = None) -> dict:
    tok = _active_token(access_token)
    if not tok:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}
    try:
        api_host = "api" + ".upstox.com"
        hdrs = _upstox_headers(tok)
        funds_resp = requests.get(f"https://{api_host}/v2/user/get-funds-and-margin", headers=hdrs, timeout=6)
        prof_resp = requests.get(f"https://{api_host}/v2/user/profile", headers=hdrs, timeout=6)
        avail, used = 0.0, 0.0
        if funds_resp.status_code == 200:
            eq = funds_resp.json().get("data", {}).get("equity", {})
            avail = float(eq.get("available_margin", 0.0) or 0.0)
            used = float(eq.get("used_margin", 0.0) or 0.0)
        uname, uid = "TRADER", "UPSTOX"
        if prof_resp.status_code == 200:
            pdata = prof_resp.json().get("data", {})
            uname = pdata.get("user_name", "TRADER")
            uid = pdata.get("user_id", "UPSTOX")
        return {"connected": funds_resp.status_code == 200, "available_margin": avail, "used_margin": used, "user_name": uname, "user_id": uid}
    except Exception:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}


def fetch_upstox_orders_positions_holdings(access_token: str = None) -> dict:
    result = {"orders": list(), "positions": list(), "holdings": list()}
    tok = _active_token(access_token)
    if not tok:
        return result
    api_host = "api" + ".upstox.com"
    hdrs = _upstox_headers(tok)
    endpoints = {
        "orders": f"https://{api_host}/v2/order/retrieve-all",
        "positions": f"https://{api_host}/v2/portfolio/short-term-positions",
        "holdings": f"https://{api_host}/v2/portfolio/long-term-holdings",
    }
    for key, url in endpoints.items():
        try:
            r = requests.get(url, headers=hdrs, proxies=PROXIES, timeout=8)
            if r.status_code == 200:
                result[key] = r.json().get("data") or list()
        except Exception:
            result[key] = list()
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
        delta = close.diff()
        gain = delta.clip(lower=0).rolling(window=14).mean()
        loss = (-delta.clip(upper=0)).rolling(window=14).mean()
        df["RSI_14"] = 100 - (100 / (1 + (gain / loss.replace(0, np.nan))))
        gain2 = delta.clip(lower=0).rolling(window=2).mean()
        loss2 = (-delta.clip(upper=0)).rolling(window=2).mean()
        df["RSI_2"] = 100 - (100 / (1 + (gain2 / loss2.replace(0, np.nan))))
        tr = pd.concat([df["High"] - df["Low"], (df["High"] - close.shift()).abs(), (df["Low"] - close.shift()).abs()], axis=1).max(axis=1)
        df["ATR_14"] = tr.rolling(window=14).mean()
        return df.dropna(subset=["Close"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def compute_ai_prediction(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 25:
        return {"direction": "NEUTRAL", "confidence": 50.0, "target_price": 0.0, "stop_loss": 0.0, "expected_move_pct": 0.0, "regime": "INSUFFICIENT DATA", "factors": ["Waiting for sufficient bars"]}
    last = df.iloc[-1]
    price = float(last["Close"])
    ema9, ema21, ema200 = float(last["EMA_9"]), float(last["EMA_21"]), float(last["EMA_200"])
    rsi14 = float(last["RSI_14"]) if pd.notna(last["RSI_14"]) else 50.0
    rsi2 = float(last["RSI_2"]) if pd.notna(last["RSI_2"]) else 50.0
    atr = float(last["ATR_14"]) if pd.notna(last["ATR_14"]) else price * 0.005

    score, factors = 0.0, list()
    if price > ema200:
        score += 22
        factors.append("Macro Trend Bullish: Price above 200-EMA")
    else:
        score -= 22
        factors.append("Macro Trend Bearish: Price below 200-EMA")
    if ema9 > ema21:
        score += 20
        factors.append("Short-Term Momentum: EMA-9 above EMA-21")
    else:
        score -= 20
        factors.append("Short-Term Weakness: EMA-9 below EMA-21")
    if rsi2 <= 15 and price > ema200:
        score += 25
        factors.append(f"Triple-Lock Pullback: RSI-2 oversold ({rsi2:.1f})")
    elif 55 <= rsi14 <= 72:
        score += 15
        factors.append(f"Healthy Momentum Zone: RSI-14 at {rsi14:.1f}")

    prob_up = float(np.clip(50 + score * 0.5, 10.0, 92.0))
    if prob_up >= 58:
        direction = "STRONG BUY" if prob_up >= 72 else "BULLISH"
        confidence, target, sl = prob_up, price + (1.8 * atr), price - (1.0 * atr)
    elif prob_up <= 42:
        direction = "STRONG SELL" if prob_up <= 28 else "BEARISH"
        confidence, target, sl = 100.0 - prob_up, price - (1.8 * atr), price + (1.0 * atr)
    else:
        direction = "SIDEWAYS / RANGE"
        confidence, target, sl = 50.0 + abs(prob_up - 50.0), price + atr, price - atr

    return {
        "direction": direction,
        "confidence": round(confidence, 1),
        "target_price": round(target, 2),
