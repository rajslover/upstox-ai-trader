import time
import pandas as pd
import numpy as np
import upstox_client
from datetime import datetime, timedelta
from core import (
    IST, TODAY, INDICES, STOCKS, get_api_client,
    get_opt, place_bracket_order
)
from optchain import get_option_chain_data

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df["sma_25"] = df["close"].rolling(25).mean()
    df["ema_9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["ema_21"] = df["close"].ewm(span=21, adjust=False).mean()

    # Bollinger Bands (20, 2)
    bb_mid = df["close"].rolling(20).mean()
    bb_std = df["close"].rolling(20).std()
    df["bb_upper"] = bb_mid + (2 * bb_std)
    df["bb_lower"] = bb_mid - (2 * bb_std)

    # RSI (14)
    delta = df["close"].diff()
    gain = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi_14"] = 100 - (100 / (1 + rs))

    # ATR (14)
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs()
    ], axis=1).max(axis=1)
    df["atr_14"] = tr.rolling(14).mean()
    df["vol_avg"] = df["volume"].rolling(20).mean()
    return df

def run_live_scanner(params: dict):
    client = get_api_client()
    hist_api = upstox_client.HistoryApi(client)
    quote_api = upstox_client.MarketQuoteApi(client)
    order_api = upstox_client.OrderApi(client)

    from_date = (datetime.now(IST) - timedelta(days=75)).strftime("%Y-%m-%d")
    universe = {**INDICES, **STOCKS}

    ltp_resp = quote_api.ltp(symbol=",".join(universe.values()), api_version="2.0").data or {}
    ltp_map = {v.instrument_token: float(v.last_price) for v in ltp_resp.values() if v.last_price}

    scan_rows = []
    for sym, token_key in universe.items():
        try:
            is_idx = sym in INDICES
            raw_candles = hist_api.get_historical_candle_data1(
                instrument_key=token_key, interval="day",
                to_date=TODAY, from_date=from_date, api_version="2.0"
            ).data.candles
            df = pd.DataFrame(raw_candles, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
            df = df.iloc[::-1].reset_index(drop=True)
            curr = ltp_map.get(token_key, 0.0)

            if len(df) < 26 or curr <= 0:
                continue

            df = compute_indicators(df)
            last = df.iloc[-1]
            sma25 = float(last["sma_25"])
            rsi = float(last["rsi_14"])
            atr = float(last["atr_14"]) if not np.isnan(last["atr_14"]) else curr * 0.015
            dev = ((curr - sma25) / sma25) * 100

            signal = "WAIT"
            strat_used = "-"

            if params["strategy"] in ("Mean Reversion (25-MA + RSI)", "Hybrid Dual-Engine"):
                if is_idx:
                    if dev <= -abs(params["idx_dev"]) and rsi <= params["rsi_low"]:
                        signal, strat_used = "BUY CE 🟢", "MeanRev"
                    elif dev >= abs(params["idx_dev"]) and rsi >= params["rsi_high"]:
                        signal, strat_used = "BUY PE 🔴", "MeanRev"
                elif dev <= params["stk_dev"] and rsi <= params["rsi_low"]:
                    signal, strat_used = "BUY STK 🟢", "MeanRev"

            if signal == "WAIT" and params["strategy"] in ("Momentum Breakout (EMA + BB)", "Hybrid Dual-Engine"):
                ema_bull = last["ema_9"] > last["ema_21"]
                ema_bear = last["ema_9"] < last["ema_21"]
                vol_ok = is_idx or (last["volume"] > last["vol_avg"] * 1.2)
                if is_idx:
                    if ema_bull and curr >= last["bb_upper"] and rsi > 55:
                        signal, strat_used = "BUY CE 🟢", "Breakout"
                    elif ema_bear and curr <= last["bb_lower"] and rsi < 45:
                        signal, strat_used = "BUY PE 🔴", "Breakout"
                elif ema_bull and curr >= last["bb_upper"] and vol_ok and 55 <= rsi <= 75:
                    signal, strat_used = "BUY STK 🟢", "Breakout"

            scan_rows.append({
                "Symbol": sym, "Token": token_key, "Type": "INDEX" if is_idx else "STOCK",
                "LTP": round(curr, 2), "25-MA": round(sma25, 2), "Dev %": round(dev, 2),
                "RSI": round(rsi, 1), "ATR": round(atr, 2), "Strategy": strat_used, "Signal": signal
            })
        except Exception:
            pass
        time.sleep(0.06)

    if not scan_rows:
        return pd.DataFrame()

    sdf = pd.DataFrame(scan_rows).sort_values("Dev %", ascending=True)
    matches = sdf[sdf["Signal"] != "WAIT"]

    import streamlit as st
    for _, row in matches.iterrows():
        sym = row["Symbol"]
        if len(st.session_state.exec_syms) >= int(params["max_trades"]) or sym in st.session_state.exec_syms:
            continue

        if params["use_pcr"]:
            _, oc_meta = get_option_chain_data(row["Token"])
            pcr = oc_meta.get("pcr", 1.0)
            if "CE" in row["Signal"] or "STK" in row["Signal"]:
                if pcr < 0.85:
                    continue
            elif "PE" in row["Signal"]:
                if pcr > 1.25:
                    continue

        try:
            if row["Type"] == "INDEX":
                opt_type = "CE" if "CE" in row["Signal"] else "PE"
                opt = get_opt(sym, float(row["LTP"]), opt_type)
                if opt:
                    okey = opt["instrument_key"]
                    osym = opt["trading_symbol"]
                    qty = int(opt["lot_size"]) * int(params["lots"])
                    oltp_data = quote_api.ltp(symbol=okey, api_version="2.0").data
                    oltp = float(list(oltp_data.values())[0].last_price)
                    sl_p = oltp * (1 - params["sl_pct"] / 100)
                    tgt_p = oltp * (1 + (params["sl_pct"] * params["rr_ratio"]) / 100)
                    msg = place_bracket_order(
                        params["mode"], order_api, qty, "I", okey, osym,
                        oltp, sl_p, tgt_p, tag="QX_IDX"
                    )
                    st.session_state.logs.insert(0, msg)
                    st.session_state.exec_syms.append(sym)
            else:
                ltp_v = float(row["LTP"])
                atr_v = float(row["ATR"])
                sl_dist = (atr_v * params["atr_mult"]) if params["use_atr"] else (ltp_v * params["sl_pct"] / 100)
                sl_p = ltp_v - sl_dist
                tgt_p = ltp_v + (sl_dist * params["rr_ratio"])
                risk_amt = params["capital"] * (params["risk_pct"] / 100)
                qty = max(1, int(risk_amt / max(sl_dist, 1.0)))
                prod = "D" if "Delivery" in params["prod_type"] else "I"
                msg = place_bracket_order(
                    params["mode"], order_api, qty, prod, row["Token"], sym,
                    ltp_v, sl_p, tgt_p, tag="QX_STK"
                )
                st.session_state.logs.insert(0, msg)
                st.session_state.exec_syms.append(sym)
        except Exception as e:
            st.session_state.logs.insert(0, f"[ERR] {sym}: {e}")

    return sdf

def run_backtest(token_key: str, dev_trig: float, rsi_trig: float, sl_pct: float, rr_ratio: float):
    """90-Day Mean Reversion Historical Backtester."""
    hist_api = upstox_client.HistoryApi(get_api_client())
    from_date = (datetime.now(IST) - timedelta(days=130)).strftime("%Y-%m-%d")
    raw = hist_api.get_historical_candle_data1(
        instrument_key=token_key, interval="day",
        to_date=TODAY, from_date=from_date, api_version="2.0"
    ).data.candles

    df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "volume", "oi"])
    df = df.iloc[::-1].reset_index(drop=True)
    df = compute_indicators(df).tail(90).reset_index(drop=True)

    trades = []
    in_pos = False
    entry_p, sl_p, tgt_p, entry_dt = 0.0, 0.0, 0.0, ""

    for i in range(len(df)):
        row = df.iloc[i]
        dt_str = str(row["ts"])[:10]
        if in_pos:
            if row["low"] <= sl_p:
                pnl_pct = ((sl_p - entry_p) / entry_p) * 100
                trades.append({"Entry Date": entry_dt, "Exit Date": dt_str, "Entry": round(entry_p, 2), "Exit": round(sl_p, 2), "Result": "SL HIT 🔴", "PnL %": round(pnl_pct, 2)})
                in_pos = False
            elif row["high"] >= tgt_p:
                pnl_pct = ((tgt_p - entry_p) / entry_p) * 100
                trades.append({"Entry Date": entry_dt, "Exit Date": dt_str, "Entry": round(entry_p, 2), "Exit": round(tgt_p, 2), "Result": "TARGET 🟢", "PnL %": round(pnl_pct, 2)})
                in_pos = False
        else:
            dev = ((row["close"] - row["sma_25"]) / row["sma_25"]) * 100
            if dev <= dev_trig and row["rsi_14"] <= rsi_trig:
                in_pos = True
                entry_p = float(row["close"])
                entry_dt = dt_str
                sl_p = entry_p * (1 - sl_pct / 100)
                tgt_p = entry_p * (1 + (sl_pct * rr_ratio) / 100)

    return pd.DataFrame(trades)
