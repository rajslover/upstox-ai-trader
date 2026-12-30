import pytz
import requests
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st
import core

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
    },
    "Options (CE / PE)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANKNIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
        "FINNIFTY": {"upstox": "NSE_INDEX|Nifty Fin Service", "yf": "NIFTY_FIN_SERVICE.NS", "lot": 65},
    },
    "Futures (Index & Stock)": {
        "NIFTY 50": {"upstox": "NSE_INDEX|Nifty 50", "yf": "^NSEI", "lot": 75},
        "BANKNIFTY": {"upstox": "NSE_INDEX|Nifty Bank", "yf": "^NSEBANK", "lot": 30},
        "SENSEX": {"upstox": "BSE_INDEX|SENSEX", "yf": "^BSESN", "lot": 20},
    },
    "MCX Commodities": {
        "GOLD (MCX)": {"upstox": "MCX_FO|GOLD", "yf": "GC=F", "lot": 100},
        "SILVER (MCX)": {"upstox": "MCX_FO|SILVER", "yf": "SI=F", "lot": 30},
        "CRUDE OIL (MCX)": {"upstox": "MCX_FO|CRUDEOIL", "yf": "CL=F", "lot": 100},
        "NATURAL GAS (MCX)": {"upstox": "MCX_FO|NATURALGAS", "yf": "NG=F", "lot": 1250},
        "COPPER (MCX)": {"upstox": "MCX_FO|COPPER", "yf": "HG=F", "lot": 2500},
    },
    "Forex / Currency (CDS)": {
        "USD/INR": {"upstox": "NCD_FO|USDINR", "yf": "INR=X", "lot": 1000},
        "EUR/INR": {"upstox": "NCD_FO|EURINR", "yf": "EURINR=X", "lot": 1000},
        "GBP/INR": {"upstox": "NCD_FO|GBPINR", "yf": "GBPINR=X", "lot": 1000},
        "JPY/INR": {"upstox": "NCD_FO|JPYINR", "yf": "JPYINR=X", "lot": 1000},
    },
}

SECTOR_HEATMAP_TILES = [
    ("NIFTY OIL & GAS", "^CNXENERGY"), ("NIFTY IT", "^CNXIT"), ("NIFTY PSU BANK", "^CNXPSUBANK"),
    ("NIFTY PHARMA", "^CNXPHARMA"), ("NIFTY BANK", "^NSEBANK"), ("NIFTY 50", "^NSEI"),
    ("NIFTY AUTO", "^CNXAUTO"), ("NIFTY FMCG", "^CNXFMCG"), ("INDIA VIX", "^INDIAVIX"),
]


def fetch_upstox_profile_and_funds(access_token: str = None) -> dict:
    tok = (access_token or st.session_state.get("tok", "")).strip()
    if not tok:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}
    try:
        host = "api" + ".upstox.com"
        hdrs = {"accept": "application/json", "Authorization": f"Bearer {tok}"}
        fr = requests.get(f"https://{host}/v2/user/get-funds-and-margin", headers=hdrs, timeout=6)
        pr = requests.get(f"https://{host}/v2/user/profile", headers=hdrs, timeout=6)
        eq = fr.json().get("data", {}).get("equity", {}) if fr.status_code == 200 else {}
        pd_info = pr.json().get("data", {}) if pr.status_code == 200 else {}
        return {"connected": fr.status_code == 200, "available_margin": float(eq.get("available_margin", 0.0) or 0.0), "used_margin": float(eq.get("used_margin", 0.0) or 0.0), "user_name": pd_info.get("user_name", "TRADER"), "user_id": pd_info.get("user_id", "UPSTOX")}
    except Exception:
        return {"connected": False, "available_margin": 0.0, "used_margin": 0.0, "user_name": "TRADER", "user_id": "N/A"}


def fetch_upstox_orders_positions_holdings(access_token: str = None) -> dict:
    out = {"orders": list(), "positions": list(), "holdings": list()}
    tok = (access_token or st.session_state.get("tok", "")).strip()
    if not tok:
        return out
    host = "api" + ".upstox.com"
    hdrs = {"accept": "application/json", "Authorization": f"Bearer {tok}"}
    proxies = getattr(core, "PROXIES", None)
    urls = {"orders": f"https://{host}/v2/order/retrieve-all", "positions": f"https://{host}/v2/portfolio/short-term-positions", "holdings": f"https://{host}/v2/portfolio/long-term-holdings"}
    for k, u in urls.items():
        try:
            r = requests.get(u, headers=hdrs, proxies=proxies, timeout=8)
            if r.status_code == 200:
                out[k] = r.json().get("data") or list()
        except Exception:
            pass
    return out


