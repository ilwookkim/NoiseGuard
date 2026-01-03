from __future__ import annotations

import asyncio
import os
import threading
import time
from datetime import datetime, timedelta
from typing import List, Optional

import jwt
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import ValidationError
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse

from shared.models import ConfigModel, ConfigUpdateModel, StatusModel, EventModel
from shared.constants import EVENT_WARNING, EVENT_BLOCK, EVENT_RECOVER, EVENT_ERROR
from service.core.auth_store import load_auth, verify_password, update_password, register_failure, clear_failures


class EventBroker:
    def __init__(self) -> None:
        self._events: List[EventModel] = []
        self._lock = threading.Lock()
        self._event_id = 0

    def add(self, event_type: str, message: str, db_value: Optional[float], count: Optional[int]) -> EventModel:
        with self._lock:
            self._event_id += 1
            event = EventModel(
                event_id=self._event_id,
                event_type=event_type,
                message=message,
                db_value=db_value,
                count=count,
                timestamp=datetime.utcnow().isoformat() + "Z",
            )
            self._events.append(event)
            if len(self._events) > 200:
                self._events = self._events[-200:]
            return event

    def list_after(self, last_event_id: int) -> List[EventModel]:
        with self._lock:
            return [evt for evt in self._events if evt.event_id > last_event_id]

    @property
    def last_event_id(self) -> int:
        with self._lock:
            return self._event_id


