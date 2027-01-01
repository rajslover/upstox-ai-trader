import os
import gzip
import json
import time
import threading
import requests
import pytz
import streamlit as st
import upstox_client
from datetime import datetime
from breadth_orb_engine import BreadthORBEngine

IST = pytz.timezone("Asia/Kolkata")
TODAY = datetime.now(IST).strftime("%Y-%m-%d")
TOKEN_FILE = "daily_token.json"

p_user = "ktqmcsme"
p_pass = "Rajkumar86"
p_ip = "2.57" + ".20.2"
p_port = "6983"
PROXY_URL = f"http://{p_user}:{p_pass}@{p_ip}:{p_port}"
PROXIES = {"http": PROXY_URL, "https": PROXY_URL}

INDICES = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANKNIFTY": "NSE_INDEX|Nifty Bank",
    "FINNIFTY": "NSE_INDEX|Nifty Fin Service",
    "MIDCPNIFTY": "NSE_INDEX|NIFTY MID SELECT",
    "SENSEX": "BSE_INDEX|SENSEX",
    "BANKEX": "BSE_INDEX|BANKEX",
}

STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018",
    "TCS": "NSE_EQ|INE467B01029",
    "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021",
    "INFY": "NSE_EQ|INE009A01021",
    "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024",
    "ITC": "NSE_EQ|INE154A01025",
    "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034",
    "TATAMOTORS": "NSE_EQ|INE155A01022",
    "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036",
    "MARUTI": "NSE_EQ|INE585B01010",
    "BAJFINANCE": "NSE_EQ|INE296A01024",
    "POWERGRID": "NSE_EQ|INE752E01010",
    "M&MFIN": "NSE_EQ|INE774D01024",
    "BPCL": "NSE_EQ|INE029A01011",
    "CANBK": "NSE_EQ|INE476A01022",
    "COALINDIA": "NSE_EQ|INE522F01014",
    "YESBANK": "NSE_EQ|INE528G01035",
    "VEDL": "NSE_EQ|INE205A01025",
}

MCX_COMMODITIES = {
    "GOLD (MCX)": "MCX_FO|GOLD",
    "SILVER (MCX)": "MCX_FO|SILVER",
    "CRUDE OIL (MCX)": "MCX_FO|CRUDEOIL",
    "NATURAL GAS (MCX)": "MCX_FO|NATURALGAS",
    "COPPER (MCX)": "MCX_FO|COPPER",
}

FOREX_PAIRS = {
    "USD/INR": "NCD_FO|USDINR",
    "EUR/INR": "NCD_FO|EURINR",
    "GBP/INR": "NCD_FO|GBPINR",
    "JPY/INR": "NCD_FO|JPYINR",
}

@st.cache_resource
def get_bg_state():
    return {
        "running": False,
        "auto_sq_done": False,
        "exec_syms": [],
        "logs": [],
        "last_scan": None,
        "params": {},
        "peak_prices": {},
        "orb_active_legs": {},
        "tg_offset": 0,
        "thread_started": False,
    }

def load_state():
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    default = {
        "date": today_str,
        "token": "",
        "api_key": "",
        "api_secret": "",
        "tg_token": "",
        "tg_chat": "",
    }
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, "r") as f:
                data = json.load(f)
            if data.get("date") != today_str:
                data["token"] = ""
            default.update(data)
        except Exception:
            pass
    return default

def save_state(**kwargs):
    data = load_state()
    data["date"] = datetime.now(IST).strftime("%Y-%m-%d")
    for k, v in kwargs.items():
        if v is not None:
            data[k] = v
    with open(TOKEN_FILE, "w") as f:
        json.dump(data, f, indent=2)

def _active_token(access_token: str = None):
    if access_token:
        return access_token.strip()
    bg_tok = get_bg_state().get("token", "").strip()
    if bg_tok:
        return bg_tok
    try:
        if st.session_state.get("tok"):
            return st.session_state.get("tok").strip()
    except Exception:
        pass
    return load_state().get("token", "").strip()

def send_telegram(msg: str):
    st_data = load_state()
    bot_tok = (get_bg_state().get("tg_token") or st_data.get("tg_token", "")).strip()
    chat_id = str(get_bg_state().get("tg_chat") or st_data.get("tg_chat", "")).strip()
    if bot_tok and chat_id:
        try:
            tg_domain = "api" + ".telegram.org"
            url = f"https://{tg_domain}/bot{bot_tok}/sendMessage"
            requests.post(url, json={"chat_id": chat_id, "text": f"QuantX Pro:\n{msg}"}, timeout=5)
        except Exception:
            pass

