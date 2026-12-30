import time
import pandas as pd
import numpy as np
import upstox_client
from datetime import datetime, timedelta
from core import (
    IST,
    INDICES,
    STOCKS,
    MCX_COMMODITIES,
    FOREX_PAIRS,
    get_api_client,
    get_opt,
    get_nearest_future,
    place_bracket_order,
    get_bg_state,
)
from optchain import get_option_chain_data


def _calc_rsi(series: pd.Series, period: int) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    return 100 - (100 / (1 + (gain / loss.replace(0, np.nan))))


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df["sma_25"] = df["close"].rolling(25).mean()
    df["ema_9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["ema_21"] = df["close"].ewm(span=21, adjust=False).mean()
    df["ema_200"] = df["close"].ewm(span=200, adjust=False).mean()
    bb_mid, bb_std = df["close"].rolling(20).mean(), df["close"].rolling(20).std()
    df["bb_upper"], df["bb_lower"] = bb_mid + (2 * bb_std), bb_mid - (2 * bb_std)
    df["rsi_14"], df["rsi_2"] = _calc_rsi(df["close"], 14), _calc_rsi(df["close"], 2)
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    df["atr_14"], df["vol_avg"] = tr.rolling(14).mean(), df["volume"].rolling(20).mean()
    return df


def _eval_signal(df: pd.DataFrame, curr: float, asset_type: str, params: dict):
    last = df.iloc[-1]
    sma25, ema200 = float(last["sma_25"]), float(last["ema_200"])
    rsi14 = float(last["rsi_14"]) if not np.isnan(last["rsi_14"]) else 50.0
    rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
    dev = ((curr - sma25) / sma25) * 100 if sma25 else 0.0
    strat = params.get("strategy", "Institutional Triple-Lock (Highest Accuracy)")
    ema_bull, ema_bear = last["ema_9"] > last["ema_21"], last["ema_9"] < last["ema_21"]
    is_deriv = asset_type in ("INDEX", "MCX", "FOREX")
    vol_strong = is_deriv or (last["volume"] > last["vol_avg"] * 1.3)

    idx_dev = abs(float(params.get("idx_dev", 0.8)))
    stk_dev = float(params.get("stk_dev", -1.5))
    rsi_low = float(params.get("rsi_low", 32.0))
    rsi_high = float(params.get("rsi_high", 68.0))

    if strat == "Institutional Triple-Lock (Highest Accuracy)":
        if asset_type == "INDEX":
            if curr > ema200 and rsi2 <= 15 and ema_bull:
                return "BUY CE 🟢", "TripleLock", dev, rsi14
            if curr < ema200 and rsi2 >= 85 and ema_bear:
                return "BUY PE 🔴", "TripleLock", dev, rsi14
        elif asset_type in ("MCX", "FOREX"):
            if curr > ema200 and rsi2 <= 15 and ema_bull:
                return "BUY FUT 🟢", "TripleLock", dev, rsi14
        elif curr > ema200 and rsi2 <= 15 and ema_bull and vol_strong:
            return "BUY STK 🟢", "TripleLock", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat == "Connors RSI-2 Pullback (High Win-Rate)":
        if asset_type == "INDEX":
            if curr > ema200 and rsi2 <= 10:
                return "BUY CE 🟢", "ConnorsRSI2", dev, rsi14
            if curr < ema200 and rsi2 >= 90:
                return "BUY PE 🔴", "ConnorsRSI2", dev, rsi14
        elif asset_type in ("MCX", "FOREX"):
            if curr > ema200 and rsi2 <= 10:
                return "BUY FUT 🟢", "ConnorsRSI2", dev, rsi14
        elif curr > ema200 and rsi2 <= 10:
            return "BUY STK 🟢", "ConnorsRSI2", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat == "Triple-Confluence Momentum":
        if asset_type == "INDEX":
            if ema_bull and curr >= last["bb_upper"] and 55 <= rsi14 <= 72:
                return "BUY CE 🟢", "TriMomentum", dev, rsi14
            if ema_bear and curr <= last["bb_lower"] and 28 <= rsi14 <= 45:
                return "BUY PE 🔴", "TriMomentum", dev, rsi14
        elif asset_type in ("MCX", "FOREX"):
            if ema_bull and curr >= last["bb_upper"] and 55 <= rsi14 <= 72:
                return "BUY FUT 🟢", "TriMomentum", dev, rsi14
        elif ema_bull and curr >= last["bb_upper"] and vol_strong and 55 <= rsi14 <= 72:
            return "BUY STK 🟢", "TriMomentum", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat in ("Mean Reversion (25-MA + RSI)", "Hybrid Dual-Engine"):
        if asset_type == "INDEX":
            if dev <= -idx_dev and rsi14 <= rsi_low:
                return "BUY CE 🟢", "MeanRev", dev, rsi14
            if dev >= idx_dev and rsi14 >= rsi_high:
                return "BUY PE 🔴", "MeanRev", dev, rsi14
        elif asset_type in ("MCX", "FOREX"):
            if dev <= -idx_dev and rsi14 <= rsi_low:
                return "BUY FUT 🟢", "MeanRev", dev, rsi14
        elif dev <= stk_dev and rsi14 <= rsi_low:
            return "BUY STK 🟢", "MeanRev", dev, rsi14

    if strat in ("Momentum Breakout (EMA + BB)", "Hybrid Dual-Engine"):
        if asset_type == "INDEX":
            if ema_bull and curr >= last["bb_upper"] and rsi14 > 55:
                return "BUY CE 🟢", "Breakout", dev, rsi14
            if ema_bear and curr <= last["bb_lower"] and rsi14 < 45:
                return "BUY PE 🔴", "Breakout", dev, rsi14
        elif asset_type in ("MCX", "FOREX"):
            if ema_bull and curr >= last["bb_upper"] and rsi14 > 55:
                return "BUY FUT 🟢", "Breakout", dev, rsi14
        elif ema_bull and curr >= last["bb_upper"] and vol_strong and 55 <= rsi14 <= 75:
            return "BUY STK 🟢", "Breakout", dev, rsi14

    return "WAIT", "-", dev, rsi14


def _build_active_universe(params: dict) -> dict:
    bg = get_bg_state()
    enabled = params.get("segments") or [
        "NSE/BSE Equity",
        "Index Options (CE/PE)",
        "Futures (F&O)",
        "MCX Commodities",
        "CDS Forex",
    ]
    universe = {}
    if "NSE/BSE Equity" in enabled:
        universe.update(STOCKS)
        universe.update(bg.get("custom_stocks", {}))
    if "Index Options (CE/PE)" in enabled or "Futures (F&O)" in enabled:
        universe.update(INDICES)
    if "MCX Commodities" in enabled:
        for sym in MCX_COMMODITIES:
            fut = get_nearest_future(sym)
            if fut and fut.get("instrument_key"):
                universe[sym] = fut["instrument_key"]
    if "CDS Forex" in enabled:
        for sym in FOREX_PAIRS:
            fut = get_nearest_future(sym)
            if fut and fut.get("instrument_key"):
                universe[sym] = fut["instrument_key"]
    return universe


def run_live_scanner(params: dict):
    bg = get_bg_state()
    client = get_api_client()
    hist_api = upstox_client.HistoryApi(client)
    quote_api = upstox_client.MarketQuoteApi(client)
    order_api = upstox_client.OrderApi(client)

    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=320)).strftime("%Y-%m-%d")
    universe = _build_active_universe(params)
    if not universe:
        return pd.DataFrame()

    ltp_map = {}
    keys_list = list(universe.values())
    for i in range(0, len(keys_list), 40):
        batch = ",".join(keys_list[i : i + 40])
        try:
            ltp_resp = quote_api.ltp(symbol=batch, api_version="2.0").data or {}
            for v in ltp_resp.values():
                if getattr(v, "last_price", None):
                    ltp_map[v.instrument_token] = float(v.last_price)
        except Exception:
            pass

    scan_rows = list()
    for sym, token_key in universe.items():
        try:
            if sym in INDICES:
                asset_type = "INDEX"
            elif sym in MCX_COMMODITIES or str(token_key).startswith("MCX_"):
                asset_type = "MCX"
            elif sym in FOREX_PAIRS or str(token_key).startswith("NCD_"):
                asset_type = "FOREX"
            else:
                asset_type = "STOCK"

            raw = hist_api.get_historical_candle_data1(
                instrument_key=token_key,
                interval="day",
                to_date=today_str,
                from_date=from_date,
                api_version="2.0",
            ).data.candles
            df = (
                pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
                .iloc[::-1]
                .reset_index(drop=True)
            )
            curr = ltp_map.get(token_key, 0.0)
            if len(df) < 30 or curr <= 0:
                continue
            df = compute_indicators(df)
            last = df.iloc[-1]
            atr = float(last["atr_14"]) if not np.isnan(last["atr_14"]) else curr * 0.015
            rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
            signal, strat_used, dev, rsi14 = _eval_signal(df, curr, asset_type, params)
            scan_rows.append(
                {
                    "Symbol": sym,
                    "Token": token_key,
                    "Segment": asset_type,
                    "LTP": round(curr, 2),
                    "25-MA": round(float(last["sma_25"]), 2),
                    "Dev %": round(dev, 2),
                    "RSI-14": round(rsi14, 1),
                    "RSI-2": round(rsi2, 1),
                    "ATR": round(atr, 2),
                    "Strategy": strat_used,
                    "Signal": signal,
                }
            )
        except Exception:
            pass
        time.sleep(0.05)

    if not scan_rows:
        return pd.DataFrame()

    sdf = pd.DataFrame(scan_rows).sort_values("RSI-2", ascending=True)
    max_trades = int(params.get("max_trades", 1))
    sl_pct = float(params.get("sl_pct", 1.5))
    rr_ratio = float(params.get("rr_ratio", 2.0))
    lots = int(params.get("lots", 1))