def create_app(state_provider, config_provider, update_config, pause_fn, resume_fn, trigger_test_fn, trigger_block_on, trigger_block_off, trigger_block_now, trigger_unblock_now, update_noise_level, trigger_noise_event, broker: EventBroker, logger):
    app = FastAPI()
    revoked_tokens = {}

    def require_jwt(auth_header: Optional[str]) -> None:
        if not auth_header:
            raise HTTPException(status_code=401, detail="Missing Authorization")
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise HTTPException(status_code=401, detail="Invalid Authorization")
        token = parts[1]
        auth = load_auth()
        now = datetime.utcnow().timestamp()
        jti = None
        try:
            payload = jwt.decode(token, auth.jwt_secret, algorithms=["HS256"])
            jti = payload.get("jti")
        except Exception:
            raise HTTPException(status_code=401, detail="Invalid token")
        # cleanup expired revocations
        expired = [key for key, exp in revoked_tokens.items() if exp <= now]
        for key in expired:
            revoked_tokens.pop(key, None)
        if jti and jti in revoked_tokens and revoked_tokens[jti] > now:
            raise HTTPException(status_code=401, detail="Token revoked")

    def optional_jwt(auth_header: Optional[str]) -> None:
        if not auth_header:
            return
        require_jwt(auth_header)

    @app.post("/api/login")
    def login(payload: dict):
        auth = load_auth()
        username = payload.get("username")
        password = payload.get("password")
        now = time.time()
        if auth.lock_until and now < auth.lock_until:
            raise HTTPException(status_code=429, detail="Too many attempts. Try again later.")
        if username != auth.username or not verify_password(auth, password or ""):
            auth = register_failure(auth, max_attempts=5, lock_seconds=300)
            raise HTTPException(status_code=401, detail="Invalid credentials")
        auth = clear_failures(auth)
        exp = datetime.utcnow() + timedelta(hours=int(auth.jwt_exp_hours or 24))
        jti = os.urandom(8).hex()
        token = jwt.encode({"sub": username, "exp": exp, "jti": jti}, auth.jwt_secret, algorithm="HS256")
        return {"token": token, "expires_at": exp.isoformat() + "Z"}

    @app.post("/api/logout")
    def logout(authorization: Optional[str] = Header(None)):
        if not authorization:
            raise HTTPException(status_code=401, detail="Missing Authorization")
        parts = authorization.split()
        if len(parts) != 2:
            raise HTTPException(status_code=401, detail="Invalid Authorization")
        token = parts[1]
        auth = load_auth()
        try:
            payload = jwt.decode(token, auth.jwt_secret, algorithms=["HS256"])
        except Exception:
            raise HTTPException(status_code=401, detail="Invalid token")
        jti = payload.get("jti")
        exp = payload.get("exp", int(time.time()) + 3600)
        revoked_tokens[jti] = exp
        return {"status": "ok"}

    @app.post("/api/change_password")
    def change_password(payload: dict, authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        old_pw = payload.get("old_password", "")
        new_pw = payload.get("new_password", "")
        if len(new_pw) < 6:
            raise HTTPException(status_code=400, detail="Password too short")
        auth = load_auth()
        if not verify_password(auth, old_pw):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        update_password(auth, new_pw)
        return {"status": "ok"}

    @app.get("/api/status", response_model=StatusModel)
    def status(authorization: Optional[str] = Header(None)):
        optional_jwt(authorization)
        status_obj = state_provider()
        return status_obj

    @app.post("/api/config")
    def update(cfg: ConfigUpdateModel, authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        try:
            updated = update_config(cfg)
            return {"status": "ok", "config": updated.dict()}
        except ValidationError as exc:
            logger.warning("Config validation failed: %s", exc)
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            logger.exception("Config update failed: %s", exc)
            raise HTTPException(status_code=500, detail="Config update failed")

    @app.post("/api/pause")
    def pause(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        pause_fn()
        return {"status": "paused"}

    @app.post("/api/resume")
    def resume(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        resume_fn()
        return {"status": "resumed"}

    @app.post("/api/trigger_test_toast")
    def trigger_test(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        trigger_test_fn()
        return {"status": "ok"}

    @app.post("/api/block_on")
    def block_on(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        ok = trigger_block_on()
        return {"status": "ok" if ok else "failed"}

    @app.post("/api/block_off")
    def block_off(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        ok = trigger_block_off()
        return {"status": "ok" if ok else "failed"}

    @app.post("/api/block_now")
    def block_now(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        ok = trigger_block_now()
        return {"status": "ok" if ok else "failed"}

    @app.post("/api/unblock_now")
    def unblock_now(authorization: Optional[str] = Header(None)):
        require_jwt(authorization)
        ok = trigger_unblock_now()
        return {"status": "ok" if ok else "failed"}

    @app.post("/api/noise_level")
    def noise_level(payload: dict, request: Request):
        if request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(status_code=403, detail="Forbidden")
        db_value = payload.get("db_value")
        device_name = payload.get("device_name", "")
        if db_value is None:
            raise HTTPException(status_code=400, detail="Missing db_value")
        update_noise_level(float(db_value), str(device_name))
        return {"status": "ok"}

    @app.post("/api/noise_event")
    def noise_event(payload: dict, request: Request):
        if request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(status_code=403, detail="Forbidden")
        db_value = payload.get("db_value")
        if db_value is None:
            raise HTTPException(status_code=400, detail="Missing db_value")
        trigger_noise_event(float(db_value))
        return {"status": "ok"}

    @app.get("/api/events")
    def events(last_event_id: int = 0, authorization: Optional[str] = Header(None)):
        optional_jwt(authorization)
        async def event_generator():
            current = last_event_id
            while True:
                new_events = broker.list_after(current)
                for evt in new_events:
                    current = evt.event_id
                    yield f"id: {evt.event_id}\n"
                    yield f"event: {evt.event_type}\n"
                    yield f"data: {evt.json()}\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    web_dir = os.path.join(os.path.dirname(__file__), "..", "webui")
    web_dir = os.path.abspath(web_dir)

    @app.get("/ui")
    def ui():
        index_path = os.path.join(web_dir, "index.html")
        return FileResponse(index_path)

    @app.get("/ui/app.js")
    def ui_js():
        return FileResponse(os.path.join(web_dir, "app.js"))

    @app.get("/ui/manifest.json")
    def ui_manifest():
        return FileResponse(os.path.join(web_dir, "manifest.json"))

    @app.get("/ui/sw.js")
    def ui_sw():
        return FileResponse(os.path.join(web_dir, "sw.js"))

    return app
    @app.post("/block_on")
    def block_on(x_auth_token: Optional[str] = Header(None)):
        require_token(x_auth_token)
        ok = trigger_block_on()
        return {"status": "ok" if ok else "failed"}

    @app.post("/block_off")
    def block_off(x_auth_token: Optional[str] = Header(None)):
        require_token(x_auth_token)
        ok = trigger_block_off()
        return {"status": "ok" if ok else "failed"}
