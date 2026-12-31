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
        "exec_syms": list(),
        "logs": list(),
        "last_scan": None,
        "params": {},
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
    try:
        if st.session_state.get("tok"):
            return st.session_state.get("tok").strip()
    except Exception:
        pass
    return load_state().get("token", "").strip()


def send_telegram(msg: str):
    st_data = load_state()
    bot_tok = st_data.get("tg_token", "").strip()
    chat_id = str(st_data.get("tg_chat", "")).strip()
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
    out = list()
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
    actions = list()
    pending = ("open", "trigger pending", "validation pending")
    try:
        book = requests.get(f"https://{api_host}/v2/order/retrieve-all", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or list()
        for o in book:
            if o.get("status") in pending:
                oid = o["order_id"]
                requests.delete(f"https://{api_host}/v2/order/cancel?order_id={oid}", headers=hdrs, proxies=PROXIES, timeout=10)
                actions.append(f"Cancelled {oid}")
    except Exception as e:
        actions.append(f"Cancel Err: {e}")
    time.sleep(1.0)
    try:
        pos = requests.get(f"https://{api_host}/v2/portfolio/short-term-positions", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or list()
        for p in pos:
            net_qty = int(p.get("quantity", 0))
            if net_qty != 0:
                side = "SELL" if net_qty > 0 else "BUY"
                oid = _send_proxy_order(_build_order(abs(net_qty), p["product"], p["instrument_token"], side, "MARKET", 0.0, 0.0, "KILL_SW"))
                actions.append(f"Squared Off {p.get('trading_symbol')} -> {oid}")
    except Exception as e:
        actions.append(f"Square-Off Err: {e}")
    bg["running"] = False
    send_telegram("KILL-SWITCH:\n" + ("\n".join(actions) if actions else "No active positions."))
    return actions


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
    bot_tok = st_data.get("tg_token", "").strip()
    chat_id = str(st_data.get("tg_chat", "")).strip()
    if not bot_tok or not chat_id:
        return
    bg = get_bg_state()
    try:
        tg_domain = "api" + ".telegram.org"
        url = f"https://{tg_domain}/bot{bot_tok}/getUpdates"
        resp = requests.get(url, params={"offset": bg.get("tg_offset", 0) + 1, "timeout": 2}, timeout=5).json()
        for upd in resp.get("result", []):
            bg["tg_offset"] = upd["update_id"]
            msg = upd.get("message", {})
            if str(msg.get("chat", {}).get("id", "")) != chat_id:
                continue
            txt = msg.get("text", "").strip().lower()
            if txt == "/status":
                send_telegram(f"Engine: {'RUNNING' if bg.get('running') else 'STOPPED'} | Trades Today: {bg.get('exec_syms', [])}")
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
    while True:
        try:
            _poll_telegram_commands()
            now_ist = datetime.now(IST)
            # Reset daily flags at 09:00 AM IST
            if now_ist.hour == 9 and now_ist.minute == 0:
                bg["auto_sq_done"] = False
                bg["exec_syms"] = []

            if bg.get("running"):
                tok = _active_token()
                if not tok:
                    bg["logs"].insert(0, f"[{now_ist.strftime('%H:%M:%S')}] [WAIT] No active Upstox token found.")
                else:
                    # Check market hours (09:15 to 15:25 IST on weekdays) or MCX/Forex
                    check_auto_squareoff()
                    df = scanner.run_live_scanner(bg.get("params", {}))
                    if df is not None and not df.empty:
                        bg["last_scan"] = df
                        sigs = df[df["Signal"] != "WAIT"]
                        bg["logs"].insert(
                            0,
                            f"[{now_ist.strftime('%H:%M:%S')}] Scanned {len(df)} instruments | Active Signals: {len(sigs)}",
                        )
                    else:
                        bg["logs"].insert(0, f"[{now_ist.strftime('%H:%M:%S')}] Scan returned 0 rows (check market hours/API).")
        except Exception as e:
            bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] [DAEMON ERR] {e}")
        time.sleep(45)


def start_background_daemon():
    bg = get_bg_state()
    if not bg.get("thread_started"):
        bg["thread_started"] = True
        t = threading.Thread(target=_background_worker, daemon=True)
        t.start()
        bg["logs"].insert(0, f"[{datetime.now(IST).strftime('%H:%M:%S')}] Background 24/7 Daemon Initialized.")
