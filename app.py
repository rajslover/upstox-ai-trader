import streamlit as st
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
import upstox_client
from streamlit_autorefresh import st_autorefresh
from datetime import datetime
from urllib.parse import urlencode
import pytz

st.set_page_config(page_title="My AI Algo Trader", page_icon="📈", layout="centered")

if "bot_running" not in st.session_state:
    st.session_state.bot_running = False
if "position" not in st.session_state:
    st.session_state.position = None
if "entry_price" not in st.session_state:
    st.session_state.entry_price = 0.0
if "logs" not in st.session_state:
    st.session_state.logs = []

if st.session_state.bot_running:
    st_autorefresh(interval=60 * 1000, key="market_refresh")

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
    access_token = st.text_input(
        "Upstox Access Token",
        value=st.session_state.get("access_token", ""),
        type="password"
    )

    col1, col2 = st.columns(2)
    with col1:
        mode = st.selectbox("Trading Mode", ["Paper Trading (Safe)", "Live Trading (Real Money)"])
        segment = st.selectbox("Segment", ["Stocks (Equity)", "Nifty/BankNifty Options", "Futures / MCX"])
    with col2:
        instrument_key = st.text_input("Instrument Key", value="NSE_EQ|INE002A01018")
        quantity = st.number_input("Quantity / Lot Size", min_value=1, value=1)

    col3, col4 = st.columns(2)
    with col3:
        sl_percent = st.number_input("Stop-Loss (%)", min_value=0.1, max_value=20.0, value=1.0, step=0.1)
    with col4:
        target_percent = st.number_input("Target (%)", min_value=0.1, max_value=50.0, value=2.0, step=0.1)

    st.divider()

    b_col1, b_col2 = st.columns(2)
    with b_col1:
        if st.button("▶️ START AI BOT", use_container_width=True, type="primary"):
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
        st.success("🟢 AI Bot Active Hai (Har 1 minute mein market scan ho raha hai)")

        ist = pytz.timezone('Asia/Kolkata')
        now_time = datetime.now(ist).strftime("%H:%M:%S")

        try:
            config = upstox_client.Configuration()
            config.access_token = access_token.strip()
            history_api = upstox_client.HistoryApi(upstox_client.ApiClient(config))
            order_api = upstox_client.OrderApi(upstox_client.ApiClient(config))

            res = history_api.get_intra_day_candle_data(
                instrument_key=instrument_key.strip(),
                interval="1minute",
                api_version="2.0"
            )
            candles = res.data.candles
            df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'oi'])
            df = df.iloc[::-1].reset_index(drop=True)

            if len(df) > 20:
                df['return'] = df['close'].pct_change()
                df['sma_5'] = df['close'].rolling(5).mean()
                df['sma_15'] = df['close'].rolling(15).mean()
                df['volatility'] = df['high'] - df['low']
                df['target'] = (df['close'].shift(-1) > df['close']).astype(int)
                df.dropna(inplace=True)

                features = ['return', 'sma_5', 'sma_15', 'volatility', 'volume']
                model = RandomForestClassifier(n_estimators=100, random_state=42)
                model.fit(df[features][:-1], df['target'][:-1])

                latest = df[features].iloc[-1:]
                signal = model.predict(latest)[0]
                conf = max(model.predict_proba(latest)[0]) * 100
                curr_price = df['close'].iloc[-1]

                m1, m2, m3 = st.columns(3)
                m1.metric("Live Price", f"₹{curr_price:.2f}")
                m2.metric("AI Signal", "BUY 🟢" if signal == 1 else "SELL 🔴")
                m3.metric("Confidence", f"{conf:.1f}%")

                def execute_trade(action, reason):
                    if mode == "Paper Trading (Safe)":
                        msg = f"[{now_time}] [PAPER] {action} @ ₹{curr_price:.2f} ({reason})"
                        st.session_state.logs.insert(0, msg)
                    else:
                        body = upstox_client.PlaceOrderRequest(
                            quantity=int(quantity), product="I", validity="DAY", price=0.0,
                            tag="AI_WebApp", instrument_token=instrument_key.strip(), order_type="MARKET",
                            transaction_type=action, disclosed_quantity=0, trigger_price=0.0, is_amo=False
                        )
                        order_res = order_api.place_order(body, api_version="2.0")
                        msg = f"[{now_time}] [LIVE] {action} @ ₹{curr_price:.2f} | ID: {order_res.data.order_id} ({reason})"
                        st.session_state.logs.insert(0, msg)

                if st.session_state.position == "LONG":
                    pnl_pct = ((curr_price - st.session_state.entry_price) / st.session_state.entry_price) * 100
                    if pnl_pct <= -sl_percent:
                        execute_trade("SELL", "Stop-Loss Hit")
                        st.session_state.position = None
                    elif pnl_pct >= target_percent:
                        execute_trade("SELL", "Target Hit")
                        st.session_state.position = None

                if conf > 60 and st.session_state.position is None:
                    if signal == 1:
                        execute_trade("BUY", f"AI Conf {conf:.1f}%")
                        st.session_state.position = "LONG"
                        st.session_state.entry_price = curr_price
            else:
                st.info("Market data load ho raha hai (kam se kam 20 candles chahiye)...")

        except Exception as e:
            st.error(f"Error: {e}")
    else:
        st.info("Bot abhi ruka hua hai. Shuru karne ke liye 'START AI BOT' dabayein.")

with tab3:
    st.subheader("Aaj ke Trades aur Activity")
    if st.session_state.logs:
        for log in st.session_state.logs:
            st.write(log)
    else:
        st.caption("Abhi tak koi trade execute nahi hua hai.")
