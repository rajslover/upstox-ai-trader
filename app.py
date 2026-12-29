import time, gzip, json, requests
import streamlit as st
import pandas as pd
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="My AI Algo Trader", page_icon="📈", layout="centered")

for k, v in [("bot_running", False), ("executed_symbols", []), ("logs", [])]:
    if k not in st.session_state: st.session_state[k] = v

if st.session_state.bot_running:
    st_autorefresh(interval=60000, key="market_refresh")

INDICES = {"NIFTY 50": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
STOCKS = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029",
    "HDFCBANK": "NSE_EQ|INE040A01034", "ICICIBANK": "NSE_EQ|INE090A01021",
    "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025",
    "LT": "NSE_EQ|INE018A01030", "AXISBANK": "NSE_EQ|INE238A01034",
    "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010",
    "BAJFINANCE": "NSE_EQ|INE296A01024"
}

@st.cache_data(ttl=3600)
def load_nse_fo():
    u = "".join(["ht", "tps://assets.", "upstox", ".com/market-quote/instruments/exchange/NSE.json.gz"])
    data = json.loads(gzip.decompress(requests.get(u, timeout=15).content))
    return [x for x in data if x.get("segment") == "NSE_FO" and x.get("instrument_type") in ("CE", "PE")]

def get_atm_opt(idx_name, spot, o_type):
    name = "NIFTY" if "NIFTY 50" in idx_name else "BANKNIFTY"
    step = 50 if name == "NIFTY" else 100
    atm = round(spot / step) * step
    opts = [x for x in load_nse_fo() if x.get("name") == name and x.get("strike_price") == atm and x.get("instrument_type") == o_type]
    opts.sort(key=lambda x: x.get("expiry", 0))
    return opts[0] if opts else None

def send_orders(api, qty, prod, tok, tag, sl_p):
    e = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", 0.0, f"{tag}_In", tok, "MARKET", "BUY", 0, 0.0, False), "2.0")
    s = api.place_order(upstox_client.PlaceOrderRequest(qty, prod, "DAY", 0.0, f"{tag}_SL", tok, "SL-M", "SELL", 0, sl_p, False), "2.0")
    return e.data.order_id, s.data.order_id

st.title("📈 Upstox Multi-Segment Algo Trader")
tab1, tab2, tab3 = st.tabs(["🤖 Trading Bot", "🔑 Token Setup", "📜 Trade Logs"])

with tab2:
    st.subheader("Rozana Access Token Generate Karein")
    api_key = st.text_input("Upstox API Key", type="password")
    api_secret = st.text_input("Upstox API Secret", type="password")
    if api_key:
        d = "".join(["ht", "tps://", "api.", "upstox", ".com"])
        q = urlencode({"response_type": "code", "client_id": api_key.strip(), "redirect_uri": "https://127.0.0.1"})
        st.markdown(f"1. [Yahan Click Karke Upstox Login Karein]({d}/v2/login/authorization/dialog?{q})")
    auth_code = st.text_input("URL se mila Auth Code paste karein")
    if st.button("Generate Access Token"):
        if api_key and api_secret and auth_code:
            try:
                res = upstox_client.LoginApi().token("2.0", auth_code.strip(), api_key.strip(), api_secret.strip(), "https://127.0.0.1", "authorization_code")
                st.session_state.access_token = res.access_token
                st.success("✅ Token Generated! Ab 'Trading Bot' tab par jayein.")
            except Exception as e:
                st.error(f"Error: {e}")

