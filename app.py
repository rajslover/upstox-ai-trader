import streamlit as st
import core
import views

st.set_page_config(
    page_title="QuantX Pro | AI Algo Trading Suite",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

core.start_background_daemon()
views.render()

st.markdown("---")
st.subheader("🎯 Active Strategy Engine Control")

bg = core.get_bg_state()
params = bg.setdefault("params", {})

col1, col2 = st.columns([2, 1])
with col1:
    engine_choice = st.selectbox(
        "आज कौन-सी रणनीति चलानी है?",
        options=[
            "Both (9:30 ORB + Main Scanner)",
            "Only 9:30 AM Breadth + 15m ORB",
            "Only Main Scanner (Triple-Lock / RSI-2)",
        ],
        index=0,
        key="orb_strategy_selector",
    )
    params["orb_engine_mode"] = engine_choice

with col2:
    global_max = st.number_input(
        "Max Trades / Day (सभी मिलाकर)",
        min_value=1,
        max_value=10,
        value=int(params.get("max_trades", 1)),
        step=1,
        key="global_max_trades_input",
    )
    params["max_trades"] = int(global_max)

if st.button("Test 9:30 AM Breadth & 15m ORB"):
    try:
        from core import _active_token, get_bg_state, PROXIES
        from breadth_orb_engine import BreadthORBEngine, NIFTY_50_KEYS

        tok = _active_token()
        if not tok:
            st.error("पहले Upstox Access Token सेव करें!")
        else:
            def _ctx():
                state = get_bg_state()
                state["access_token"] = tok
                state["PROXIES"] = PROXIES
                return state

            engine = BreadthORBEngine(get_bg_state=_ctx, proxies=PROXIES)
            breadth = engine.fetch_market_breadth(tok, PROXIES, NIFTY_50_KEYS)
            orb = engine.fetch_first_15m_candle(tok, PROXIES, "NSE_INDEX|Nifty 50")

            st.success("API और Proxy कनेक्शन पूरी तरह काम कर रहा है!")
            st.json({"Nifty_50_Breadth": breadth, "First_15m_ORB_Candle": orb})
    except Exception as e:
        st.error(f"Test Error: {e}")
