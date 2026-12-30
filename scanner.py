import time
import pandas as pd
import numpy as np
import upstox_client
from datetime import datetime, timedelta
from core import IST, INDICES, STOCKS, get_api_client, get_opt, place_bracket_order, get_bg_state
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

def _eval_signal(df: pd.DataFrame, curr: float, is_idx: bool, params: dict):
    last = df.iloc[-1]
    sma25, ema200 = float(last["sma_25"]), float(last["ema_200"])
    rsi14 = float(last["rsi_14"])
    rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
    dev = ((curr - sma25) / sma25) * 100
    strat = params["strategy"]
    ema_bull, ema_bear = last["ema_9"] > last["ema_21"], last["ema_9"] < last["ema_21"]
    vol_strong = is_idx or (last["volume"] > last["vol_avg"] * 1.3)

    if strat == "Institutional Triple-Lock (Highest Accuracy)":
        if is_idx:
            if curr > ema200 and rsi2 <= 15 and ema_bull:
                return "BUY CE 🟢", "TripleLock", dev, rsi14
            if curr < ema200 and rsi2 >= 85 and ema_bear:
                return "BUY PE 🔴", "TripleLock", dev, rsi14
        elif curr > ema200 and rsi2 <= 15 and ema_bull and vol_strong:
            return "BUY STK 🟢", "TripleLock", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat == "Connors RSI-2 Pullback (High Win-Rate)":
        if is_idx:
            if curr > ema200 and rsi2 <= 10:
                return "BUY CE 🟢", "ConnorsRSI2", dev, rsi14
            if curr < ema200 and rsi2 >= 90:
                return "BUY PE 🔴", "ConnorsRSI2", dev, rsi14
        elif curr > ema200 and rsi2 <= 10:
            return "BUY STK 🟢", "ConnorsRSI2", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat == "Triple-Confluence Momentum":
        if is_idx:
            if ema_bull and curr >= last["bb_upper"] and 55 <= rsi14 <= 72:
                return "BUY CE 🟢", "TriMomentum", dev, rsi14
            if ema_bear and curr <= last["bb_lower"] and 28 <= rsi14 <= 45:
                return "BUY PE 🔴", "TriMomentum", dev, rsi14
        elif ema_bull and curr >= last["bb_upper"] and vol_strong and 55 <= rsi14 <= 72:
            return "BUY STK 🟢", "TriMomentum", dev, rsi14
        return "WAIT", "-", dev, rsi14

    if strat in ("Mean Reversion (25-MA + RSI)", "Hybrid Dual-Engine"):
        if is_idx:
            if dev <= -abs(params["idx_dev"]) and rsi14 <= params["rsi_low"]:
                return "BUY CE 🟢", "MeanRev", dev, rsi14
            if dev >= abs(params["idx_dev"]) and rsi14 >= params["rsi_high"]:
                return "BUY PE 🔴", "MeanRev", dev, rsi14
        elif dev <= params["stk_dev"] and rsi14 <= params["rsi_low"]:
            return "BUY STK 🟢", "MeanRev", dev, rsi14

    if strat in ("Momentum Breakout (EMA + BB)", "Hybrid Dual-Engine"):
        if is_idx:
            if ema_bull and curr >= last["bb_upper"] and rsi14 > 55:
                return "BUY CE 🟢", "Breakout", dev, rsi14
            if ema_bear and curr <= last["bb_lower"] and rsi14 < 45:
                return "BUY PE 🔴", "Breakout", dev, rsi14
        elif ema_bull and curr >= last["bb_upper"] and vol_strong and 55 <= rsi14 <= 75:
            return "BUY STK 🟢", "Breakout", dev, rsi14

    return "WAIT", "-", dev, rsi14

