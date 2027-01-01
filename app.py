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
if st.button("Test 9:30 AM Breadth & 15m ORB"):
    try:
        from core import _active_token, get_bg_state, PROXIES
        from breadth_orb_engine import BreadthORBEngine, NIFTY_50_KEYS

        tok = _active_token()
        if not tok:
            st.error("पहले Upstox Access Token सेव करें!")
        else:
            def _ctx():
                bg = get_bg_state()
                bg["access_token"] = tok
                bg["PROXIES"] = PROXIES
                return bg

            engine = BreadthORBEngine(get_bg_state=_ctx, proxies=PROXIES)
            breadth = engine.fetch_market_breadth(tok, PROXIES, NIFTY_50_KEYS)
            orb = engine.fetch_first_15m_candle(tok, PROXIES, "NSE_INDEX|Nifty 50")

            st.success("API और Proxy कनेक्शन पूरी तरह काम कर रहा है!")
            st.json({"Nifty_50_Breadth": breadth, "First_15m_ORB_Candle": orb})
    except Exception as e:
        st.error(f"Test Error: {e}")
