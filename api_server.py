import os
import time
import threading
import requests
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any

import core

app = FastAPI(title="RAJX_ALGO Pro API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup_event():
    state = core.load_state()
    bg = core.get_bg_state()
    if state.get("token"):
        bg["token"] = state["token"]
    if state.get("tg_token"):
        bg["tg_token"] = state["tg_token"]
    if state.get("tg_chat"):
        bg["tg_chat"] = state["tg_chat"]
    core.start_background_daemon()

class AuthPayload(BaseModel):
    token: str
    tg_token: Optional[str] = None
    tg_chat: Optional[str] = None

class ManualOrderRequest(BaseModel):
    instrument_token: str
    symbol: str
    quantity: int
    transaction_type: str
    order_type: str
    product: str
    price: float = 0.0
    trigger_price: float = 0.0

class AlgoControlRequest(BaseModel):
    running: bool
    params: Optional[Dict[str, Any]] = None

@app.get("/api/health")
def health_check():
    bg = core.get_bg_state()
    return {
        "status": "online",
        "app": "RAJX_ALGO",
        "token_active": bool(core._active_token()),
        "algo_running": bg.get("running", False),
        "timestamp": datetime.now(core.IST).strftime("%H:%M:%S"),
    }

@app.post("/api/auth")
def update_auth(data: AuthPayload):
    bg = core.get_bg_state()
    bg["token"] = data.token.strip()
    if data.tg_token:
        bg["tg_token"] = data.tg_token.strip()
    if data.tg_chat:
        bg["tg_chat"] = data.tg_chat.strip()
    core.save_state(token=data.token, tg_token=data.tg_token, tg_chat=data.tg_chat)
    return {"status": "success", "message": "Token & Telegram credentials saved."}

@app.get("/api/quotes")
def get_live_quotes(symbols: Optional[str] = None):
    if not symbols:
        default_keys = list(core.INDICES.values()) + list(core.STOCKS.values())[:10]
        symbols = ",".join(default_keys)
    url = "https://upstox.com"
    try:
        r = requests.get(
            url,
            headers=core._upstox_headers(),
            params={"instrument_key": symbols},
            proxies=core.PROXIES,
            timeout=10,
        )
        return r.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/option-chain")
def get_option_chain(underlying: str = "NIFTY 50", expiry_date: Optional[str] = None):
    inst_key = core.INDICES.get(underlying, underlying)
    if not expiry_date:
        fo_list = [
            x for x in core.cached_fo()
            if (x.get("name") == underlying.replace(" 50", "") or x.get("underlying_symbol") == underlying)
            and x.get("instrument_type") in ("CE", "PE")
        ]
        expiries = sorted(list({x.get("expiry") for x in fo_list if x.get("expiry")}))
        if expiries:
            exp_ms = expiries[0]
            expiry_date = datetime.fromtimestamp(exp_ms / 1000.0, tz=core.IST).strftime("%Y-%m-%d")
        else:
            expiry_date = datetime.now(core.IST).strftime("%Y-%m-%d")

    url = "https://upstox.com"
    try:
        r = requests.get(
            url,
            headers=core._upstox_headers(),
            params={"instrument_key": inst_key, "expiry_date": expiry_date},
            proxies=core.PROXIES,
            timeout=10,
        )
        return r.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/order/place")
def place_manual_order(req: ManualOrderRequest):
    try:
        payload = core._build_order(
            qty=req.quantity,
            prod=req.product,
            inst_key=req.instrument_token,
            side=req.transaction_type,
            otype=req.order_type,
            price=req.price,
            trig=req.trigger_price,
            tag="RAJX_MAN",
        )
        oid = core._send_proxy_order(payload)
        msg = f"[RAJX_ALGO] {req.transaction_type} {req.symbol} ({req.quantity}) -> Order ID: {oid}"
        core.send_telegram(msg)
        return {"status": "success", "order_id": oid, "message": msg}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/orders")
def get_order_book():
    try:
        r = requests.get(
            "https://upstox.com",
            headers=core._upstox_headers(),
            proxies=core.PROXIES,
            timeout=10,
        )
        return r.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/orders/{order_id}")
def cancel_single_order(order_id: str):
    try:
        r = requests.delete(
            f"https://upstox.com{order_id}",
            headers=core._upstox_headers(),
            proxies=core.PROXIES,
            timeout=10,
        )
        return r.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/positions")
def get_short_term_positions():
    try:
        r = requests.get(
            "https://upstox.com",
            headers=core._upstox_headers(),
            proxies=core.PROXIES,
            timeout=10,
        )
        return r.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/kill-switch")
def trigger_kill_switch():
    actions = core.emergency_exit_all()
    return {"status": "success", "actions": actions}

@app.get("/api/algo/status")
def get_algo_status():
    bg = core.get_bg_state()
    scan_records = []
    if bg.get("last_scan") is not None and not bg["last_scan"].empty:
        scan_records = bg["last_scan"].to_dict(orient="records")
    return {
        "running": bg.get("running", False),
        "exec_syms": bg.get("exec_syms", []),
        "logs": bg.get("logs", [])[:30],
        "params": bg.get("params", {}),
        "last_scan": scan_records,
    }

@app.post("/api/algo/control")
def control_algo(req: AlgoControlRequest):
    bg = core.get_bg_state()
    bg["running"] = req.running
    if req.params:
        bg["params"].update(req.params)
    state_txt = "STARTED" if req.running else "STOPPED"
    core.send_telegram(f"RAJX_ALGO Engine {state_txt} from Mobile App.")
    return {"status": "success", "running": bg["running"], "params": bg["params"]}