def run_live_scanner(params: dict):
    bg = get_bg_state()
    client = get_api_client()
    hist_api, quote_api, order_api = upstox_client.HistoryApi(client), upstox_client.MarketQuoteApi(client), upstox_client.OrderApi(client)
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=320)).strftime("%Y-%m-%d")
    universe = {**INDICES, **STOCKS, **bg.get("custom_stocks", {})}
    ltp_resp = quote_api.ltp(symbol=",".join(universe.values()), api_version="2.0").data or {}
    ltp_map = {v.instrument_token: float(v.last_price) for v in ltp_resp.values() if v.last_price}

    scan_rows = list()
    for sym, token_key in universe.items():
        try:
            is_idx = sym in INDICES
            raw = hist_api.get_historical_candle_data1(instrument_key=token_key, interval="day", to_date=today_str, from_date=from_date, api_version="2.0").data.candles
            df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"]).iloc[::-1].reset_index(drop=True)
            curr = ltp_map.get(token_key, 0.0)
            if len(df) < 30 or curr <= 0:
                continue
            df = compute_indicators(df)
            last = df.iloc[-1]
            atr = float(last["atr_14"]) if not np.isnan(last["atr_14"]) else curr * 0.015
            rsi2 = float(last["rsi_2"]) if not np.isnan(last["rsi_2"]) else 50.0
            signal, strat_used, dev, rsi14 = _eval_signal(df, curr, is_idx, params)
            scan_rows.append({"Symbol": sym, "Token": token_key, "Type": "INDEX" if is_idx else "STOCK", "LTP": round(curr, 2), "25-MA": round(float(last["sma_25"]), 2), "Dev %": round(dev, 2), "RSI-14": round(rsi14, 1), "RSI-2": round(rsi2, 1), "ATR": round(atr, 2), "Strategy": strat_used, "Signal": signal})
        except Exception:
            pass
        time.sleep(0.05)

    if not scan_rows:
        return pd.DataFrame()
    sdf = pd.DataFrame(scan_rows).sort_values("RSI-2", ascending=True)
    for _, row in sdf[sdf["Signal"] != "WAIT"].iterrows():
        sym = row["Symbol"]
        if len(bg["exec_syms"]) >= int(params["max_trades"]) or sym in bg["exec_syms"]:
            continue
        if params["use_pcr"] and not str(row["Token"]).startswith("BSE_"):
            _, oc_meta = get_option_chain_data(row["Token"])
            pcr = oc_meta.get("pcr", 1.0)
            if (("CE" in row["Signal"] or "STK" in row["Signal"]) and pcr < 0.85) or ("PE" in row["Signal"] and pcr > 1.25):
                continue
        try:
            if row["Type"] == "INDEX":
                opt = get_opt(sym, float(row["LTP"]), "CE" if "CE" in row["Signal"] else "PE")
                if opt:
                    okey, osym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(params["lots"])
                    oltp = float(list(quote_api.ltp(symbol=okey, api_version="2.0").data.values())[0].last_price)
                    sl_p, tgt_p = oltp * (1 - params["sl_pct"] / 100), oltp * (1 + (params["sl_pct"] * params["rr_ratio"]) / 100)
                    bg["logs"].insert(0, place_bracket_order(params["mode"], order_api, qty, "I", okey, osym, oltp, sl_p, tgt_p, tag="QX_IDX"))
                    bg["exec_syms"].append(sym)
            else:
                ltp_v, atr_v = float(row["LTP"]), float(row["ATR"])
                sl_dist = (atr_v * params["atr_mult"]) if params["use_atr"] else (ltp_v * params["sl_pct"] / 100)
                sl_p, tgt_p = ltp_v - sl_dist, ltp_v + (sl_dist * params["rr_ratio"])
                qty = max(1, int((params["capital"] * (params["risk_pct"] / 100)) / max(sl_dist, 1.0)))
                prod = "D" if "Delivery" in params["prod_type"] else "I"
                bg["logs"].insert(0, place_bracket_order(params["mode"], order_api, qty, prod, row["Token"], sym, ltp_v, sl_p, tgt_p, tag="QX_STK"))
                bg["exec_syms"].append(sym)
        except Exception as e:
            bg["logs"].insert(0, f"[ERR] {sym}: {e}")
    return sdf

def run_backtest(token_key: str, dev_trig: float, rsi_trig: float, sl_pct: float, rr_ratio: float, strat_mode: str = "Connors RSI-2 Pullback"):
    hist_api = upstox_client.HistoryApi(get_api_client())
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    from_date = (datetime.now(IST) - timedelta(days=340)).strftime("%Y-%m-%d")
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
            c = float(row["close"])
            dev = ((c - row["sma_25"]) / row["sma_25"]) * 100
            if strat_mode == "Connors RSI-2 Pullback":
