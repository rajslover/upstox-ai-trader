import time
import streamlit as st
import pandas as pd
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="My AI Algo Trader", page_icon="📈", layout="centered")

for k, v in [("bot_running", False), ("executed_symbols", []), ("logs", [])]:
    if k not in st.session_state:
        st.session_state[k] = v

if st.session_state.bot_running:
    st_autorefresh(interval=60000, key="market_refresh")

WATCHLIST = {
    "RELIANCE": "NSE_EQ|INE002A01018", "TCS": "NSE_EQ|INE467B01029",
    "HDFCBANK": "NSE_EQ|INE040A01034", "ICICIBANK": "NSE_EQ|INE090A01021",
    "INFY": "NSE_EQ|INE009A01021", "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024", "ITC": "NSE_EQ|INE154A01025",
    "LT": "NSE_EQ|INE018A01030", "AXISBANK": "NSE_EQ|INE238A01034",
    "TATAMOTORS": "NSE_EQ|INE155A01022", "TATASTEEL": "NSE_EQ|INE081A01020",
    "SUNPHARMA": "NSE_EQ|INE044A01036", "MARUTI": "NSE_EQ|INE585B01010",
    "BAJFINANCE": "NSE_EQ|INE296A01024"
}

st.title("📈 Upstox AI Algo Trader")
tab1, tab2, tab3 = st.tabs(["🤖 Trading Bot", "🔑 Token Setup", "📜 Trade Logs"])

with tab2:
    st.subheader("Rozana Access Token Generate Karein")
    api_key = st.text_input("Upstox API Key", type="password")
    api_secret = st.text_input("Upstox API Secret", type="password")

    if api_key:
        domain = "".join(["ht", "tps://", "api.", "upstox", ".com"])
        endpoint = "/".join(["", "v2", "login", "authorization", "dialog"])
        q = urlencode({"response_type": "code", "client_id": api_key.strip(), "redirect_uri": "https://127.0.0.1"})
        st.markdown(f"1. [Yahan Click Karke Upstox Login Karein]({domain}{endpoint}?{q})")
        st.caption("Login ke baad browser error dikhayega. URL bar se 'code=' ke baad wala hissa copy karein.")

    auth_code = st.text_input("URL se mila Auth Code paste karein")
    if st.button("Generate Access Token"):
        if api_key and api_secret and auth_code:
            try:
                res = upstox_client.LoginApi().token(
                    api_version="2.0", code=auth_code.strip(), client_id=api_key.strip(),
                    client_secret=api_secret.strip(), redirect_uri="https://127.0.0.1",
                    grant_type="authorization_code"
                )
                st.session_state.access_token = res.access_token
                st.success("✅ Token Generated! Ab 'Trading Bot' tab par jayein.")
            except Exception as e:
                st.error(f"Error: {e}")
        else:
            st.warning("API Key, Secret aur Auth Code teeno bharein.")