def get_api_client(access_token: str = None):
    cfg = upstox_client.Configuration()
    cfg.access_token = _active_token(access_token)
    return upstox_client.ApiClient(cfg)

def _upstox_headers(access_token: str = None):
    return {
        "accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {_active_token(access_token)}",
    }

def _build_order(qty, prod, inst_key, side, otype="MARKET", price=0.0, trig=0.0, tag="QX"):
    return {
        "quantity": int(qty),
        "product": prod,
        "validity": "DAY",
        "price": float(price),
        "tag": tag,
        "instrument_token": inst_key,
        "order_type": otype,
        "transaction_type": side,
        "disclosed_quantity": 0,
        "trigger_price": float(trig),
        "is_amo": False,
    }

def _send_proxy_order(payload: dict):
    api_host = "api" + ".upstox.com"
    url = f"https://{api_host}/v2/order/place"
    r = requests.post(url, headers=_upstox_headers(), json=payload, proxies=PROXIES, timeout=15)
    data = r.json()
    if r.status_code != 200 or data.get("status") != "success":
        raise Exception(f"({r.status_code}) {data}")
    return data["data"]["order_id"]

@st.cache_data(ttl=3600, show_spinner="Loading NSE, BSE, MCX & Forex...")
def cached_fo():
    fo_domain = "assets" + ".upstox.com"
    out = []
    targets = [("NSE", "NSE_FO"), ("BSE", "BSE_FO"), ("MCX", "MCX_FO"), ("NSE", "NCD_FO")]
    valid_types = ("CE", "PE", "FUT", "FUTCOM", "FUTCUR")
    for exch, seg in targets:
        try:
            u = f"https://{fo_domain}/market-quote/instruments/exchange/{exch}.json.gz"
            resp = requests.get(u, timeout=25)
            raw = json.loads(gzip.decompress(resp.content))
            out.extend([x for x in raw if x.get("segment") == seg and x.get("instrument_type") in valid_types])
        except Exception:
            pass
    return out

def get_opt(underlying: str, spot: float, opt_type: str):
    nm_map = {
        "NIFTY 50": "NIFTY",
        "NIFTY": "NIFTY",
        "BANKNIFTY": "BANKNIFTY",
        "FINNIFTY": "FINNIFTY",
        "MIDCPNIFTY": "MIDCPNIFTY",
        "SENSEX": "SENSEX",
        "BANKEX": "BANKEX",
    }
    nm = nm_map.get(underlying, underlying)
    fo_list = [
        x for x in cached_fo()
        if (x.get("name") == nm or x.get("underlying_symbol") == nm) and x.get("instrument_type") == opt_type
    ]
    if not fo_list:
        return None
    strikes = sorted(list({float(x["strike_price"]) for x in fo_list}))
    atm = min(strikes, key=lambda s: abs(s - spot))
    matches = sorted([x for x in fo_list if float(x["strike_price"]) == atm], key=lambda x: x.get("expiry", 0))
    return matches[0] if matches else None

def get_nearest_future(underlying: str):
    nm_map = {
        "NIFTY 50": "NIFTY",
        "BANKNIFTY": "BANKNIFTY",
        "FINNIFTY": "FINNIFTY",
        "MIDCPNIFTY": "MIDCPNIFTY",
        "SENSEX": "SENSEX",
        "BANKEX": "BANKEX",
        "GOLD (MCX)": "GOLD",
        "SILVER (MCX)": "SILVER",
        "CRUDE OIL (MCX)": "CRUDEOIL",
        "NATURAL GAS (MCX)": "NATURALGAS",
        "COPPER (MCX)": "COPPER",
        "USD/INR": "USDINR",
        "EUR/INR": "EURINR",
        "GBP/INR": "GBPINR",
        "JPY/INR": "JPYINR",
    }
    nm = nm_map.get(underlying, underlying)
    fut_types = ("FUT", "FUTCOM", "FUTCUR")
    futs = [
        x for x in cached_fo()
        if (x.get("name") == nm or x.get("underlying_symbol") == nm) and x.get("instrument_type") in fut_types
    ]
    if not futs:
        return None
    return sorted(futs, key=lambda x: x.get("expiry", 0))[0]

