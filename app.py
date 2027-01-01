import streamlit as st
import views

st.set_page_config(page_title="QuantX Pro AI Algo Suite", page_icon="⚡", layout="wide")
views.render()
st.markdown("---")
if st.button("Test 9:30 AM Breadth & 15m ORB"):
    try:
        from core import _get_orb_bg_context, PROXIES
        from breadth_orb_engine import BreadthORBEngine, NIFTY_50_KEYS

        ctx = _get_orb_bg_context()
        if not ctx.get("access_token"):
            st.error("पहले Upstox Access Token सेव करें!")
        else:
            engine = BreadthORBEngine(get_bg_state=_get_orb_bg_context, proxies=PROXIES)
            breadth = engine.fetch_market_breadth(ctx["access_token"], PROXIES, NIFTY_50_KEYS)
            orb = engine.fetch_first_15m_candle(ctx["access_token"], PROXIES, "NSE_INDEX|Nifty 50")

            st.success("API और Proxy कनेक्शन पूरी तरह काम कर रहा है!")
            st.json({"Nifty_50_Breadth": breadth, "First_15m_ORB_Candle": orb})
    except Exception as e:
        st.error(f"Test Error: {e}")
