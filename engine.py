import os, time, gzip, json, requests
import pandas as pd
import numpy as np
import upstox_client
from datetime import datetime, timedelta
import pytz

IST = pytz.timezone('Asia/Kolkata')
T_FILE = "daily_token.json"

INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024"
}

def today_str():
    return datetime.now(IST).strftime("%Y-%m-%d")

def get_saved():
    td = today_str()
    if os.path.exists(T_FILE):
        try:
            d = json.load(open(T_FILE))
            if d.get("date") != td: d["token"] = ""
            return d
        except Exception: pass
    return {"date": td, "token": "", "key": "", "sec": "", "tg_tok": "", "tg_id": ""}

def save_day(tok, k="", s="", tg_t="", tg_i=""):
    old = get_saved()
    json.dump({
        "date": today_str(), "token": tok,
        "key": k or old.get("key", ""), "sec": s or old.get("sec", ""),
        "tg_tok": tg_t if tg_t != "" else old.get("tg_tok", ""),
        "tg_id": tg_i if tg_i != "" else old.get("tg_id", "")
    }, open(T_FILE, "w"))

def send_tg(msg):
    d = get_saved()
    if d.get("tg_tok") and d.get("tg_id"):
        try:
            u = f"https://telegram.org{d['tg_tok']}/sendMessage"
            requests.post(u, json={"chat_id": d["tg_id"], "text": f"QuantX Algo:\n{msg}"}, timeout=5)
        except Exception: pass

def get_clients(tok):
    cfg = upstox_client.Configuration()
    cfg.access_token = tok.strip()
    cl = upstox_client.ApiClient(cfg)
    return (
        upstox_client.HistoryApi(cl),
        upstox_client.MarketQuoteApi(cl),
        upstox_client.OrderApi(cl),
        upstox_client.PortfolioApi(cl),
        upstox_client.UserApi(cl)
    )

def fetch_fo_list():
    u = "".join(["ht", "tps://assets.", "upstox", ".com/market-quote/instruments/exchange/NSE.json.gz"])
    data = json.loads(gzip.decompress(requests.get(u, timeout=20).content))
    return [x for x in data if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_opt(fo_data, idx, spot, otype, offset=0):
    nm = "NIFTY" if "NIFTY 50" in idx else "BANKNIFTY"
    stp = 50 if nm == "NIFTY" else 100
    atm = (round(spot / stp) * stp) + (offset * stp)
    now_ms = int(time.time() * 1000)
    opts = [
        x for x in fo_data
        if (x.get("name") == nm or x.get("underlying_symbol") == nm)
        and float(x.get("strike_price", 0)) == float(atm)
        and x.get("instrument_type") == otype
        and int(x.get("expiry", 0)) >= now_ms
    ]
    opts.sort(key=lambda x: x.get("expiry", 0))
    return opts[0] if opts else None

def compute_metrics(df, curr):
    c = df['close']
    sma25 = float(c.rolling(25).mean().iloc[-1])
    ema9 = float(c.ewm(span=9, adjust=False).mean().iloc[-1])
    ema21 = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    std20 = float(c.rolling(20).std().iloc[-1])
    bb_up = float(c.rolling(20).mean().iloc[-1] + (2 * std20))
    d = c.diff()
    rsi = float((100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))).iloc[-1])
    tr = pd.concat([df['h'] - df['l'], (df['h'] - c.shift()).abs(), (df['l'] - c.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    v_avg = float(df['v'].rolling(10).mean().iloc[-1])
    vol_sp = round(float(df['v'].iloc[-1]) / v_avg, 2) if v_avg > 0 else 1.0
    dev = ((curr - sma25) / sma25) * 100
    return {"sma25": sma25, "ema9": ema9, "ema21": ema21, "bb_up": bb_up, "rsi": rsi, "atr": atr, "vol_sp": vol_sp, "dev": dev}

def place_bracket(mode, api, qty, prod, tok, name, ltpv, sl_pct, tgt_pct, tag):
    slp = round(ltpv * (1 - sl_pct / 100), 1)
    tgtp = round(ltpv * (1 + tgt_pct / 100), 1)
    if mode == "Paper Trading (Safe)":
        m = f"[PAPER] BUY {name} ({qty}) @ Rs.{ltpv} | SL: Rs.{slp} | TGT: Rs.{tgtp}"
        send_tg(m)
        return m
    buy_lim = round(ltpv * 1.005, 1)
    sl_lim = round(slp * 0.99, 1)
    e = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", buy_lim, f"{tag}_In", tok, "LIMIT", "BUY", 0, 0.0, False), "2.0")
    s = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", sl_lim, f"{tag}_SL", tok, "SL", "SELL", 0, slp, False), "2.0")
    t = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", tgtp, f"{tag}_TGT", tok, "LIMIT", "SELL", 0, 0.0, False), "2.0")
    m = f"[LIVE] BUY {name} ({qty}) @ Rs.{buy_lim} | ID:{e.data.order_id} | SL:{s.data.order_id} | TGT:{t.data.order_id}"
    send_tg(m)
    return m

def emergency_exit_all(o_api, p_api):
    try: o_api.cancel_multi_order("2.0")
    except Exception: pass
    cnt = 0
    pos = p_api.get_short_term_positions("2.0").data
    for p in pos:
        if p.quantity != 0:
            side = "SELL" if p.quantity > 0 else "BUY"
            qty = abs(int(p.quantity))
            lim = round(float(p.last_price) * (0.99 if side == "SELL" else 1.01), 1)
            o_api.place_order(upstox_client.PlaceOrderRequest(qty, p.product, "DAY", lim, "PanicExit", p.instrument_token, "LIMIT", side, 0, 0.0, False), "2.0")
            cnt += 1
    send_tg(f"EMERGENCY EXIT: {cnt} positions closed.")
    return cnt