def place_bracket_order(mode, order_api, qty, prod, inst_key, symbol, ltp, sl_price, tgt_price, tag="QX"):
    ts = datetime.now(IST).strftime("%H:%M:%S")
    sl_trig = round(sl_price, 1)
    sl_lim = round(sl_price * 0.995, 1)
    if mode == "Paper Trading (Safe)":
        log = f"[{ts}] [PAPER] BUY {symbol} ({qty}) @ Rs.{ltp} | SL:{sl_trig} | Tgt:{round(tgt_price, 1)}"
        send_telegram(log)
        return log
    id_ent = _send_proxy_order(_build_order(qty, prod, inst_key, "BUY", "MARKET", 0.0, 0.0, f"{tag}_ENT"))
    time.sleep(1.5)
    id_sl = _send_proxy_order(_build_order(qty, prod, inst_key, "SELL", "SL", sl_lim, sl_trig, f"{tag}_SL"))
    log = f"[{ts}] [LIVE] BUY {symbol} ({qty}) | Ent:{id_ent} | SL:{id_sl} | Tgt:{round(tgt_price, 1)}"
    send_telegram(log)
    return log

def emergency_exit_all():
    bg = get_bg_state()
    api_host = "api" + ".upstox.com"
    hdrs = _upstox_headers()
    actions = []
    pending = ("open", "trigger pending", "validation pending")
    try:
        book = requests.get(f"https://{api_host}/v2/order/retrieve-all", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or []
        for o in book:
            if o.get("status") in pending:
                oid = o["order_id"]
                requests.delete(f"https://{api_host}/v2/order/cancel?order_id={oid}", headers=hdrs, proxies=PROXIES, timeout=10)
                actions.append(f"Cancelled {oid}")
    except Exception as e:
        actions.append(f"Cancel Err: {e}")
    time.sleep(1.0)
    try:
        pos = requests.get(f"https://{api_host}/v2/portfolio/short-term-positions", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or []
        for p in pos:
            net_qty = int(p.get("quantity", 0))
            if net_qty != 0:
                side = "SELL" if net_qty > 0 else "BUY"
                oid = _send_proxy_order(_build_order(abs(net_qty), p["product"], p["instrument_token"], side, "MARKET", 0.0, 0.0, "KILL_SW"))
                actions.append(f"Squared Off {p.get('trading_symbol')} -> {oid}")
    except Exception as e:
        actions.append(f"Square-Off Err: {e}")
    bg["running"] = False
    bg["orb_active_legs"] = {}
    send_telegram("KILL-SWITCH:\n" + ("\n".join(actions) if actions else "No active positions."))
    return actions

def _check_5m_rsi_peak_reversal(ikey: str) -> tuple:
    """Checks 5-minute intraday candles for RSI > 80 overbought hook-down reversal."""
    try:
        import pandas as pd
        hist_api = upstox_client.HistoryApi(get_api_client())
        resp = hist_api.get_intra_day_candle_data(instrument_key=ikey, interval="1minute", api_version="2.0")
        candles = getattr(getattr(resp, "data", None), "candles", None) or []
        if len(candles) < 80:
            return False, 0.0
        df = pd.DataFrame(candles, columns=["ts", "o", "h", "l", "c", "v", "oi"]).iloc[::-1].reset_index(drop=True)
        closes_5m = df["c"].iloc[::5].reset_index(drop=True)
        if len(closes_5m) < 16:
            return False, 0.0
        delta = closes_5m.diff()
        gain = delta.where(delta > 0, 0.0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
        rsi = 100 - (100 / (1 + (gain / loss.replace(0, float("nan")))))
        curr_rsi = float(rsi.iloc[-1])
        prev_rsi = float(rsi.iloc[-2])
        if prev_rsi >= 80.0 and curr_rsi < prev_rsi:
            return True, round(curr_rsi, 1)
        return False, round(curr_rsi, 1)
    except Exception:
        return False, 0.0

def manage_trailing_sl_and_peak_exit():
    """Trails SL upward to lock maximum profit and exits at peak on 5m RSI > 80 reversal."""
    bg = get_bg_state()
    if not bg.get("running") or not str(bg.get("params", {}).get("mode", "")).startswith("Live"):
        return
    api_host = "api" + ".upstox.com"
    hdrs = _upstox_headers()
    trail_gap_pct = float(bg.get("params", {}).get("sl_pct", 1.5)) / 100.0
    peaks = bg.setdefault("peak_prices", {})

    try:
        pos_resp = requests.get(f"https://{api_host}/v2/portfolio/short-term-positions", headers=hdrs, proxies=PROXIES, timeout=10).json()
        positions = [p for p in (pos_resp.get("data") or []) if int(p.get("quantity", 0)) > 0]
        if not positions:
            return

        book_resp = requests.get(f"https://{api_host}/v2/order/retrieve-all", headers=hdrs, proxies=PROXIES, timeout=10).json()
        open_sl_orders = [
            o for o in (book_resp.get("data") or [])
            if o.get("status") in ("trigger pending", "open") and o.get("transaction_type") == "SELL" and "SL" in str(o.get("order_type", ""))
        ]

        for p in positions:
            ikey = p.get("instrument_token")
            sym = p.get("trading_symbol", ikey)
            net_qty = int(p.get("quantity", 0))
            avg_buy = float(p.get("average_price") or p.get("buy_price") or 0.0)
            ltp = float(p.get("last_price") or 0.0)
            if avg_buy <= 0 or ltp <= avg_buy:
                continue

            prev_peak = peaks.get(ikey, avg_buy)
            curr_peak = max(prev_peak, ltp)
            peaks[ikey] = curr_peak
            profit_pct = ((ltp - avg_buy) / avg_buy) * 100.0
            peak_profit_pct = ((curr_peak - avg_buy) / avg_buy) * 100.0

            if profit_pct >= 6.0:
                is_peak_rev, rsi_val = _check_5m_rsi_peak_reversal(ikey)
                if is_peak_rev:
                    for o in open_sl_orders:
                        if o.get("instrument_token") == ikey:
                            requests.delete(f"https://{api_host}/v2/order/cancel?order_id={o['order_id']}", headers=hdrs, proxies=PROXIES, timeout=10)
                    time.sleep(0.5)
                    oid = _send_proxy_order(_build_order(net_qty, p["product"], ikey, "SELL", "MARKET", 0.0, 0.0, "QX_PEAK"))
                    msg = f"[PEAK EXIT] {sym} booked at +{profit_pct:.1f}% (Rs.{ltp}) on 5m RSI({rsi_val}) reversal -> {oid}"
                    bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] {msg}")
                    send_telegram(msg)
                    continue

            if peak_profit_pct < 1.2:
                continue

            new_trig = round(max(avg_buy * 1.002, curr_peak * (1.0 - trail_gap_pct)), 1)
            new_lim = round(new_trig * 0.995, 1)

            for o in open_sl_orders:
                if o.get("instrument_token") == ikey:
                    old_trig = float(o.get("trigger_price") or 0.0)
                    if new_trig > old_trig + 0.15:
                        mod_payload = {
                            "quantity": int(o["quantity"]),
                            "validity": "DAY",
                            "price": new_lim,
                            "order_id": o["order_id"],
                            "order_type": "SL",
                            "disclosed_quantity": 0,
                            "trigger_price": new_trig,
                        }
                        r = requests.put(f"https://{api_host}/v2/order/modify", headers=hdrs, json=mod_payload, proxies=PROXIES, timeout=10)
                        if r.status_code == 200:
                            msg = f"[TRAIL SL] {sym} Peak: Rs.{curr_peak} (+{peak_profit_pct:.1f}%) -> SL raised Rs.{old_trig} -> Rs.{new_trig}"
                            bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] {msg}")
                            send_telegram(msg)
    except Exception as e:
        bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [TRAIL ERR] {e}")

def _get_orb_bg_context():
    """Provides thread-safe token and PROXIES dict to BreadthORBEngine."""
    bg = get_bg_state()
    bg["access_token"] = _active_token()
    bg["PROXIES"] = PROXIES
    return bg

def _fetch_option_ltp(inst_key: str) -> float:
    api_host = "api" + ".upstox.com"
    url = f"https://{api_host}/v2/market-quote/ltp"
    r = requests.get(url, headers=_upstox_headers(), params={"instrument_key": inst_key}, proxies=PROXIES, timeout=8)
    data = r.json().get("data", {})
    for _, item in data.items():
        ltp = float(item.get("last_price") or 0.0)
        if ltp > 0.0:
            return ltp
    return 0.0

def _execute_orb_signal(sig: dict):
    """Selects ATM CE/PE option, enforces global max_trades limit, and places proxy bracket order."""
    bg = get_bg_state()
    params = bg.get("params", {})
    mode = params.get("mode", "Paper Trading (Safe)")
    idx_name = sig["index"]
    opt_type = sig["option_type"]
    spot_ltp = sig["spot_ltp"]
    sym_tag = f"ORB_{idx_name}_{opt_type}"

    exec_list = bg.setdefault("exec_syms", [])
    max_trades = int(params.get("max_trades", 1))

    if len(exec_list) >= max_trades:
        bg["logs"].insert(
            0,
            f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ORB SKIP] Max daily trades ({max_trades}) already reached: {exec_list}",
        )
        return

    if sym_tag in exec_list:
        return

    opt_contract = get_opt(idx_name, spot_ltp, opt_type)
    if not opt_contract:
        bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ORB ERR] ATM {opt_type} contract not found for {idx_name}")
        return

    inst_key = opt_contract["instrument_key"]
    tsym = opt_contract.get("trading_symbol", inst_key)
    lot_size = int(opt_contract.get("lot_size") or (75 if idx_name == "NIFTY" else 30))
    lots = int(params.get("lots", 1))
    qty = lot_size * max(1, lots)

    opt_ltp = _fetch_option_ltp(inst_key)
    if opt_ltp <= 0.0:
        bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ORB ERR] Invalid LTP for {tsym}")
        return

    opt_sl = round(opt_ltp * 0.75, 1)
    opt_tgt = round(opt_ltp * 1.50, 1)

    log_msg = place_bracket_order(
        mode=mode,
        order_api=None,
        qty=qty,
        prod="I",
        inst_key=inst_key,
        symbol=tsym,
        ltp=opt_ltp,
        sl_price=opt_sl,
        tgt_price=opt_tgt,
        tag="QX_ORB",
    )
    exec_list.append(sym_tag)
    bg["logs"].insert(0, f"[ORB 9:30] {log_msg} | Spot SL:{sig['spot_sl']} | Spot Tgt:{sig['spot_target']}")

    bg.setdefault("orb_active_legs", {})[sym_tag] = {
        "index_key": "NSE_INDEX|Nifty 50" if idx_name == "NIFTY" else "NSE_INDEX|Nifty Bank",
        "option_type": opt_type,
        "inst_key": inst_key,
        "symbol": tsym,
        "qty": qty,
        "spot_sl": sig["spot_sl"],
        "spot_target": sig["spot_target"],
        "mode": mode,
    }

