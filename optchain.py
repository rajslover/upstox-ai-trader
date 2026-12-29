import time
import pandas as pd
from datetime import datetime
import core

def get_option_chain_data(tok, idx_name="NIFTY 50", strikes_range=8):
    _, q_api, _, _, _ = core.get_clients(tok)
    idx_tk = core.INDICES[idx_name]
    spot = float(list(q_api.ltp(symbol=idx_tk, api_version="2.0").data.values())[0].last_price)
    nm = "NIFTY" if "NIFTY 50" in idx_name else "BANKNIFTY"
    stp = 50 if nm == "NIFTY" else 100
    atm = round(spot / stp) * stp
    now_ms = int(time.time() * 1000)

    fo = [
        x for x in core.cached_fo()
        if (x.get("name") == nm or x.get("underlying_symbol") == nm)
        and int(x.get("expiry", 0)) >= now_ms
    ]
    if not fo:
        return None

    nearest_exp = min(int(x["expiry"]) for x in fo)
    exp_str = datetime.fromtimestamp(nearest_exp / 1000, core.IST).strftime("%d-%b-%Y")
    target_strikes = [atm + (i * stp) for i in range(-strikes_range, strikes_range + 1)]

    chain_items = [
        x for x in fo
        if int(x["expiry"]) == nearest_exp and float(x.get("strike_price", 0)) in target_strikes
    ]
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

        rows.append({
            "CALL OI": ce_oi,
            "CALL LTP": round(ce_ltp, 2),
            "STRIKE": int(st_val),
            "PUT LTP": round(pe_ltp, 2),
            "PUT OI": pe_oi
        })

    df = pd.DataFrame(rows)
    pcr = round(tot_pe_oi / tot_ce_oi, 2) if tot_ce_oi > 0 else 1.0
    res_strike = int(df.loc[df["CALL OI"].idxmax(), "STRIKE"]) if tot_ce_oi > 0 else atm
    sup_strike = int(df.loc[df["PUT OI"].idxmax(), "STRIKE"]) if tot_pe_oi > 0 else atm

    min_pain, max_pain_strike = float("inf"), atm
    for cand in target_strikes:
        pain = sum(max(0, cand - r["STRIKE"]) * r["CALL OI"] + max(0, r["STRIKE"] - cand) * r["PUT OI"] for _, r in df.iterrows())
        if pain < min_pain:
            min_pain, max_pain_strike = pain, int(cand)

    return {
        "spot": spot, "atm": atm, "expiry": exp_str, "pcr": pcr,
        "support": sup_strike, "resistance": res_strike, "max_pain": max_pain_strike,
        "tot_ce_oi": tot_ce_oi, "tot_pe_oi": tot_pe_oi, "df": df
    }
