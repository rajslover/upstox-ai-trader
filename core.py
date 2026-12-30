import os, gzip, json, requests, pytz
import streamlit as st
import upstox_client
from datetime import datetime

IST = pytz.timezone("Asia/Kolkata")
TODAY = datetime.now(IST).strftime("%Y-%m-%d")
TOKEN_FILE = "daily_token.json"

INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029", "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025", "LT": "NSE_EQ|INE018A01030",
    "AXISBANK": "NSE_EQ|INE238A01034", "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010", "BAJFINANCE": "NSE_EQ|INE296A01024",
}

def load_state():
    default = {"date": TODAY, "token": "", "api_key": "", "api_secret": "", "tg_token": "", "tg_chat": ""}
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, "r") as f:
                data = json.load(f)
            if data.get("date") != TODAY:
                data["token"] = ""
            default.update(data)
        except Exception:
            pass
    return default

def save_state(**kwargs):
    data = load_state()
    data["date"] = TODAY
    for k, v in kwargs.items():
        if v is not None:
            data[k] = v
    with open(TOKEN_FILE, "w") as f:
        json.dump(data, f, indent=2)

def send_telegram(msg: str):
    st_data = load_state()
    bot_tok = st.session_state.get("tg_token") or st_data.get("tg_token")
    chat_id = st.session_state.get("tg_chat") or st_data.get("tg_chat")
    if bot_tok and chat_id:
        try:
            tg_domain = "api" + ".telegram.org"
            requests.post(f"https://{tg_domain}/bot{bot_tok.strip()}/sendMessage", json={"chat_id": str(chat_id).strip(), "text": f"🤖 QuantX Pro:\n{msg}"}, timeout=5)
        except Exception:
            pass

def get_api_client(access_token: str = None):
    cfg = upstox_client.Configuration()
    cfg.access_token = (access_token or st.session_state.get("tok", "")).strip()
    cfg.proxy = "http://ktqmcsme:se2y5l4tybos@2.57.20.2:6983"
    return upstox_client.ApiClient(cfg)

    cfg = upstox_client.Configuration()
    cfg.access_token = (access_token or st.session_state.get("tok", "")).strip()
    return upstox_client.ApiClient(cfg)

