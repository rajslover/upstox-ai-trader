import time
import pandas as pd
import numpy as np
import upstox_client
from datetime import datetime, timedelta
import core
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
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()], axis=1).max(axis=1)
    df["atr_14"], df["vol_avg"] = tr.rolling(14).mean(), df["volume"].rolling(20).mean()
    return df

def _eval_signal(df: pd.DataFrame, curr: float, seg: str, params: dict):
    last = df.iloc[-1]
    sma25, ema200 = float(last["sma_25"]), float(last["ema_200"])
    rsi14 = float(last["rsi_14"]) if not np.isnan(last["rsi_14"]) else 50.0
    rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
    dev = ((curr - sma25) / sma25) * 100 if sma25 else 0.0
    strat = params.get("strategy", "Institutional Triple-Lock (Highest Accuracy)")
    ema_bull, ema_bear = last["ema_9"] > last["ema_21"], last["ema_9"] < last["ema_21"]
    vol_ok = (seg in ("INDEX", "MCX", "FOREX")) or (last["volume"] > last["vol_avg"] * 1.3)

    if strat == "Institutional Triple-Lock (Highest Accuracy)":
        if seg == "INDEX":
            if curr > ema200 and rsi2 <= 15 and ema_bull:
                return "BUY CE 🟢", "TripleLock", dev, rsi14
            if curr < ema200 and rsi2 >= 85 and ema_bear:
                return "BUY PE 🔴", "TripleLock", dev, rsi14
        elif seg in ("MCX", "FOREX") and curr > ema200 and rsi2 <= 15 and ema_bull:
            return "BUY FUT 🟢", "TripleLock", dev, rsi14
        elif curr > ema200 and rsi2 <= 15 and ema_bull and vol_ok:
            return "BUY STK 🟢", "TripleLock", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat == "Connors RSI-2 Pullback (High Win-Rate)":
        if seg == "INDEX":
            if curr > ema200 and rsi2 <= 10:
                return "BUY CE 🟢", "ConnorsRSI2", dev, rsi14
            if curr < ema200 and rsi2 >= 90:
                return "BUY PE 🔴", "ConnorsRSI2", dev, rsi14
        elif curr > ema200 and rsi2 <= 10:
            return ("BUY FUT 🟢" if seg in ("MCX", "FOREX") else "BUY STK 🟢"), "ConnorsRSI2", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if ema_bull and curr >= last["bb_upper"] and vol_ok and 55 <= rsi14 <= 75:
        lbl = "BUY CE 🟢" if seg == "INDEX" else ("BUY FUT 🟢" if seg in ("MCX", "FOREX") else "BUY STK 🟢")
        return lbl, "Momentum", dev, rsi14
    if seg == "INDEX" and ema_bear and curr <= last["bb_lower"] and rsi14 < 45:
        return "BUY PE 🔴", "Momentum", dev, rsi14
    return "WAIT", "-", dev, rsi14