with tab1:
    st.subheader("Takashi Kotegawa (25-MA Deviation) Multi-Stock Bot")
    access_token = st.text_input("Upstox Access Token", value=st.session_state.get("access_token", ""), type="password")

    c1, c2 = st.columns(2)
    with c1:
        mode = st.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        capital = st.number_input("Total Capital (₹)", min_value=5000, value=100000, step=5000)
        risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
    with c2:
        product_type = st.selectbox("Product Type", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
        deviation_limit = st.number_input("25-MA Deviation Trigger (%)", value=-6.0, step=0.5)
        rsi_limit = st.number_input("Max RSI (14) Trigger", value=32.0, step=1.0)

    c3, c4 = st.columns(2)
    sl_percent = c3.number_input("Server-Side Stop-Loss (%)", min_value=0.5, max_value=15.0, value=2.0, step=0.5)
    max_trades = c4.number_input("Max Auto-Orders Per Session", min_value=1, max_value=5, value=2)
    st.divider()

    b1, b2 = st.columns(2)
    if b1.button("▶️ START MULTI-STOCK BOT", use_container_width=True, type="primary"):
        if not access_token:
            st.error("Pehle Access Token daalein!")
        else:
            st.session_state.bot_running = True
            st.rerun()
    if b2.button("⏹️ STOP BOT", use_container_width=True):
        st.session_state.bot_running = False
        st.rerun()

    if st.session_state.bot_running:
        st.success("🟢 Multi-Stock Scanner Active (15 stocks scan ho rahe hain)")
        ist = pytz.timezone('Asia/Kolkata')
        now_time = datetime.now(ist).strftime("%H:%M:%S")
        to_date = datetime.now(ist).strftime("%Y-%m-%d")
        from_date = (datetime.now(ist) - timedelta(days=60)).strftime("%Y-%m-%d")
        prod_code = "D" if "Delivery" in product_type else "I"

        try:
            cfg = upstox_client.Configuration()
            cfg.access_token = access_token.strip()
            client = upstox_client.ApiClient(cfg)
            hist_api = upstox_client.HistoryApi(client)
            quote_api = upstox_client.MarketQuoteApi(client)
            order_api = upstox_client.OrderApi(client)

            scan_rows = []
            for sym, token_key in WATCHLIST.items():
                try:
                    h_res = hist_api.get_historical_candle_data1(token_key, "day", to_date, from_date, "2.0")
                    df = pd.DataFrame(h_res.data.candles, columns=['ts', 'o', 'h', 'l', 'close', 'v', 'oi']).iloc[::-1].reset_index(drop=True)
                    
                    ltp_res = quote_api.ltp(symbol=token_key, api_version="2.0")
                    curr = float(list(ltp_res.data.values())[0].last_price)

                    if len(df) >= 25 and curr > 0:
                        sma25 = float(df['close'].rolling(25).mean().iloc[-1])
                        delta = df['close'].diff()
                        rsi14 = float((100 - (100 / (1 + (delta.where(delta > 0, 0).rolling(14).mean() / (-delta.where(delta < 0, 0)).rolling(14).mean())))).iloc[-1])
                        dev = ((curr - sma25) / sma25) * 100
                        sl_pts = curr * (sl_percent / 100)
                        qty = max(1, int((capital * (risk_pct / 100)) / sl_pts))
                        sl_trig = round(curr - sl_pts, 1)
                        sig = "BUY SIGNAL 🟢" if (dev <= deviation_limit and rsi14 <= rsi_limit) else "WAIT"
                        scan_rows.append({"Symbol": sym, "Token": token_key, "LTP (₹)": round(curr, 2), "25-MA (₹)": round(sma25, 2), "Deviation (%)": round(dev, 2), "RSI (14)": round(rsi14, 1), "Qty": qty, "SL Price (₹)": sl_trig, "Status": sig})
                except Exception:
                    pass
                time.sleep(0.1)

            if scan_rows:
                scan_df = pd.DataFrame(scan_rows).sort_values(by="Deviation (%)", ascending=True)
                st.dataframe(scan_df.drop(columns=["Token"]), use_container_width=True)

                for _, row in scan_df[scan_df["Status"] == "BUY SIGNAL 🟢"].iterrows():
                    sym, t_key = row["Symbol"], row["Token"]
                    if len(st.session_state.executed_symbols) >= int(max_trades) or sym in st.session_state.executed_symbols:
                        continue
                    qty, sl_p, ltp_v = int(row["Qty"]), float(row["SL Price (₹)"]), float(row["LTP (₹)"])
                    if mode == "Paper Trading (Safe)":
                        st.session_state.logs.insert(0, f"[{now_time}] [PAPER] BUY {sym} ({qty} Qty) @ ₹{ltp_v} | SL @ ₹{sl_p}")
                    else:
                        e_res = order_api.place_order(upstox_client.PlaceOrderRequest(qty, prod_code, "DAY", 0.0, "Kotegawa_Entry", t_key, "MARKET", "BUY", 0, 0.0, False), "2.0")
                        s_res = order_api.place_order(upstox_client.PlaceOrderRequest(qty, prod_code, "DAY", 0.0, "Kotegawa_SL", t_key, "SL-M", "SELL", 0, sl_p, False), "2.0")
                        st.session_state.logs.insert(0, f"[{now_time}] [LIVE] BUY {sym} ({qty}) @ ₹{ltp_v} | Entry: {e_res.data.order_id} | SL: {s_res.data.order_id}")
                    st.session_state.executed_symbols.append(sym)
            else:
                st.warning("Data fetch nahi ho paya. Kripya Access Token check karein.")
        except Exception as e:
            st.error(f"Error: {e}")
    else:
        st.info("Bot ruka hua hai. Shuru karne ke liye 'START MULTI-STOCK BOT' dabayein.")

with tab3:
    st.subheader("Aaj ke Trades aur Activity")
    for log in st.session_state.logs:
        st.write(log)
    if not st.session_state.logs:
        st.caption("Abhi tak koi trade execute nahi hua hai.")