@st.cache_data(ttl=3600, show_spinner="Downloading NSE F&O Master...")
def cached_fo():
    fo_domain = "assets" + ".upstox.com"
    resp = requests.get(f"https://{fo_domain}/market-quote/instruments/exchange/NSE.json.gz", timeout=25)
    raw = json.loads(gzip.decompress(resp.content))
    return [x for x in raw if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_opt(underlying: str, spot: float, opt_type: str):
    nm = "NIFTY" if "NIFTY 50" in underlying else ("BANKNIFTY" if "BANKNIFTY" in underlying else underlying)
    fo_list = [x for x in cached_fo() if (x.get("name") == nm or x.get("underlying_symbol") == nm) and x.get("instrument_type") == opt_type]
    if not fo_list:
        return None
    strikes = sorted(list({float(x["strike_price"]) for x in fo_list}))
    atm_strike = min(strikes, key=lambda s: abs(s - spot))
    matches = sorted([x for x in fo_list if float(x["strike_price"]) == atm_strike], key=lambda x: x.get("expiry", 0))
    return matches[0] if matches else None

def place_bracket_order(mode, order_api, qty, prod, inst_key, symbol, ltp, sl_price, tgt_price, tag="QX"):
    ts = datetime.now(IST).strftime("%H:%M:%S")
    entry_limit, sl_trigger, sl_limit, tgt_limit = round(ltp * 1.002, 1), round(sl_price, 1), round(sl_price * 0.995, 1), round(tgt_price, 1)
    if mode == "Paper Trading (Safe)":
        log = f"[{ts}] [PAPER] BUY {symbol} ({qty} Qty) | Limit: ₹{entry_limit} | SL: ₹{sl_trigger} | Target: ₹{tgt_limit}"
        send_telegram(log)
        return log
    res_ent = order_api.place_order(upstox_client.PlaceOrderRequest(quantity=int(qty), product=prod, validity="DAY", price=entry_limit, tag=f"{tag}_ENT", instrument_token=inst_key, order_type="LIMIT", transaction_type="BUY", disclosed_quantity=0, trigger_price=0.0, is_amo=False), api_version="2.0")
    res_sl = order_api.place_order(upstox_client.PlaceOrderRequest(quantity=int(qty), product=prod, validity="DAY", price=sl_limit, tag=f"{tag}_SL", instrument_token=inst_key, order_type="SL", transaction_type="SELL", disclosed_quantity=0, trigger_price=sl_trigger, is_amo=False), api_version="2.0")
    res_tgt = order_api.place_order(upstox_client.PlaceOrderRequest(quantity=int(qty), product=prod, validity="DAY", price=tgt_limit, tag=f"{tag}_TGT", instrument_token=inst_key, order_type="LIMIT", transaction_type="SELL", disclosed_quantity=0, trigger_price=0.0, is_amo=False), api_version="2.0")
    log = f"[{ts}] [LIVE] BUY {symbol} ({qty} Qty) @ ₹{entry_limit} | IDs -> Ent:{res_ent.data.order_id} | SL:{res_sl.data.order_id} | Tgt:{res_tgt.data.order_id}"
    send_telegram(log)
    return log

def emergency_exit_all():
    client = get_api_client()
    order_api, port_api, actions = upstox_client.OrderApi(client), upstox_client.PortfolioApi(client), []
    try:
        for o in (order_api.get_order_book(api_version="2.0").data or []):
            if o.status in ("open", "trigger pending", "validation pending"):
                order_api.cancel_order(order_id=o.order_id, api_version="2.0")
                actions.append(f"Cancelled Order {o.order_id} ({o.trading_symbol})")
    except Exception as e:
        actions.append(f"Cancel Book Error: {e}")
    try:
        for p in (port_api.get_positions(api_version="2.0").data or []):
            net_qty = int(p.quantity)
            if net_qty != 0:
                side = "SELL" if net_qty > 0 else "BUY"
                res = order_api.place_order(upstox_client.PlaceOrderRequest(quantity=abs(net_qty), product=p.product, validity="DAY", price=0.0, tag="KILL_SWITCH", instrument_token=p.instrument_token, order_type="MARKET", transaction_type=side, disclosed_quantity=0, trigger_price=0.0, is_amo=False), api_version="2.0")
                actions.append(f"Squared Off {p.trading_symbol} ({side} {abs(net_qty)}) -> ID:{res.data.order_id}")
    except Exception as e:
        actions.append(f"Square-Off Error: {e}")
    st.session_state.bot_running = False
    send_telegram("🚨 KILL-SWITCH TRIGGERED:\n" + ("\n".join(actions) if actions else "No active orders/positions found."))
    return actions

def check_auto_squareoff():
    now_ist = datetime.now(IST)
    if now_ist >= now_ist.replace(hour=15, minute=15, second=0, microsecond=0) and not st.session_state.get("auto_sq_done", False):
        st.session_state.auto_sq_done = True
        actions = emergency_exit_all()
        st.session_state.logs.insert(0, f"[{now_ist.strftime('%H:%M:%S')}] ⏰ AUTO 3:15 PM SQUARE-OFF EXECUTED")
        return actions
    return None

def process_telegram_commands():
    st_data = load_state()
    bot_tok = (st.session_state.get("tg_token") or st_data.get("tg_token") or "").strip()
    auth_chat = str(st.session_state.get("tg_chat") or st_data.get("tg_chat") or "").strip()
    if not bot_tok or not auth_chat:
        return
    tg_host = "api" + ".telegram.org"
    offset = st.session_state.get("tg_offset", 0)
    try:
        res = requests.get(f"https://{tg_host}/bot{bot_tok}/getUpdates?offset={offset}&timeout=2", timeout=5).json()
        for upd in res.get("result", []):
            st.session_state.tg_offset = upd["update_id"] + 1
            msg = upd.get("message", {})
            if str(msg.get("chat", {}).get("id", "")) != auth_chat:
                continue
            cmd = (msg.get("text") or "").strip().lower()
            if cmd == "/status":
                state_str = "RUNNING 🟢" if st.session_state.get("bot_running") else "STOPPED 🔴"
                send_telegram(f"Status: {state_str}\nExecuted Today: {len(st.session_state.get('exec_syms', []))} trades")
            elif cmd == "/balance":
                api_host = "api" + ".upstox.com"
                hdrs = {"accept": "application/json", "Authorization": f"Bearer {st.session_state.get('tok', '').strip()}"}
                eq = requests.get(f"https://{api_host}/v2/user/get-funds-and-margin", headers=hdrs, timeout=8).json().get("data", {}).get("equity", {})
                send_telegram(f"💰 Available Capital: ₹{float(eq.get('available_margin', 0) or 0):,.2f}\n🔒 Used Margin: ₹{float(eq.get('used_margin', 0) or 0):,.2f}")
            elif cmd == "/positions":
                pos = upstox_client.PortfolioApi(get_api_client()).get_positions(api_version="2.0").data or []
                active = [f"{p.trading_symbol}: Qty {p.quantity} | MTM ₹{float(p.pnl or 0):,.2f}" for p in pos if int(p.quantity) != 0]
                send_telegram("📈 Open Positions:\n" + ("\n".join(active) if active else "No active positions."))
            elif cmd == "/start_bot":
                st.session_state.bot_running = True
                send_telegram("▶️ Remote Command: QuantX Pro Engine STARTED!")
            elif cmd == "/stop_bot":
                st.session_state.bot_running = False
                send_telegram("⏹️ Remote Command: QuantX Pro Engine STOPPED!")
            elif cmd == "/kill":
                emergency_exit_all()
    except Exception:
        pass
