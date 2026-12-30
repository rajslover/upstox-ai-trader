import os, gzip, json, time, threading, requests, pytz
import streamlit as st
import upstox_client
from datetime import datetime

IST = pytz.timezone("Asia/Kolkata")
TODAY = datetime.now(IST).strftime("%Y-%m-%d")
TOKEN_FILE = "daily_token.json"

p_user, p_pass, p_ip, p_port = "ktqmcsme", "Rajkumar86", "2.57" + ".20.2", "6983"
PROXY_URL = f"http://{p_user}:{p_pass}@{p_ip}:{p_port}"
PROXIES = {"http": PROXY_URL, "https": PROXY_URL}

INDICES = {
    "NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank",
    "FINNIFTY": "NSE_INDEX|Nifty Fin Service", "MIDCPNIFTY": "NSE_INDEX|NIFTY MID SELECT",
    "SENSEX": "BSE_INDEX|SENSEX", "BANKEX": "BSE_INDEX|BANKEX",
}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024",
}

@st.cache_resource
def get_bg_state():
    return {"running": False, "auto_sq_done": False, "exec_syms": list(), "logs": list(), "last_scan": None, "params": {}, "tg_offset": 0, "thread_started": False}

def load_state():
    today_str = datetime.now(IST).strftime("%Y-%m-%d")
    default = {"date": today_str, "token": "", "api_key": "", "api_secret": "", "tg_token": "", "tg_chat": ""}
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
            requests.post(f"https://{tg_domain}/bot{bot_tok}/sendMessage", json={"chat_id": chat_id, "text": f"🤖 QuantX Pro:\n{msg}"}, timeout=5)
        except Exception:
            pass

def get_api_client(access_token: str = None):
    cfg = upstox_client.Configuration()
    cfg.access_token = _active_token(access_token)
    return upstox_client.ApiClient(cfg)

def _upstox_headers(access_token: str = None):
    return {"accept": "application/json", "Content-Type": "application/json", "Authorization": f"Bearer {_active_token(access_token)}"}

def _send_proxy_order(payload: dict):
    api_host = "api" + ".upstox.com"
    r = requests.post(f"https://{api_host}/v2/order/place", headers=_upstox_headers(), json=payload, proxies=PROXIES, timeout=15)
    data = r.json()
    if r.status_code != 200 or data.get("status") != "success":
        raise Exception(f"({r.status_code}) {data}")
    return data["data"]["order_id"]

@st.cache_data(ttl=3600, show_spinner="Downloading NSE & BSE F&O Masters...")
def cached_fo():
    fo_domain = "assets" + ".upstox.com"
    out = list()
    for exch, seg in [("NSE", "NSE_FO"), ("BSE", "BSE_FO")]:
        try:
            resp = requests.get(f"https://{fo_domain}/market-quote/instruments/exchange/{exch}.json.gz", timeout=25)
            raw = json.loads(gzip.decompress(resp.content))
            out.extend([x for x in raw if x.get("segment") == seg and x.get("instrument_type") in ("CE", "PE")])
        except Exception:
            pass
    return out

def get_opt(underlying: str, spot: float, opt_type: str):
    nm_map = {"NIFTY 50": "NIFTY", "BANKNIFTY": "BANKNIFTY", "FINNIFTY": "FINNIFTY", "MIDCPNIFTY": "MIDCPNIFTY", "SENSEX": "SENSEX", "BANKEX": "BANKEX"}
    nm = nm_map.get(underlying, underlying)
    fo_list = [x for x in cached_fo() if (x.get("name") == nm or x.get("underlying_symbol") == nm) and x.get("instrument_type") == opt_type]
    if not fo_list:
        return None
    strikes = sorted(list({float(x["strike_price"]) for x in fo_list}))
    atm_strike = min(strikes, key=lambda s: abs(s - spot))
    matches = sorted([x for x in fo_list if float(x["strike_price"]) == atm_strike], key=lambda x: x.get("expiry", 0))
    return matches[0] if matches else None

def place_bracket_order(mode, order_api, qty, prod, inst_key, symbol, ltp, sl_price, tgt_price, tag="QX"):
    ts = datetime.now(IST).strftime("%H:%M:%S")
    sl_trigger, sl_limit = round(sl_price, 1), round(sl_price * 0.995, 1)
    if mode == "Paper Trading (Safe)":
        log = f"[{ts}] [PAPER] BUY {symbol} ({qty} Qty) @ ₹{ltp} | SL: ₹{sl_trigger} | Tgt: ₹{round(tgt_price, 1)}"
        send_telegram(log)
        return log
    base = {"quantity": int(qty), "product": prod, "validity": "DAY", "instrument_token": inst_key, "disclosed_quantity": 0, "is_amo": False}
    id_ent = _send_proxy_order({**base, "price": 0.0, "tag": f"{tag}_ENT", "order_type": "MARKET", "transaction_type": "BUY", "trigger_price": 0.0})
    time.sleep(1.5)
    id_sl = _send_proxy_order({**base, "price": sl_limit, "tag": f"{tag}_SL", "order_type": "SL", "transaction_type": "SELL", "trigger_price": sl_trigger})
    log = f"[{ts}] [LIVE] BUY {symbol} ({qty} Qty) @ MKT | IDs -> Ent:{id_ent} | SL:{id_sl} | Tgt:₹{round(tgt_price, 1)}"
    send_telegram(log)
    return log

