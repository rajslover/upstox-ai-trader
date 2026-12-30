import os
import gzip
import json
import requests
import streamlit as st
import upstox_client
from datetime import datetime
import pytz

IST = pytz.timezone("Asia/Kolkata")
TODAY = datetime.now(IST).strftime("%Y-%m-%d")
TOKEN_FILE = "daily_token.json"

INDICES = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANKNIFTY": "NSE_INDEX|Nifty Bank",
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
}

def load_state():
    default = {
        "date": TODAY, "token": "", "api_key": "",
        "api_secret": "", "tg_token": "", "tg_chat": ""
    }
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
            url = f"https://telegram.org{bot_tok.strip()}/sendMessage"
            requests.post(url, json={"chat_id": chat_id.strip(), "text": f"🤖 QuantX Pro:\n{msg}"}, timeout=5)
        except Exception:
            pass

def get_api_client(access_token: str = None):
    tok = (access_token or st.session_state.get("tok", "")).strip()
    cfg = upstox_client.Configuration()
    cfg.access_token = tok
    return upstox_client.ApiClient(cfg)

@st.cache_data(ttl=3600, show_spinner="Downloading NSE F&O Master...")
def cached_fo():
    url = "https://upstox.com"
    resp = requests.get(url, timeout=25)
    raw = json.loads(gzip.decompress(resp.content))
    return [
        x for x in raw
        if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")
    ]

def get_opt(underlying: str, spot: float, opt_type: str):
    nm = "NIFTY" if "NIFTY 50" in underlying else ("BANKNIFTY" if "BANKNIFTY" in underlying else underlying)
    fo_list = [
        x for x in cached_fo()
        if (x.get("name") == nm or x.get("underlying_symbol") == nm)
        and x.get("instrument_type") == opt_type
    ]
    if not fo_list:
        return None
    strikes = sorted(list({float(x["strike_price"]) for x in fo_list}))
    atm_strike = min(strikes, key=lambda s: abs(s - spot))
    matches = [x for x in fo_list if float(x["strike_price"]) == atm_strike]
    matches.sort(key=lambda x: x.get("expiry", 0))
    return matches[0] if matches else None

def place_bracket_order(mode, order_api, qty, prod, inst_key, symbol, ltp, sl_price, tgt_price, tag="QX"):
    ts = datetime.now(IST).strftime("%H:%M:%S")
    # 0.2% buffer on LIMIT entry to ensure fill while protecting against slippage
    entry_limit = round(ltp * 1.002, 1)
    sl_trigger = round(sl_price, 1)
    sl_limit = round(sl_price * 0.995, 1)
    tgt_limit = round(tgt_price, 1)

    if mode == "Paper Trading (Safe)":
        log = (
            f"[{ts}] [PAPER] BUY {symbol} ({qty} Qty) | "
            f"Limit: ₹{entry_limit} | SL: ₹{sl_trigger} | Target: ₹{tgt_limit}"
        )
        send_telegram(log)
        return log

    # Leg 1: LIMIT Entry
    b_entry = upstox_client.PlaceOrderRequest(
        quantity=int(qty), product=prod, validity="DAY", price=entry_limit,
        tag=f"{tag}_ENT", instrument_token=inst_key, order_type="LIMIT",
        transaction_type="BUY", disclosed_quantity=0, trigger_price=0.0, is_amo=False
    )
    res_ent = order_api.place_order(b_entry, api_version="2.0")

    # Leg 2: Server-Side Stop-Loss (SL)
    b_sl = upstox_client.PlaceOrderRequest(
        quantity=int(qty), product=prod, validity="DAY", price=sl_limit,
        tag=f"{tag}_SL", instrument_token=inst_key, order_type="SL",
        transaction_type="SELL", disclosed_quantity=0, trigger_price=sl_trigger, is_amo=False
    )
    res_sl = order_api.place_order(b_sl, api_version="2.0")

    # Leg 3: Target LIMIT Sell
    b_tgt = upstox_client.PlaceOrderRequest(
        quantity=int(qty), product=prod, validity="DAY", price=tgt_limit,
        tag=f"{tag}_TGT", instrument_token=inst_key, order_type="LIMIT",
        transaction_type="SELL", disclosed_quantity=0, trigger_price=0.0, is_amo=False
    )
    res_tgt = order_api.place_order(b_tgt, api_version="2.0")

    log = (
        f"[{ts}] [LIVE] BUY {symbol} ({qty} Qty) @ ₹{entry_limit} | "
        f"IDs -> Ent:{res_ent.data.order_id} | SL:{res_sl.data.order_id} | Tgt:{res_tgt.data.order_id}"
    )
    send_telegram(log)
    return log

def emergency_exit_all():
    """Kill-Switch: Cancels all open orders and squares off all open positions."""
    client = get_api_client()
    order_api = upstox_client.OrderApi(client)
    port_api = upstox_client.PortfolioApi(client)
    actions = []

    # 1. Cancel all open/trigger-pending orders
    try:
        book = order_api.get_order_book(api_version="2.0").data or []
        for o in book:
            if o.status in ("open", "trigger pending", "validation pending"):
                order_api.cancel_order(order_id=o.order_id, api_version="2.0")
                actions.append(f"Cancelled Order {o.order_id} ({o.trading_symbol})")
    except Exception as e:
        actions.append(f"Cancel Book Error: {e}")

    # 2. Square off open positions
    try:
        positions = port_api.get_positions(api_version="2.0").data or []
        for p in positions:
            net_qty = int(p.quantity)
            if net_qty != 0:
                side = "SELL" if net_qty > 0 else "BUY"
                body = upstox_client.PlaceOrderRequest(
                    quantity=abs(net_qty), product=p.product, validity="DAY", price=0.0,
                    tag="KILL_SWITCH", instrument_token=p.instrument_token, order_type="MARKET",
                    transaction_type=side, disclosed_quantity=0, trigger_price=0.0, is_amo=False
                )
                res = order_api.place_order(body, api_version="2.0")
                actions.append(f"Squared Off {p.trading_symbol} ({side} {abs(net_qty)}) -> ID:{res.data.order_id}")
    except Exception as e:
        actions.append(f"Square-Off Error: {e}")

    st.session_state.bot_running = False
    summary = "🚨 KILL-SWITCH TRIGGERED:\n" + ("\n".join(actions) if actions else "No active orders/positions found.")
    send_telegram(summary)
    return actions

def check_auto_squareoff():
    """Automatically triggers emergency exit at or after 3:15 PM IST for intraday safety."""
    now_ist = datetime.now(IST)
    sq_time = now_ist.replace(hour=15, minute=15, second=0, microsecond=0)
    if now_ist >= sq_time and not st.session_state.get("auto_sq_done", False):
        st.session_state.auto_sq_done = True
        actions = emergency_exit_all()
        st.session_state.logs.insert(0, f"[{now_ist.strftime('%H:%M:%S')}] ⏰ AUTO 3:15 PM SQUARE-OFF EXECUTED")
        return actions
    return None
