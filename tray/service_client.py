from __future__ import annotations

import json
import threading
from typing import Callable, Optional

import requests
from sseclient import SSEClient

from shared.constants import API_PORT, API_HOST_LOCAL


class ServiceClient:
    def __init__(self, host: str = API_HOST_LOCAL, port: int = API_PORT) -> None:
        self.base_url = f"http://{host}:{port}"
        self.jwt_token = ""
        self.last_error = ""

    def _headers(self):
        if self.jwt_token:
            return {"Authorization": f"Bearer {self.jwt_token}"}
        return {}

    def login_with_credentials(self, username: str, password: str) -> bool:
        if not username or not password:
            self.last_error = "missing credentials"
            return False
        try:
            resp = requests.post(
                f"{self.base_url}/api/login",
                json={"username": username, "password": password},
                timeout=3,
            )
            if resp.ok:
                self.jwt_token = resp.json().get("token", "")
                self.last_error = ""
                return bool(self.jwt_token)
            self.last_error = f"login failed: {resp.status_code}"
        except Exception:
            self.last_error = "login error"
            return False
        return False

    def get_status(self) -> Optional[dict]:
        try:
            resp = requests.get(f"{self.base_url}/api/status", headers=self._headers(), timeout=2)
            if resp.ok:
                self.last_error = ""
                return resp.json()
            self.last_error = f"status failed: {resp.status_code}"
        except Exception:
            self.last_error = "status error"
            return None
        return None

    def update_config(self, payload: dict) -> Optional[dict]:
        try:
            resp = requests.post(
                f"{self.base_url}/api/config",
                headers=self._headers(),
                json=payload,
                timeout=3,
            )
            if resp.ok:
                self.last_error = ""
                return resp.json()
            detail = resp.text.strip()
            self.last_error = f"config failed: {resp.status_code} {detail}"
        except Exception:
            self.last_error = "config error"
            return None
        return None

    def pause(self) -> bool:
        try:
            resp = requests.post(f"{self.base_url}/api/pause", headers=self._headers(), timeout=2)
            return resp.ok
        except Exception:
            return False

    def resume(self) -> bool:
        try:
            resp = requests.post(f"{self.base_url}/api/resume", headers=self._headers(), timeout=2)
            return resp.ok
        except Exception:
            return False

    def trigger_test_toast(self) -> bool:
        try:
            resp = requests.post(
                f"{self.base_url}/api/trigger_test_toast",
                headers=self._headers(),
                timeout=2,
            )
            return resp.ok
        except Exception:
            return False

    def block_now(self) -> bool:
        try:
            resp = requests.post(f"{self.base_url}/api/block_now", headers=self._headers(), timeout=2)
            return resp.ok
        except Exception:
            return False

    def unblock_now(self) -> bool:
        try:
            resp = requests.post(f"{self.base_url}/api/unblock_now", headers=self._headers(), timeout=2)
            return resp.ok
        except Exception:
            return False

    def logout(self) -> bool:
        try:
            resp = requests.post(f"{self.base_url}/api/logout", headers=self._headers(), timeout=2)
            return resp.ok
        except Exception:
            return False

    def is_unauthorized(self) -> bool:
        return "401" in self.last_error

    def send_noise_event(self, db_value: float) -> bool:
        try:
            resp = requests.post(
                f"{self.base_url}/api/noise_event",
                json={"db_value": db_value},
                timeout=2,
            )
            return resp.ok
        except Exception:
            return False

    def send_noise_level(self, db_value: float, device_name: str) -> bool:
        try:
            resp = requests.post(
                f"{self.base_url}/api/noise_level",
                json={"db_value": db_value, "device_name": device_name},
                timeout=2,
            )
            return resp.ok
        except Exception:
            return False

    def listen_events(self, on_event: Callable[[dict], None], stop_event: threading.Event, last_event_id: int = 0) -> None:
        url = f"{self.base_url}/api/events?last_event_id={last_event_id}"
        headers = self._headers()
        while not stop_event.is_set():
            try:
                headers = self._headers()
                messages = SSEClient(url, headers=headers)
                for msg in messages:
                    if stop_event.is_set():
                        break
                    if not msg.data:
                        continue
                    data = json.loads(msg.data)
                    on_event(data)
            except Exception:
                stop_event.wait(2)