def emergency_exit_all():
    bg = get_bg_state()
    api_host = "api" + ".upstox.com"
    hdrs = _upstox_headers()
    actions = list()
    try:
        book = requests.get(f"https://{api_host}/v2/order/retrieve-all", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or list()
        for o in book:
            if o.get("status") in ("open", "trigger pending", "validation pending"):
                oid = o["order_id"]
                requests.delete(f"https://{api_host}/v2/order/cancel?order_id={oid}", headers=hdrs, proxies=PROXIES, timeout=10)
                actions.append(f"Cancelled Order {oid} ({o.get('trading_symbol')})")
    except Exception as e:
        actions.append(f"Cancel Book Error: {e}")
    time.sleep(1.0)
    try:
        pos = requests.get(f"https://{api_host}/v2/portfolio/short-term-positions", headers=hdrs, proxies=PROXIES, timeout=10).json().get("data") or list()
        for p in pos:
            net_qty = int(p.get("quantity", 0))
            if net_qty != 0:
                side = "SELL" if net_qty > 0 else "BUY"
                oid = _send_proxy_order({"quantity": abs(net_qty), "product": p["product"], "validity": "DAY", "price": 0.0, "tag": "KILL_SWITCH", "instrument_token": p["instrument_token"], "order_type": "MARKET", "transaction_type": side, "disclosed_quantity": 0, "trigger_price": 0.0, "is_amo": False})
                actions.append(f"Squared Off {p.get('trading_symbol')} ({side} {abs(net_qty)}) -> ID:{oid}")
    except Exception as e:
        actions.append(f"Square-Off Error: {e}")
    bg["running"] = False
    send_telegram("🚨 KILL-SWITCH TRIGGERED:\n" + ("\n".join(actions) if actions else "No active orders/positions found."))
    return actions

def check_auto_squareoff():
    bg = get_bg_state()
    now_ist = datetime.now(IST)
    if now_ist >= now_ist.replace(hour=15, minute=15, second=0, microsecond=0) and not bg.get("auto_sq_done", False):
        bg["auto_sq_done"] = True
        actions = emergency_exit_all()
        bg["logs"].insert(0, f"[{now_ist.strftime('%H:%M:%S')}] ⏰ AUTO 3:15 PM SQUARE-OFF EXECUTED")
        return actions
    return None

def process_telegram_commands():
    bg = get_bg_state()
    st_data = load_state()
    bot_tok = st_data.get("tg_token", "").strip()
    auth_chat = str(st_data.get("tg_chat", "")).strip()
    if not bot_tok or not auth_chat:
        return
    tg_host = "api" + ".telegram.org"
    offset = bg.get("tg_offset", 0)
    try:
        res = requests.get(f"https://{tg_host}/bot{bot_tok}/getUpdates?offset={offset}&timeout=2", timeout=5).json()
        for upd in res.get("result", list()):
            bg["tg_offset"] = upd["update_id"] + 1
            msg = upd.get("message", {})
            if str(msg.get("chat", {}).get("id", "")) != auth_chat:
                continue
            cmd = (msg.get("text") or "").strip().lower()
            if cmd == "/status":
                send_telegram(f"Status: {'RUNNING 🟢 (24/7 BG)' if bg.get('running') else 'STOPPED 🔴'}\nTrades Today: {len(bg.get('exec_syms', list()))}")
            elif cmd == "/balance":
                api_host = "api" + ".upstox.com"
                eq = requests.get(f"https://{api_host}/v2/user/get-funds-and-margin", headers=_upstox_headers(), timeout=8).json().get("data", {}).get("equity", {})
                send_telegram(f"💰 Available: ₹{float(eq.get('available_margin', 0) or 0):,.2f}\n🔒 Used: ₹{float(eq.get('used_margin', 0) or 0):,.2f}")
            elif cmd == "/positions":
                pos = upstox_client.PortfolioApi(get_api_client()).get_positions(api_version="2.0").data or list()
                active = [f"{p.trading_symbol}: {p.quantity} | ₹{float(p.pnl or 0):,.2f}" for p in pos if int(p.quantity) != 0]
                send_telegram("📈 Positions:\n" + ("\n".join(active) if active else "None"))
            elif cmd == "/start_bot":
                bg["running"] = True
                send_telegram("▶️ QuantX Pro 24/7 BG Engine STARTED!")
            elif cmd == "/stop_bot":
                bg["running"] = False
                send_telegram("⏹️ QuantX Pro 24/7 BG Engine STOPPED!")
            elif cmd == "/kill":
                emergency_exit_all()
    except Exception:
        pass

def start_background_daemon():
    bg = get_bg_state()
    if bg.get("thread_started"):
        return
    bg["thread_started"] = True
    def _loop():
        from scanner import run_live_scanner
        last_scan_ts = 0
        while True:
            try:
                process_telegram_commands()
                if bg.get("running") and _active_token():
                    if time.time() - last_scan_ts >= 60:
                        last_scan_ts = time.time()
                        p = bg.get("params", {})
                        if p.get("auto_sq") and p.get("mode") == "Live Trading (Real Money)":
                            check_auto_squareoff()
                        df = run_live_scanner(p)
                        if df is not None and not df.empty:
                            bg["last_scan"] = df
            except Exception as e:
                bg["logs"].insert(0, f"[BG ERR] {e}")
            time.sleep(10)
    threading.Thread(target=_loop, daemon=True).start()
