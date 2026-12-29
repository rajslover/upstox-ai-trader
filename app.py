import time
import streamlit as st
import pandas as pd
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timedelta
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="My AI Algo Trader", page_icon="📈", layout="centered")

if "bot_running" not in st.session_state:
    st.session_state.bot_running = False
if "executed_symbols" not in st.session_state:
    st.session_state.executed_symbols = []
if "logs" not in st.session_state:
    st.session_state.logs = []

if st.session_state.bot_running:
    st_autorefresh(interval=60 * 1000, key="market_refresh")

WATCHLIST = {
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
        query = urlencode({
            "response_type": "code",
            "client_id": api_key.strip(),
            "redirect_uri": "https://127.0.0.1"
        })
        login_url = f"{domain}{endpoint}?{query}"
        st.markdown(f"1. [Yahan Click Karke Upstox Login Karein]({login_url})")
        st.caption("Login ke baad browser error dikhayega. Upar URL bar se 'code=' ke baad wala hissa copy karein.")

    auth_code = st.text_input("URL se mila Auth Code paste karein")
    if st.button("Generate Access Token"):
        if api_key and api_secret and auth_code:
            try:
                api_instance = upstox_client.LoginApi()
                res = api_instance.token(
                    api_version="2.0",
                    code=auth_code.strip(),
                    client_id=api_key.strip(),
                    client_secret=api_secret.strip(),
                    redirect_uri="https://127.0.0.1",
                    grant_type="authorization_code"
                )
                st.session_state.access_token = res.access_token
                st.success("✅ Token Generated! Ab 'Trading Bot' tab par jayein.")
            except Exception as e:
                st.error(f"Error: {e}")
        else:
            st.warning("Kripya API Key, Secret aur Auth Code teeno bharein.")

with tab1:
    st.subheader("Takashi Kotegawa (25-MA Deviation) Multi-Stock Bot")

    access_token = st.text_input(
        "Upstox Access Token",
        value=st.session_state.get("access_token", ""),
        type="password"
    )

    col1, col2 = st.columns(2)
    with col1:
        mode = st.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        capital = st.number_input("Total Capital (₹)", min_value=5000, value=100000, step=5000)
        risk_pct = st.number_input("Risk Per Trade (%)", min_value=0.5, max_value=5.0, value=1.0, step=0.5)
    with col2:
        product_type = st.selectbox("Product Type", ["Delivery (Swing - D)", "Intraday (MIS - I)"])
        deviation_limit = st.number_input("25-MA Deviation Trigger (%)", value=-6.0, step=0.5)
        rsi_limit = st.number_input("Max RSI (14) Trigger", value=32.0, step=1.0)

    col3, col4 = st.columns(2)
    with col3:
        sl_percent = st.number_input("Server-Side Stop-Loss (%)", min_value=0.5, max_value=15.0, value=2.0, step=0.5)
    with col4:
        max_trades = st.number_input("Max Auto-Orders Per Session", min_value=1, max_value=5, value=2)

    st.divider()

    b_col1, b_col2 = st.columns(2)
    with b_col1:
        if st.button("▶️ START MULTI-STOCK BOT", use_container_width=True, type="primary"):
            if not access_token:
                st.error("Pehle Access Token daalein!")
            else:
                st.session_state.bot_running = True
                st.rerun()
    with b_col2:
        if st.button("⏹️ STOP BOT", use_container_width=True):
            st.session_state.bot_running = False
            st.rerun()

    if st.session_state.bot_running:
        st.success("🟢 Multi-Stock Scanner Active (Har 1 minute mein 15 stocks scan ho rahe hain)")

        ist = pytz.timezone('Asia/Kolkata')
        now_time = datetime.now(ist).strftime("%H:%M:%S")
        to_date = datetime.now(ist).strftime("%Y-%m-%d")
        from_date = (datetime.now(ist) - timedelta(days=60)).strftime("%Y-%m-%d")
        prod_code = "D" if "Delivery" in product_type else "I"

        try:
            config = upstox_client.Configuration()
            config.access_token = access_token.strip()
            api_client = upstox_client.ApiClient(config)

            history_api = upstox_client.HistoryApi(api_client)
            quote_api = upstox_client.MarketQuoteApi(api_client)
            order_api = upstox_client.OrderApi(api_client)

            all_keys = ",".join(WATCHLIST.values())
            ltp_res = quote_api.ltp(symbol=all_keys, api_version="2.0")
            ltp_map = {}
            for _, item in ltp_res.data.items():
                ltp_map[item.instrument_token] = float(item.last_price)

            scan_rows = []
            for sym, token_key in WATCHLIST.items():
                hist_res = history_api.get_historical_candle_data1(
                    instrument_key=token_key,
                    interval="day",
                    to_date=to_date,
                    from_date=from_date,
                    api_version="2.0"
                )
                candles = hist_res.data.candles
                df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi'])
                df = df.iloc[::-1].reset_index(drop=True)

                curr_price = ltp_map.get(token_key)
                if len(df) >= 25 and curr_price:
                    df['sma_25'] = df['close'].rolling(25).mean()
                    delta = df['close'].diff()
                    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
                    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
                    df['rsi_14'] = 100 - (100 / (1 + (gain / loss)))

                    sma_25 = float(df['sma_25'].iloc[-1])
                    rsi_14 = float(df['rsi_14'].iloc[-1])
                    deviation = ((curr_price - sma_25) / sma_25) * 100

                    risk_amt = capital * (risk_pct / 100)
                    sl_points = curr_price * (sl_percent / 100)
                    qty = max(1, int(risk_amt / sl_points))
                    sl_trigger = round(curr_price - sl_points, 1)

                    signal = "BUY SIGNAL 🟢" if (deviation <= deviation_limit and rsi_14 <= rsi_limit) else "WAIT"

                    scan_rows.append({
                        "Symbol": sym,
                        "Token": token_key,
                        "LTP (₹)": round(curr_price, 2),
                        "25-MA (₹)": round(sma_25, 2),
                        "Deviation (%)": round(deviation, 2),
                        "RSI (14)": round(rsi_14, 1),
                        "Qty": qty,
                        "SL Price (₹)": sl_trigger,
                        "Status": signal
                    })
                time.sleep(0.08)

            if scan_rows:
                scan_df = pd.DataFrame(scan_rows).sort_values(by="Deviation (%)", ascending=True)
                st.dataframe(scan_df.drop(columns=["Token"]), use_container_width=True)

                matches = scan_df[scan_df["Status"] == "BUY SIGNAL 🟢"]
                for _, row in matches.iterrows():
                    sym = row["Symbol"]
                    token_key = row["Token"]
                    if len(st.session_state.executed_symbols) >= int(max_trades):
                        break
                    if sym in st.session_state.executed_symbols:
                        continue

                    qty = int(row["Qty"])
                    sl_price = float(row["SL Price (₹)"])
                    ltp_val = float(row["LTP (₹)"])

                    if mode == "Paper Trading (Safe)":
                        msg = f"[{now_time}] [PAPER] BUY {sym} ({qty} Qty) @ ₹{ltp_val} | Server SL @ ₹{sl_price} (Dev: {row['Deviation (%)']}%)"
                        st.session_state.logs.insert(0, msg)
                        st.session_state.executed_symbols.append(sym)
                    else:
                        entry_body = upstox_client.PlaceOrderRequest(
                            quantity=qty,
                            product=prod_code,
                            validity="DAY",
                            price=0.0,
                            tag="Kotegawa_Entry",
                            instrument_token=token_key,
                            order_type="MARKET",
                            transaction_type="BUY",
                            disclosed_quantity=0,
                            trigger_price=0.0,
                            is_amo=False
                        )
                        entry_res = order_api.place_order(entry_body, api_version="2.0")

                        sl_body = upstox_client.PlaceOrderRequest(
                            quantity=qty,
                            product=prod_code,
                            validity="DAY",
                            price=0.0,
