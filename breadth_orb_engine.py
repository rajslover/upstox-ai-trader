import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
import pytz
import requests

IST = pytz.timezone("Asia/Kolkata")

# डिफ़ॉल्ट प्रॉक्सी मैपिंग; यदि get_bg_state() में PROXIES मौजूद है तो वह उपयोग होगा
PROXIES: Dict[str, str] = {}

NIFTY_50_KEYS: List[str] = [
    "NSE_EQ|INE002A01018",  # RELIANCE
    "NSE_EQ|INE040A01034",  # HDFCBANK
    "NSE_EQ|INE090A01021",  # ICICIBANK
    "NSE_EQ|INE009A01021",  # INFY
    "NSE_EQ|INE467B01029",  # TCS
    "NSE_EQ|INE397D01024",  # BHARTIARTL
    "NSE_EQ|INE062A01020",  # SBIN
    "NSE_EQ|INE018A01030",  # LT
    "NSE_EQ|INE154A01025",  # ITC
    "NSE_EQ|INE237A01028",  # KOTAKBANK
    "NSE_EQ|INE238A01034",  # AXISBANK
    "NSE_EQ|INE030A01027",  # HINDUNILVR
    "NSE_EQ|INE296A01024",  # BAJFINANCE
    "NSE_EQ|INE585B01010",  # MARUTI
    "NSE_EQ|INE044A01036",  # SUNPHARMA
    "NSE_EQ|INE101A01026",  # M&M
    "NSE_EQ|INE733E01010",  # NTPC
    "NSE_EQ|INE280A01028",  # TITAN
    "NSE_EQ|INE481G01011",  # ULTRACEMCO
    "NSE_EQ|INE155A01022",  # TATAMOTORS
    "NSE_EQ|INE752E01010",  # POWERGRID
    "NSE_EQ|INE021A01026",  # ASIANPAINT
    "NSE_EQ|INE860A01027",  # HCLTECH
    "NSE_EQ|INE075A01022",  # WIPRO
    "NSE_EQ|INE918I01026",  # BAJAJFINSV
    "NSE_EQ|INE213A01029",  # ONGC
    "NSE_EQ|INE242A01010",  # IOC
    "NSE_EQ|INE522F01014",  # COALINDIA
    "NSE_EQ|INE423A01024",  # ADANIENT
    "NSE_EQ|INE742F01042",  # ADANIPORTS
    "NSE_EQ|INE081A01020",  # TATASTEEL
    "NSE_EQ|INE019A01038",  # JSWSTEEL
    "NSE_EQ|INE038A01020",  # HINDALCO
    "NSE_EQ|INE047A01021",  # GRASIM
    "NSE_EQ|INE669C01036",  # TECHM
    "NSE_EQ|INE917I01010",  # BAJAJ-AUTO
    "NSE_EQ|INE066A01021",  # EICHERMOT
    "NSE_EQ|INE158A01026",  # HEROMOTOCO
    "NSE_EQ|INE239A01024",  # NESTLEIND
    "NSE_EQ|INE216A01030",  # BRITANNIA
    "NSE_EQ|INE192A01025",  # TATACONSUM
    "NSE_EQ|INE059A01026",  # CIPLA
    "NSE_EQ|INE089A01031",  # DRREDDY
    "NSE_EQ|INE361B01024",  # DIVISLAB
    "NSE_EQ|INE437A01024",  # APOLLOHOSP
    "NSE_EQ|INE123W01016",  # SBILIFE
    "NSE_EQ|INE795G01014",  # HDFCLIFE
    "NSE_EQ|INE095A01012",  # INDUSINDBK
    "NSE_EQ|INE849A01020",  # TRENT
    "NSE_EQ|INE263A01024",  # BEL
]