with tab1:
    access_token = st.text_input("Upstox Access Token", value=st.session_state.get("access_token", ""), type="password")
    c1, c2 = st.columns(2)
    with c1:
        mode = st.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        capital = st.number_input("Stock Capital (₹)", min_value=5000, value=100000, step=5000)
        risk_pct = st.number_input("Stock Risk/Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
        opt_lots = st.number_input("Index Option Lots", min_value=1, max_value=10, value=1)
    with c2:
        prod_type = st.selectbox("Stock Product", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
        stk_dev = st.number_input("Stock 25-MA Trigger (%)", value=-6.0, step=0.5)
        idx_dev = st.number_input("Index 25-MA Trigger (±%)", value=2.5, step=0.5)
        rsi_low = st.number_input("Oversold RSI (CE/Stock)", value=32.0, step=1.0)

    c3, c4, c5 = st.columns(3)
    rsi_high = c3.number_input("Overbought RSI (PE)", value=68.0, step=1.0)
    sl_pct = c4.number_input("Server SL (%)", min_value=1.0, max_value=30.0, value=5.0, step=0.5)
    max_tr = c5.number_input("Max Orders", min_value=1, max_value=5, value=2)
    st.divider()

    b1, b2 = st.columns(2)
    if b1.button("▶️ START SCANNER", use_container_width=True, type="primary"):
        if not access_token: st.error("Pehle Access Token daalein!")
        else: st.session_state.bot_running = True; st.rerun()
    if b2.button("⏹️ STOP BOT", use_container_width=True):
        st.session_state.bot_running = False; st.rerun()

    if st.session_state.bot_running:
        st.success("🟢 Active: Nifty/BankNifty (CE & PE) + 15 Stocks Scan Ho Rahe Hain")
        ist = pytz.timezone('Asia/Kolkata')
        now_t = datetime.now(ist).strftime("%H:%M:%S")
        to_d = datetime.now(ist).strftime("%Y-%m-%d")
        from_d = (datetime.now(ist) - timedelta(days=60)).strftime("%Y-%m-%d")
        p_code = "D" if "Delivery" in prod_type else "I"

        try:
            cfg = upstox_client.Configuration(); cfg.access_token = access_token.strip()
            client = upstox_client.ApiClient(cfg)
            hist_api, quote_api, order_api = upstox_client.HistoryApi(client), upstox_client.MarketQuoteApi(client), upstox_client.OrderApi(client)

            rows = []
            for sym, t_key in {**INDICES, **STOCKS}.items():
                try:
                    is_idx = sym in INDICES
                    h_res = hist_api.get_historical_candle_data1(t_key, "day", to_d, from_d, "2.0")
                    df = pd.DataFrame(h_res.data.candles, columns=['ts','o','h','l','close','v','oi']).iloc[::-1].reset_index(drop=True)
                    curr = float(list(quote_api.ltp(symbol=t_key, api_version="2.0").data.values())[0].last_price)
                    if len(df) >= 25 and curr > 0:
                        sma25 = float(df['close'].rolling(25).mean().iloc[-1])
                        d = df['close'].diff()
                        rsi14 = float((100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))).iloc[-1])
                        dev = ((curr - sma25) / sma25) * 100
                        sig = "WAIT"
                        if is_idx:
                            if dev <= -abs(idx_dev) and rsi14 <= rsi_low: sig = "BUY CE 🟢"
                            elif dev >= abs(idx_dev) and rsi14 >= rsi_high: sig = "BUY PE 🔴"
                        elif dev <= stk_dev and rsi14 <= rsi_low: sig = "BUY STK 🟢"
                        rows.append({"Symbol": sym, "Token": t_key, "Type": "INDEX" if is_idx else "STOCK", "Spot/LTP": round(curr, 2), "25-MA": round(sma25, 2), "Dev (%)": round(dev, 2), "RSI": round(rsi14, 1), "Status": sig})
                except Exception:
                    pass
                time.sleep(0.1)

            if rows:
                scan_df = pd.DataFrame(rows).sort_values(by="Dev (%)", ascending=True)
                st.dataframe(scan_df.drop(columns=["Token"]), use_container_width=True)
                for _, r in scan_df[scan_df["Status"] != "WAIT"].iterrows():
                    sym, status = r["Symbol"], r["Status"]
                    if len(st.session_state.executed_symbols) >= int(max_tr) or sym in st.session_state.executed_symbols: continue
                    if r["Type"] == "INDEX":
                        o_type = "CE" if "CE" in status else "PE"
                        opt = get_atm_opt(sym, float(r["Spot/LTP"]), o_type)
                        if opt:
                            o_key, o_sym, qty = opt["instrument_key"], opt["trading_symbol"], int(opt["lot_size"]) * int(opt_lots)
                            o_ltp = float(list(quote_api.ltp(symbol=o_key, api_version="2.0").data.values())[0].last_price)
                            sl_p = round(o_ltp * (1 - sl_pct / 100), 1)
                            if mode == "Paper Trading (Safe)":
                                st.session_state.logs.insert(0, f"[{now_t}] [PAPER {o_type}] BUY {o_sym} ({qty}) @ ₹{o_ltp} | SL @ ₹{sl_p}")
                            else:
                                eid, sid = send_orders(order_api, qty, "I", o_key, f"Idx_{o_type}", sl_p)
                                st.session_state.logs.insert(0, f"[{now_t}] [LIVE {o_type}] BUY {o_sym} ({qty}) @ ₹{o_ltp} | ID: {eid} | SL: {sid}")
                            st.session_state.executed_symbols.append(sym)
                    else:
                        ltp_v, t_key = float(r["Spot/LTP"]), r["Token"]
                        sl_pts = ltp_v * (sl_pct / 100)
                        qty, sl_p = max(1, int((capital * (risk_pct / 100)) / sl_pts)), round(ltp_v - sl_pts, 1)
                        if mode == "Paper Trading (Safe)":
                            st.session_state.logs.insert(0, f"[{now_t}] [PAPER STK] BUY {sym} ({qty}) @ ₹{ltp_v} | SL @ ₹{sl_p}")
                        else:
                            eid, sid = send_orders(order_api, qty, p_code, t_key, "Stk", sl_p)
                            st.session_state.logs.insert(0, f"[{now_t}] [LIVE STK] BUY {sym} ({qty}) @ ₹{ltp_v} | ID: {eid} | SL: {sid}")
                        st.session_state.executed_symbols.append(sym)
        except Exception as e:
            st.error(f"Error: {e}")
    else:
        st.info("Bot ruka hua hai. Shuru karne ke liye 'START SCANNER' dabayein.")

with tab3:
    st.subheader("Aaj ke Trades aur Activity")
    for log in st.session_state.logs: st.write(log)