def _manage_orb_spot_exits(orb_engine: BreadthORBEngine):
    """Monitors underlying index spot price for Rule 4 opposite-candle SL or 1:2 Target exit."""
    bg = get_bg_state()
    active_legs = bg.get("orb_active_legs") or {}
    if not active_legs:
        return

    api_host = "api" + ".upstox.com"
    hdrs = _upstox_headers()
    tok = _active_token()

    for sym_tag in list(active_legs.keys()):
        leg = active_legs[sym_tag]
        try:
            spot_ltp = orb_engine.fetch_spot_ltp(tok, PROXIES, leg["index_key"])
            opt_type = leg["option_type"]
            hit_sl = (opt_type == "CE" and spot_ltp <= leg["spot_sl"]) or (opt_type == "PE" and spot_ltp >= leg["spot_sl"])
            hit_tgt = (opt_type == "CE" and spot_ltp >= leg["spot_target"]) or (opt_type == "PE" and spot_ltp <= leg["spot_target"])

            if not (hit_sl or hit_tgt):
                continue

            reason = "1:2 TARGET HIT" if hit_tgt else "SPOT SL HIT"
            if leg["mode"] != "Paper Trading (Safe)":
                book = requests.get(f"https://{api_host}/v2/order/retrieve-all", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or []
                for o in book:
                    if o.get("instrument_token") == leg["inst_key"] and o.get("status") in ("trigger pending", "open"):
                        requests.delete(f"https://{api_host}/v2/order/cancel?order_id={o['order_id']}", headers=hdrs, proxies=PROXIES, timeout=10)
                time.sleep(0.5)
                _send_proxy_order(_build_order(leg["qty"], "I", leg["inst_key"], "SELL", "MARKET", 0.0, 0.0, "ORB_EXIT"))

            msg = f"[ORB EXIT - {reason}] {leg['symbol']} squared off at Spot {spot_ltp}"
            bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] {msg}")
            send_telegram(msg)
            del active_legs[sym_tag]
        except Exception as e:
            bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [ORB EXIT ERR] {e}")

