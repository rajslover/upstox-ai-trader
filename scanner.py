import time
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import core, optchain

def analyze_symbol(df, curr, is_i, strat, s_dev, i_dev, r_low, r_high, sl_pct, use_atr):
    c = df['close']
    sma25 = float(c.rolling(25).mean().iloc[-1])
    ema9 = float(c.ewm(span=9, adjust=False).mean().iloc[-1])
    ema21 = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    bb_up = float(c.rolling(20).mean().iloc[-1] + (2 * float(c.rolling(20).std().iloc[-1])))
    d = c.diff()
    rsi = float((100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))).iloc[-1])
    tr = pd.concat([df['h'] - df['l'], (df['h'] - c.shift()).abs(), (df['l'] - c.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    v_avg = float(df['v'].rolling(10).mean().iloc[-1])
    vol_sp = round(float(df['v'].iloc[-1]) / v_avg, 2) if v_avg > 0 else 1.0
    dev = ((curr - sma25) / sma25) * 100
    sc, sig = 0, "WAIT"
    if strat in ("Hybrid AI (Best)", "Mean Reversion (25-MA + RSI)"):
        if is_i and dev <= -abs(i_dev) and rsi <= r_low:
            sig, sc = "BUY CE", min(100, int(55 + abs(dev)*8 + (r_low - rsi)*1.5))
        elif is_i and dev >= abs(i_dev) and rsi >= r_high:
            sig, sc = "BUY PE", min(100, int(55 + abs(dev)*8 + (rsi - r_high)*1.5))
        elif not is_i and dev <= s_dev and rsi <= r_low:
            sig, sc = "BUY STK", min(100, int(55 + abs(dev)*5 + (r_low - rsi)*1.5))
    if sig == "WAIT" and strat in ("Hybrid AI (Best)", "Momentum Breakout (EMA + BB)"):
        if not is_i and curr > ema9 > ema21 and curr >= bb_up and vol_sp >= 1.2:
            sig, sc = "BUY BRK", min(100, int(60 + vol_sp*12))
        elif is_i and curr > ema9 > ema21 and rsi > 58:
            sig, sc = "BUY CE", 70
    eff_sl = max(1.0, min(25.0, round((atr / curr) * 100 * 1.5, 1) if use_atr else sl_pct))
    return {"LTP": round(curr, 2), "25-MA": round(sma25, 2), "Dev%": round(dev, 2), "RSI": round(rsi, 1), "ATR": round(atr, 1), "Vol": f"{vol_sp}x", "SL%": eff_sl, "AI Score": sc, "Signal": sig}

def run_scan(cfg):
    now_dt = datetime.now(core.IST)
    now_t = now_dt.strftime("%H:%M:%S")
    today = core.today_str()
    from_d = (now_dt - timedelta(days=65)).strftime("%Y-%m-%d")
    p_code = "D" if "Delivery" in cfg["ptype"] else "I"
    h_api, q_api, o_api, p_api, _ = core.get_clients(st.session_state.tok)
    if cfg["guard"] and cfg["mode"] == "Live Trading (Real Money)":
        if now_dt.hour == 15 and now_dt.minute >= 15:
            c = core.emergency_exit_all(o_api, p_api)
            st.session_state.bot_running = False
            st.warning(f"3:15 PM Auto Square-Off! {c} positions closed.")
            return
        if now_dt.hour < 9 or (now_dt.hour == 9 and now_dt.minute < 16) or now_dt.hour >= 15:
            st.info(f"Market Guard ({now_t} IST): Orders 9:16 AM - 3:00 PM hi lagenge.")
            return
    rows = []
    for sym, tk in {**core.INDICES, **core.STOCKS}.items():
        try:
            is_i = sym in core.INDICES
            candles = h_api.get_historical_candle_data1(tk, "day", today, from_d, "2.0").data.candles
            df = pd.DataFrame(candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
            curr = float(list(q_api.ltp(symbol=tk, api_version="2.0").data.values())[0].last_price)
            if len(df) >= 26 and curr > 0:
                res = analyze_symbol(df, curr, is_i, cfg["strat"], cfg["s_dev"], cfg["i_dev"], cfg["r_low"], cfg["r_high"], cfg["sl_pct"], cfg["use_atr"])
                if is_i and res["Signal"] != "WAIT" and cfg.get("use_pcr"):
                                        oc_key = "NIFTY" if "NIFTY 50" in sym else "BANKNIFTY"
                    oc = optchain.get_option_chain_data(st.session_state.tok, oc_key, 6)

                    if oc:
                        if "CE" in res["Signal"] and oc["pcr"] < 1.05:
                            res["Signal"] = f"WAIT (PCR {oc['pcr']})"
                        elif "PE" in res["Signal"] and oc["pcr"] > 0.95:
                            res["Signal"] = f"WAIT (PCR {oc['pcr']})"
                rows.append({"Symbol": sym, "Token": tk, "Type": "INDEX" if is_i else "STOCK", **res})
        except Exception:
            pass
        time.sleep(0.06)
    if not rows:
        st.error("Data nahi mila. Token Setup tab se naya token banayein.")
        return
    sdf = pd.DataFrame(rows).sort_values(by=["AI Score", "Dev%"], ascending=[False, True])
    for _, r in sdf[(~sdf["Signal"].str.startswith("WAIT")) & (sdf["AI Score"] >= cfg["min_sc"])].iterrows():
        sym, st_txt = r["Symbol"], r["Signal"]
        if len(st.session_state.exec_syms) >= int(cfg["max_tr"]) or sym in st.session_state.exec_syms:
            continue
        try:
            eff_sl = float(r["SL%"])
            if r["Type"] == "INDEX":
                opt = core.get_opt(sym, float(r["LTP"]), "CE" if "CE" in st_txt else "PE", cfg["s_off"])
                if opt:
                    ok, osym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(cfg["lots"])
                    oltp = float(list(q_api.ltp(symbol=ok, api_version="2.0").data.values())[0].last_price)
                    msg = core.place_bracket(cfg["mode"], o_api, qty, "I", ok, osym, oltp, eff_sl, cfg["tgt_pct"], "IdxOpt")
                    st.session_state.logs.insert(0, f"[{now_t}] {msg}")
                    st.session_state.exec_syms.append(sym)
            else:
                ltpv, tk = float(r["LTP"]), r["Token"]
                qty = max(1, int((cfg["cap"] * (cfg["rsk"] / 100)) / (ltpv * (eff_sl / 100))))
                msg = core.place_bracket(cfg["mode"], o_api, qty, p_code, tk, sym, ltpv, eff_sl, cfg["tgt_pct"], "Stk")
                st.session_state.logs.insert(0, f"[{now_t}] {msg}")
                st.session_state.exec_syms.append(sym)
        except Exception as oe:
            st.error(f"Order Error ({sym}): {oe}")
    if st.session_state.logs:
        st.subheader("Executed Bracket Orders")
        for lg in st.session_state.logs[:5]:
            st.info(lg)
    st.dataframe(sdf.drop(columns=["Token"]), use_container_width=True)

def run_backtest(tk, s_dev, r_low, sl_pct, tgt_pct):
    h_api, _, _, _, _ = core.get_clients(st.session_state.tok)
    from_d = (datetime.now(core.IST) - timedelta(days=90)).strftime("%Y-%m-%d")
    candles = h_api.get_historical_candle_data1(tk, "day", core.today_str(), from_d, "2.0").data.candles
    df = pd.DataFrame(candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
    df['sma25'] = df['close'].rolling(25).mean()
    d = df['close'].diff()
    df['rsi'] = 100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))
    tr_l = []
    for i in range(25, len(df) - 1):
        dev = ((df['close'].iloc[i] - df['sma25'].iloc[i]) / df['sma25'].iloc[i]) * 100
        if dev <= s_dev and df['rsi'].iloc[i] <= r_low:
            en = df['close'].iloc[i]
            if df['l'].iloc[i+1] <= en * (1 - sl_pct / 100):
                tr_l.append(-sl_pct)
            elif df['h'].iloc[i+1] >= en * (1 + tgt_pct / 100):
                tr_l.append(tgt_pct)
            else:
                tr_l.append(((df['close'].iloc[i+1] - en) / en) * 100)
    return tr_l
