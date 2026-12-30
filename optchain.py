import pandas as pd
import upstox_client
from datetime import datetime
from core import cached_fo, get_api_client, INDICES

def get_fo_underlyings():
    """Returns sorted dictionary of NIFTY, BANKNIFTY + all 180+ NSE F&O stocks."""
    mapping = dict(INDICES)
    try:
        fo_data = cached_fo() or []
        for item in fo_data:
            sym = item.get("underlying_symbol") or item.get("name")
            ukey = item.get("underlying_key")
            if sym and ukey and sym not in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"):
                mapping[sym] = ukey
    except Exception:
        pass
    return dict(sorted(mapping.items()))

def get_nearest_expiry(underlying_key: str):
    fo_data = cached_fo() or []
    expiries = sorted(list({
        datetime.fromtimestamp(x["expiry"] / 1000.0).strftime("%Y-%m-%d")
        for x in fo_data if x.get("underlying_key") == underlying_key and x.get("expiry")
    }))
    return expiries[0] if expiries else None

def get_option_chain_data(underlying_key: str, expiry_date: str = None):
    if not expiry_date:
        expiry_date = get_nearest_expiry(underlying_key)
    if not expiry_date:
        return None, {}

    opt_api = upstox_client.OptionsApi(get_api_client())
    resp = opt_api.get_put_call_option_chain(
        instrument_key=underlying_key,
        expiry_date=expiry_date
    )
    chain = resp.data or []
    if not chain:
        return None, {}

    rows = []
    spot_price = 0.0
    for item in chain:
        spot_price = float(item.underlying_spot_price or spot_price)
        ce = item.call_options
        pe = item.put_options
        rows.append({
            "CE_OI": int(ce.market_data.oi) if (ce and ce.market_data and ce.market_data.oi) else 0,
            "CE_Vol": int(ce.market_data.volume) if (ce and ce.market_data and ce.market_data.volume) else 0,
            "CE_IV": round(float(ce.option_greeks.iv), 2) if (ce and ce.option_greeks and ce.option_greeks.iv) else 0.0,
            "CE_LTP": round(float(ce.market_data.ltp), 2) if (ce and ce.market_data and ce.market_data.ltp) else 0.0,
            "Strike": float(item.strike_price),
            "PE_LTP": round(float(pe.market_data.ltp), 2) if (pe and pe.market_data and pe.market_data.ltp) else 0.0,
            "PE_IV": round(float(pe.option_greeks.iv), 2) if (pe and pe.option_greeks and pe.option_greeks.iv) else 0.0,
            "PE_Vol": int(pe.market_data.volume) if (pe and pe.market_data and pe.market_data.volume) else 0,
            "PE_OI": int(pe.market_data.oi) if (pe and pe.market_data and pe.market_data.oi) else 0,
        })

    df = pd.DataFrame(rows).sort_values("Strike").reset_index(drop=True)
    tot_ce_oi = df["CE_OI"].sum()
    tot_pe_oi = df["PE_OI"].sum()
    pcr = round(tot_pe_oi / tot_ce_oi, 2) if tot_ce_oi > 0 else 1.0

    resistance = df.loc[df["CE_OI"].idxmax(), "Strike"] if tot_ce_oi > 0 else 0
    support = df.loc[df["PE_OI"].idxmax(), "Strike"] if tot_pe_oi > 0 else 0

    strikes = df["Strike"].tolist()
    min_pain = float("inf")
    max_pain_strike = strikes[0]
    for s in strikes:
        ce_loss = ((s - df["Strike"]).clip(lower=0) * df["CE_OI"]).sum()
        pe_loss = ((df["Strike"] - s).clip(lower=0) * df["PE_OI"]).sum()
        total_pain = ce_loss + pe_loss
        if total_pain < min_pain:
            min_pain = total_pain
            max_pain_strike = s

    metrics = {
        "spot": spot_price,
        "expiry": expiry_date,
        "pcr": pcr,
        "support": support,
        "resistance": resistance,
        "max_pain": max_pain_strike,
    }
    return df, metrics