def check_auto_squareoff():
    bg = get_bg_state()
    now_ist = datetime.now(IST)
    if now_ist >= now_ist.replace(hour=15, minute=15, second=0, microsecond=0) and not bg.get("auto_sq_done", False):
        bg["auto_sq_done"] = True
        if bg.get("params", {}).get("auto_sq", True):
            res = emergency_exit_all()
            bg["logs"].insert(0, f"[{now_ist.strftime('%H:%M:%S')}] AUTO 3:15 PM SQUARE-OFF: {res}")

def _poll_telegram_commands():
    st_data = load_state()
    bot_tok = (get_bg_state().get("tg_token") or st_data.get("tg_token", "")).strip()
    chat_id = str(get_bg_state().get("tg_chat") or st_data.get("tg_chat", "")).strip()
    if not bot_tok or not chat_id:
        return
    bg = get_bg_state()
    try:
        tg_domain = "api" + ".telegram.org"
        url = f"https://{tg_domain}/bot{bot_tok}/getUpdates"
        resp = requests.get(url, params={"offset": bg.get("tg_offset", 0) + 1, "timeout": 2}, timeout=5).json()
        for upd in resp.get("result") or []:
            bg["tg_offset"] = upd["update_id"]
            msg = upd.get("message", {})
            if str(msg.get("chat", {}).get("id", "")) != chat_id:
                continue
            txt = msg.get("text", "").strip().lower()
            if txt == "/status":
                mode_lbl = bg.get("params", {}).get("orb_engine_mode", "Both (9:30 ORB + Main Scanner)")
                send_telegram(f"Engine: {'RUNNING' if bg.get('running') else 'STOPPED'} | Mode: {mode_lbl} | Trades Today: {bg.get('exec_syms') or []}")
            elif txt == "/start":
                bg["running"] = True
                send_telegram("24/7 Algo Engine STARTED via Telegram.")
            elif txt == "/stop":
                bg["running"] = False
                send_telegram("24/7 Algo Engine STOPPED via Telegram.")
            elif txt == "/kill":
                res = emergency_exit_all()
                send_telegram(f"KILL-SWITCH EXECUTED:\n{res}")
    except Exception:
        pass