BANK_NIFTY_KEYS: List[str] = [
    "NSE_EQ|INE040A01034",  # HDFCBANK
    "NSE_EQ|INE090A01021",  # ICICIBANK
    "NSE_EQ|INE062A01020",  # SBIN
    "NSE_EQ|INE237A01028",  # KOTAKBANK
    "NSE_EQ|INE238A01034",  # AXISBANK
    "NSE_EQ|INE095A01012",  # INDUSINDBK
    "NSE_EQ|INE171A01029",  # FEDERALBNK
    "NSE_EQ|INE092T01019",  # IDFCFIRSTB
    "NSE_EQ|INE949L01017",  # AUBANK
    "NSE_EQ|INE545U01014",  # BANDHANBNK
    "NSE_EQ|INE608A01012",  # PNB
    "NSE_EQ|INE028A01039",  # BANKBARODA
    "NSE_EQ|INE476A01022",  # CANBK
]


class BreadthORBEngine:
    """
    QuantX Pro के लिए थ्रेड-सेफ सिग्नल इंजन जो Upstox v2 API के माध्यम से
    9:30 AM मार्केट ब्रेथ + 15-मिनट ORB रणनीति को ऑटोमेट करता है।
    """

    def __init__(
        self,
        get_bg_state: Callable[[], Dict[str, Any]],
        proxies: Optional[Dict[str, str]] = None,
        min_breadth_ratio: float = 0.70,
        max_range_pct: float = 0.008,
        cutoff_hour: int = 11,
        cutoff_minute: int = 30,
    ) -> None:
        self.get_bg_state = get_bg_state
        self.default_proxies = proxies if proxies is not None else PROXIES
        self.min_breadth_ratio = min_breadth_ratio
        self.max_range_pct = max_range_pct
        self.cutoff_hour = cutoff_hour
        self.cutoff_minute = cutoff_minute
        self._daily_cache: Dict[str, Dict[str, Any]] = {}

    def _get_runtime_context(self) -> Dict[str, Any]:
        """बैकग्राउंड स्टेट से टोकन और प्रॉक्सी कॉन्फ़िगरेशन पढ़ता है।"""
        bg_state = self.get_bg_state() or {}
        access_token = (
            bg_state.get("access_token")
            or bg_state.get("upstox_access_token")
            or ""
        )
        proxies = bg_state.get("PROXIES") or bg_state.get("proxies") or self.default_proxies
        return {
            "access_token": access_token,
            "proxies": proxies,
            "bg_state": bg_state,
        }

    def _headers(self, access_token: str) -> Dict[str, str]:
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
        }

    def fetch_market_breadth(
        self,
        access_token: str,
        proxies: Dict[str, str],
        constituent_keys: List[str],
    ) -> Dict[str, Any]:
        """
        PROXIES के माध्यम से Upstox v2 मार्केट कोट API कॉल करके
        Advances और Declines की गिनती करता है।
        """
        url = "https://upstox.com"
        params = {"instrument_key": ",".join(constituent_keys)}

        resp = requests.get(
            url,
            headers=self._headers(access_token),
            params=params,
            proxies=proxies,
            timeout=10,
        )
        resp.raise_for_status()
        payload = resp.json().get("data", {})

        advances = 0
        declines = 0
        unchanged = 0
        intraday_advances = 0
        intraday_declines = 0

        for _, quote in payload.items():
            ltp = float(quote.get("last_price") or 0.0)
            ohlc = quote.get("ohlc") or {}
            prev_close = float(ohlc.get("close") or 0.0)
            day_open = float(ohlc.get("open") or 0.0)

            if prev_close <= 0.0 or ltp <= 0.0:
                continue

            if ltp > prev_close:
                advances += 1
            elif ltp < prev_close:
                declines += 1
            else:
                unchanged += 1

            if day_open > 0.0:
                if ltp > day_open:
                    intraday_advances += 1
                elif ltp < day_open:
                    intraday_declines += 1

        total = advances + declines + unchanged
        return {
            "advances": advances,
            "declines": declines,
            "unchanged": unchanged,
            "total": total,
            "intraday_advances": intraday_advances,
            "intraday_declines": intraday_declines,
        }

    def fetch_first_15m_candle(
        self,
        access_token: str,
        proxies: Dict[str, str],
        index_key: str,
    ) -> Dict[str, float]:
        """
        09:15 से 09:29 IST तक की 1-मिनट कैंडल्स को मिलाकर पहली 15-मिनट की कैंडल बनाता है।
        """
        encoded_key = index_key.replace("|", "%7C").replace(" ", "%20")
        url = f"https://upstox.com{encoded_key}/1minute"

        resp = requests.get(
            url,
            headers=self._headers(access_token),
            proxies=proxies,
            timeout=10,
        )
        resp.raise_for_status()
        candles = resp.json().get("data", {}).get("candles", [])

        orb_candles = []
        for candle in candles:
            ts = datetime.fromisoformat(candle[0]).astimezone(IST)
            if ts.hour == 9 and 15 <= ts.minute < 30:
                orb_candles.append(candle)

        if not orb_candles:
            raise ValueError(f"{index_key} के लिए 09:15-09:30 AM कैंडल डेटा उपलब्ध नहीं है।")

        orb_candles.sort(key=lambda c: c[0])
        return {
            "open": float(orb_candles[0][1]),
            "high": max(float(c[2]) for c in orb_candles),
            "low": min(float(c[3]) for c in orb_candles),
            "close": float(orb_candles[-1][4]),
        }

    def fetch_spot_ltp(
        self,
        access_token: str,
        proxies: Dict[str, str],
        index_key: str,
    ) -> float:
        """PROXIES के माध्यम से इंडेक्स का लाइव स्पॉट LTP प्राप्त करता है।"""
        url = "https://upstox.com"
        params = {"instrument_key": index_key}
        resp = requests.get(
            url,
            headers=self._headers(access_token),
            params=params,
            proxies=proxies,
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})
        for _, item in data.items():
            ltp = float(item.get("last_price") or 0.0)
            if ltp > 0.0:
                return ltp
        raise ValueError(f"{index_key} का LTP प्राप्त करने में विफल।")

    def build_daily_setup(self, index_name: str = "NIFTY") -> Dict[str, Any]:
        """
        सुबह 09:30 AM IST के बाद नियम 1 से 4 की जाँच करता है और सेटअप को कैश करता है।
        """
        now_ist = datetime.now(IST)
        today_str = now_ist.strftime("%Y-%m-%d")
        cache_key = f"{today_str}_{index_name.upper()}"

        if cache_key in self._daily_cache:
            return self._daily_cache[cache_key]

        # नियम 1: सुबह 09:30 AM IST से पहले डेटा चेक न करें
        if now_ist.hour < 9 or (now_ist.hour == 9 and now_ist.minute < 30):
            return {
                "status": "WAIT",
                "reason": "नियम 1: 09:30 AM IST कैंडल बंद होने की प्रतीक्षा है।",
            }

        ctx = self._get_runtime_context()
        access_token = ctx["access_token"]
        proxies = ctx["proxies"]

        if not access_token:
            return {"status": "ERROR", "reason": "get_bg_state() में access_token नहीं मिला।"}

        if index_name.upper() == "BANKNIFTY":
            index_key = "NSE_INDEX|Nifty Bank"
            constituents = BANK_NIFTY_KEYS
        else:
            index_key = "NSE_INDEX|Nifty 50"
            constituents = NIFTY_50_KEYS

        breadth = self.fetch_market_breadth(access_token, proxies, constituents)
        total = breadth["total"]
        if total == 0:
            return {"status": "ERROR", "reason": "स्टॉक कोट डेटा खाली मिला।"}

        adv_ratio = breadth["advances"] / total
        dec_ratio = breadth["declines"] / total

        # नियम 2: एक दिशा में कम से कम 70% (Nifty में 35/50) स्टॉक्स होना ज़रूरी
        if adv_ratio >= self.min_breadth_ratio:
            bias = "BUY"