@st.cache_data(ttl=45)
def fetch_ohlcv_with_indicators(yf_symbol: str, period: str = "5d", interval: str = "15m") -> pd.DataFrame:
    try:
        df = yf.download(yf_symbol, period=period, interval=interval, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        df = df.reset_index()
        df.rename(columns={("Datetime" if "Datetime" in df.columns else "Date"): "Timestamp"}, inplace=True)
        close = df["Close"].astype(float)
        df["EMA_9"] = close.ewm(span=9, adjust=False).mean()
        df["EMA_21"] = close.ewm(span=21, adjust=False).mean()
        df["EMA_200"] = close.ewm(span=200, adjust=False).mean()
        delta = close.diff()
        df["RSI_14"] = 100 - (100 / (1 + (delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean().replace(0, np.nan))))
        df["RSI_2"] = 100 - (100 / (1 + (delta.clip(lower=0).rolling(2).mean() / (-delta.clip(upper=0)).rolling(2).mean().replace(0, np.nan))))
        tr = pd.concat([df["High"] - df["Low"], (df["High"] - close.shift()).abs(), (df["Low"] - close.shift()).abs()], axis=1).max(axis=1)
        df["ATR_14"] = tr.rolling(14).mean()
        return df.dropna(subset=["Close"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


def compute_ai_prediction(df: pd.DataFrame) -> dict:
    if df is None or len(df) < 25:
        return {"direction": "NEUTRAL", "confidence": 50.0, "target_price": 0.0, "stop_loss": 0.0, "expected_move_pct": 0.0, "regime": "INSUFFICIENT DATA", "factors": ["Waiting for bars"]}
    last = df.iloc[-1]
    price, ema9, ema21, ema200 = float(last["Close"]), float(last["EMA_9"]), float(last["EMA_21"]), float(last["EMA_200"])
    rsi14 = float(last["RSI_14"]) if pd.notna(last["RSI_14"]) else 50.0
    rsi2 = float(last["RSI_2"]) if pd.notna(last["RSI_2"]) else 50.0
    atr = float(last["ATR_14"]) if pd.notna(last["ATR_14"]) else price * 0.005
    score = (22.0 if price > ema200 else -22.0) + (20.0 if ema9 > ema21 else -20.0)
    factors = [f"Price vs 200-EMA: {'Above' if price > ema200 else 'Below'}", f"EMA-9 vs 21: {'Bullish' if ema9 > ema21 else 'Bearish'}", f"RSI-14: {rsi14:.1f} | RSI-2: {rsi2:.1f}"]
    prob_up = float(np.clip(50 + score * 0.5, 10.0, 92.0))
    direction = ("STRONG BUY" if prob_up >= 72 else "BULLISH") if prob_up >= 58 else (("STRONG SELL" if prob_up <= 28 else "BEARISH") if prob_up <= 42 else "SIDEWAYS")
    target = price + (1.8 * atr) if prob_up >= 50 else price - (1.8 * atr)
    sl = price - atr if prob_up >= 50 else price + atr
    return {"direction": direction, "confidence": round(prob_up if prob_up >= 50 else 100 - prob_up, 1), "target_price": round(target, 2), "stop_loss": round(sl, 2), "expected_move_pct": round(((target - price) / max(price, 1e-6)) * 100, 2), "regime": "VOLATILE" if (atr / max(price, 1e-6)) > 0.008 else "CONTROLLED", "factors": factors}


@st.cache_data(ttl=60)
def fetch_heatmap_snapshot(items: list) -> list:
    tiles = list()
    for label, yf_sym in items:
        try:
            hist = yf.Ticker(yf_sym).history(period="5d")
            ltp = float(hist["Close"].iloc[-1]) if len(hist) >= 1 else 0.0
            prev = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else ltp
            chg = ltp - prev
            pct = (chg / prev) * 100 if prev else 0.0
        except Exception:
            ltp, chg, pct = 0.0, 0.0, 0.0
        tiles.append({"name": label, "symbol": yf_sym, "ltp": ltp, "chg": chg, "pct": pct})
    return tiles


def resolve_segment_contract(segment: str, symbol_name: str, spot: float, opt_side: str = "CE"):
    meta = SEGMENT_UNIVERSE[segment][symbol_name]
    if segment == "Equity (NSE/BSE)":
        return meta["upstox"], symbol_name, meta["lot"]
    if segment == "Options (CE / PE)" and hasattr(core, "get_opt"):
        c = core.get_opt(symbol_name, spot, opt_side)
        return (c["instrument_key"], c.get("trading_symbol", symbol_name), int(c.get("lot_size", meta["lot"]))) if c else (meta["upstox"], f"{symbol_name} {opt_side}", meta["lot"])
    if hasattr(core, "get_nearest_future"):
        f = core.get_nearest_future(symbol_name)
        return (f["instrument_key"], f.get("trading_symbol", symbol_name), int(f.get("lot_size", meta["lot"]))) if f else (meta["upstox"], f"{symbol_name} FUT", meta["lot"])
    return meta["upstox"], symbol_name, meta["lot"]


def execute_multi_segment_proxy_order(instrument_token: str, trading_symbol: str, qty: int, side: str, order_type: str = "MARKET", product: str = "I", price: float = 0.0) -> dict:
    try:
        sl_p = price * 0.985 if side.upper() == "BUY" else price * 1.015
        tgt_p = price * 1.03 if side.upper() == "BUY" else price * 0.97
        msg = core.place_bracket_order("LIVE", None, qty, product, instrument_token, trading_symbol, price, sl_p, tgt_p, tag="QX_MULTI")
        return dict(status="success", message=msg)
    except Exception as e:
        return dict(status="fail", message=str(e))