def _background_worker():
    import scanner
    bg = get_bg_state()
    orb_engine = BreadthORBEngine(get_bg_state=_get_orb_bg_context, proxies=PROXIES)
    while True:
        try:
            _poll_telegram_commands()
            now_ist = datetime.now(IST)
            if now_ist.hour == 9 and now_ist.minute == 0:
                bg["auto_sq_done"] = False
                bg["exec_syms"] = []
                bg["peak_prices"] = {}
                bg["orb_active_legs"] = {}

            if bg.get("running"):
                tok = _active_token()
                if not tok:
                    bg["logs"].insert(0, f"[{now_ist.strftime('%H:%M:%S')}] [WAIT] No active Upstox token found.")
                else:
                    check_auto_squareoff()
                    manage_trailing_sl_and_peak_exit()
                    _manage_orb_spot_exits(orb_engine)

                    params = bg.get("params", {})
                    engine_mode = params.get("orb_engine_mode", "Both (9:30 ORB + Main Scanner)")
                    max_trades = int(params.get("max_trades", 1))
                    exec_count = len(bg.get("exec_syms") or [])

                    # 1. Run 9:30 AM Breadth + 15m ORB Engine if enabled and under max_trades limit
                    if engine_mode in ("Both (9:30 ORB + Main Scanner)", "Only 9:30 AM Breadth + 15m ORB"):
                        if exec_count < max_trades:
                            for idx_name in ("NIFTY", "BANKNIFTY"):
                                if len(bg.get("exec_syms") or []) >= max_trades:
                                    break
                                orb_sig = orb_engine.check_breakout_signal(index_name=idx_name)
                                if orb_sig.get("status") == "EXECUTE":
                                    _execute_orb_signal(orb_sig)

                    # 2. Run Main Scanner (Triple-Lock / RSI-2) if enabled
                    if engine_mode in ("Both (9:30 ORB + Main Scanner)", "Only Main Scanner (Triple-Lock / RSI-2)"):
                        df = scanner.run_live_scanner(params)
                        if df is not None and not df.empty:
                            bg["last_scan"] = df
                            sigs = df[df["Signal"] != "WAIT"]
                            bg["logs"].insert(
                                0,
                                f"[{now_ist.strftime('%H:%M:%S')}] Scanned {len(df)} instruments | Active Signals: {len(sigs)}",
                            )
        except Exception as e:
            bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [DAEMON ERR] {e}")
        time.sleep(30)

def start_background_daemon():
    bg = get_bg_state()
    if not bg.get("thread_started"):
        bg["thread_started"] = True
        t = threading.Thread(target=_background_worker, daemon=True)
        t.start()
        bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] Background 24/7 Daemon Initialized.")
