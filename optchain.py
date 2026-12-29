import time
import pandas as pd
from datetime import datetime
import core

def get_fo_underlyings():
    fo = core.cached_fo()
    syms = sorted(list({
        (x.get("underlying_symbol") or x.get("name"))
        for x in fo
        if (x.get("underlying_symbol") or x.get("name"))
    }))
    priority = ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"]
    ordered = [p for p in priority if p in syms] + [s for s in syms if s not in priority]
    return ordered

def get_option_chain_data(tok, underlying="NIFTY", strikes_range=8):
    _, q_api, _, _, _ = core.get_clients(tok)
    now_ms = int(time.time() * 1000)
    fo = [
        x for x in core.cached_fo()
        if (x.get("underlying_symbol") == underlying or x.get("name") == underlying)
        and int(x.get("expiry", 0)) >= now_ms
    ]
    if not fo:
        return None

    nearest_exp = min(int(x["expiry"]) for x in fo)
    exp_str = datetime.fromtimestamp(nearest_exp / 1000, core.IST).strftime("%d-%b-%Y")
    exp_items = [x for x in fo if int(x["expiry"]) == nearest_exp]

    all_strikes = sorted(list({float(x["strike_price"]) for x in exp_items}))
    if not all_strikes:
        return None

    spot_tk = exp_items[0].get("underlying_key") or core.INDICES.get(underlying) or core.STOCKS.get(underlying)
    spot = 0.0
    if spot_tk:
        try:
            spot = float(list(q_api.ltp(symbol=spot_tk, api_version="2.0").data.values())[0].last_price)
        except Exception:
            spot = 0.0

    if spot > 0:
        atm = min(all_strikes, key=lambda s: abs(s - spot))
    else:
        atm = all_strikes[len(all_strikes) // 2]

    atm_idx = all_strikes.index(atm)
    start_i = max(0, atm_idx - strikes_range)
    end_i = min(len(all_strikes), atm_idx + strikes_range + 1)
    target_strikes = all_strikes[start_i:end_i]

    chain_items = [x for x in exp_items if float(x["strike_price"]) in target_strikes]
    keys = [x["instrument_key"] for x in chain_items]
    quotes = {}
    for i in range(0, len(keys), 50):
        batch = ",".join(keys[i:i+50])
        res = q_api.get_full_market_quote(symbol=batch, api_version="2.0").data
        if res:
            quotes.update(res)

    q_by_tok = {}
    for v in quotes.values():
        if getattr(v, "instrument_token", None):
            q_by_tok[v.instrument_token] = v

    rows = []
    tot_ce_oi, tot_pe_oi = 0, 0
    for st_val in target_strikes:
        ce_obj = next((x for x in chain_items if float(x["strike_price"]) == st_val and x["instrument_type"] == "CE"), None)
        pe_obj = next((x for x in chain_items if float(x["strike_price"]) == st_val and x["instrument_type"] == "PE"), None)
        ce_q = q_by_tok.get(ce_obj["instrument_key"]) if ce_obj else None
        pe_q = q_by_tok.get(pe_obj["instrument_key"]) if pe_obj else None

        ce_oi = int(getattr(ce_q, "oi", 0) or 0)
        pe_oi = int(getattr(pe_q, "oi", 0) or 0)
        ce_ltp = float(getattr(ce_q, "last_price", 0) or 0)
        pe_ltp = float(getattr(pe_q, "last_price", 0) or 0)
        tot_ce_oi += ce_oi
        tot_pe_oi += pe_oi

        strike_fmt = int(st_val) if st_val.is_integer() else round(st_val, 2)
        rows.append({
            "CALL OI": ce_oi,
            "CALL LTP": round(ce_ltp, 2),
            "STRIKE": strike_fmt,
            "PUT LTP": round(pe_ltp, 2),
            "PUT OI": pe_oi
        })

    df = pd.DataFrame(rows)
    pcr = round(tot_pe_oi / tot_ce_oi, 2) if tot_ce_oi > 0 else 1.0
    res_strike = df.loc[df["CALL OI"].idxmax(), "STRIKE"] if tot_ce_oi > 0 else atm
    sup_strike = df.loc[df["PUT OI"].idxmax(), "STRIKE"] if tot_pe_oi > 0 else atm

    min_pain, max_pain_strike = float("inf"), atm
    for cand in target_strikes:
        pain = sum(max(0, cand - r["STRIKE"]) * r["CALL OI"] + max(0, r["STRIKE"] - cand) * r["PUT OI"] for _, r in df.iterrows())
        if pain < min_pain:
            min_pain, max_pain_strike = pain, (int(cand) if cand.is_integer() else round(cand, 2))

    return {
        "spot": spot, "atm": (int(atm) if atm.is_integer() else round(atm, 2)),
        "expiry": exp_str, "pcr": pcr, "support": sup_strike,
        "resistance": res_strike, "max_pain": max_pain_strike, "df": df
    }