def run_live_scanner(params: dict):
    bg = core.get_bg_state()
    client = core.get_api_client()
    hist_api = upstox_client.HistoryApi(client)
    quote_api = upstox_client.MarketQuoteApi(client)
    order_api = upstox_client.OrderApi(client)

    today_str = datetime.now(core.IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(core.IST) - timedelta(days=320)).strftime("%Y-%m-%d")
    enabled = params.get("segments") or ["NSE/BSE Equity", "Index Options (CE/PE)"]
    universe = {}
    if "NSE/BSE Equity" in enabled:
        universe.update(core.STOCKS)
        universe.update(bg.get("custom_stocks", {}))
    if "Index Options (CE/PE)" in enabled or "Futures (F&O)" in enabled:
        universe.update(core.INDICES)
    if "MCX Commodities" in enabled and hasattr(core, "get_nearest_future"):
        for s in getattr(core, "MCX_COMMODITIES", {}):
            f = core.get_nearest_future(s)
            if f:
                universe[s] = f["instrument_key"]
    if "CDS Forex" in enabled and hasattr(core, "get_nearest_future"):
        for s in getattr(core, "FOREX_PAIRS", {}):
            f = core.get_nearest_future(s)
            if f:
                universe[s] = f["instrument_key"]

    if not universe:
        return pd.DataFrame()
    ltp_resp = quote_api.ltp(symbol=",".join(list(universe.values())[:40]), api_version="2.0").data or {}
    ltp_map = {v.instrument_token: float(v.last_price) for v in ltp_resp.values() if getattr(v, "last_price", None)}

    scan_rows = list()
    for sym, token_key in universe.items():
        try:
            seg = "INDEX" if sym in core.INDICES else ("MCX" if str(token_key).startswith("MCX_") else ("FOREX" if str(token_key).startswith("NCD_") else "STOCK"))
            raw = hist_api.get_historical_candle_data1(instrument_key=token_key, interval="day", to_date=today_str, from_date=from_date, api_version="2.0").data.candles
            df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"]).iloc[::-1].reset_index(drop=True)
            curr = ltp_map.get(token_key, 0.0)
            if len(df) < 30 or curr <= 0:
                continue
            df = compute_indicators(df)
            last = df.iloc[-1]
            atr = float(last["atr_14"]) if not np.isnan(last["atr_14"]) else curr * 0.015
            rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
            signal, strat_used, dev, rsi14 = _eval_signal(df, curr, seg, params)
            scan_rows.append({"Symbol": sym, "Token": token_key, "Segment": seg, "LTP": round(curr, 2), "25-MA": round(float(last["sma_25"]), 2), "Dev %": round(dev, 2), "RSI-14": round(rsi14, 1), "RSI-2": round(rsi2, 1), "ATR": round(atr, 2), "Strategy": strat_used, "Signal": signal})
        except Exception:
            pass
        time.sleep(0.05)

    if not scan_rows:
        return pd.DataFrame()
    sdf = pd.DataFrame(scan_rows).sort_values("RSI-2", ascending=True)
    for _, row in sdf[sdf["Signal"] != "WAIT"].iterrows():
        sym = row["Symbol"]
        if len(bg["exec_syms"]) >= int(params.get("max_trades", 1)) or sym in bg["exec_syms"]:
            continue
        try:
            sl_pct, rr = float(params.get("sl_pct", 1.5)), float(params.get("rr_ratio", 2.0))
            if row["Segment"] == "INDEX":
                opt = core.get_opt(sym, float(row["LTP"]), "CE" if "CE" in row["Signal"] else "PE")
                if opt:
                    okey, osym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(params.get("lots", 1))
                    oltp = float(list(quote_api.ltp(symbol=okey, api_version="2.0").data.values())[0].last_price)
                    bg["logs"].insert(0, core.place_bracket_order(params["mode"], order_api, qty, "I", okey, osym, oltp, oltp * (1 - sl_pct / 100), oltp * (1 + (sl_pct * rr) / 100), tag="QX_IDX"))
                    bg["exec_syms"].append(sym)
            else:
                ltp_v, atr_v = float(row["LTP"]), float(row["ATR"])
                sl_d = (atr_v * float(params.get("atr_mult", 1.5))) if params.get("use_atr", True) else (ltp_v * sl_pct / 100)
                qty = max(1, int((float(params.get("capital", 12000)) * (float(params.get("risk_pct", 1.5)) / 100)) / max(sl_d, 1.0)))
                prod = "D" if "Delivery" in params.get("prod_type", "") else "I"
                bg["logs"].insert(0, core.place_bracket_order(params["mode"], order_api, qty, prod, row["Token"], sym, ltp_v, ltp_v - sl_d, ltp_v + (sl_d * rr), tag="QX_STK"))
                bg["exec_syms"].append(sym)
        except Exception as e:
            bg["logs"].insert(0, f"[ERR] {sym}: {e}")
    return sdf

def run_backtest(token_key: str, dev_trig: float, rsi_trig: float, sl_pct: float, rr_ratio: float, strat_mode: str = "Connors RSI-2 Pullback"):
    hist_api = upstox_client.HistoryApi(core.get_api_client())
    today_str = datetime.now(core.IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(core.IST) - timedelta(days=340)).strftime("%Y-%m-%d")
    raw = hist_api.get_historical_candle_data1(instrument_key=token_key, interval="day", to_date=today_str, from_date=from_date, api_version="2.0").data.candles
    df = compute_indicators(pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"]).iloc[::-1].reset_index(drop=True)).tail(90).reset_index(drop=True)
    trades, in_pos, entry_p, sl_p, tgt_p, entry_dt = list(), False, 0.0, 0.0, 0.0, ""
    for i in range(len(df)):
        row, dt_str = df.iloc[i], str(df.iloc[i]["ts"])[:10]
        if in_pos:
            if row["low"] <= sl_p:
                trades.append({"Entry Date": entry_dt, "Exit Date": dt_str, "Entry": round(entry_p, 2), "Exit": round(sl_p, 2), "Result": "SL HIT 🔴", "PnL %": round(((sl_p - entry_p) / entry_p) * 100, 2)})
                in_pos = False
            elif row["high"] >= tgt_p:
                trades.append({"Entry Date": entry_dt, "Exit Date": dt_str, "Entry": round(entry_p, 2), "Exit": round(tgt_p, 2), "Result": "TARGET 🟢", "PnL %": round(((tgt_p - entry_p) / entry_p) * 100, 2)})
                in_pos = False
        else:
            c, ema200 = float(row["close"]), float(row["ema_200"])
            rsi2 = float(row["rsi_2"]) if not np.isnan(row["rsi_2"]) else 50.0
            rsi14 = float(row["rsi_14"]) if not np.isnan(row["rsi_14"]) else 50.0
            dev = ((c - row["sma_25"]) / row["sma_25"]) * 100 if row["sma_25"] else 0.0
