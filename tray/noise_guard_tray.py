from __future__ import annotations

import logging
import os
import json
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import threading
import time
import subprocess
from typing import Optional

import pystray
from PIL import Image, ImageDraw

from tray.service_client import ServiceClient
from tray.notifier import ToastNotifierWrapper
from tray.ui import SettingsWindow
from shared.constants import PROGRAM_DATA_DIR, LOG_DIR, CONFIG_PATH, DEFAULT_CONFIG, TRAY_AUTH_PATH
from service.core.audio_monitor import AudioMonitor


class NoiseGuardTray:
    def __init__(self) -> None:
        self.logger = logging.getLogger("noise_guard_tray")
        self.logger.setLevel(logging.INFO)
        self.status = {}
        self.stop_event = threading.Event()
        self.client = ServiceClient()
        self._clear_auth_token()
        self.notifier = ToastNotifierWrapper()
        self.base_icon = self._create_icon((40, 120, 200))
        self.alert_icon = self._create_icon((220, 60, 60))
        self.icon = pystray.Icon("NoiseGuard", self.base_icon, "NoiseGuard", self._menu())
        self.root = None
        self._event_thread = None
        self._poll_thread = None
        self._last_count = 0
        self._last_state = None
        self._blink_lock = threading.Lock()
        self._blink_active = False
        self._audio_monitor = None
        self._last_level_post = 0.0

    def _create_icon(self, color) -> Image.Image:
        image = Image.new("RGB", (64, 64), color=color)
        draw = ImageDraw.Draw(image)
        draw.rectangle([16, 16, 48, 48], outline=(255, 255, 255), width=4)
        draw.line([32, 20, 32, 44], fill=(255, 255, 255), width=4)
        return image

    def _menu(self):
        return pystray.Menu(
            pystray.MenuItem("Show Status", self.show_status),
            pystray.MenuItem("Pause", self.pause),
            pystray.MenuItem("Resume", self.resume),
            pystray.MenuItem("Settings", self.open_settings),
            pystray.MenuItem("Login", self.login),
            pystray.MenuItem("Logout", self.logout),
            pystray.MenuItem("Open Web UI", self.open_web_ui),
            pystray.MenuItem("Block Now", self.block_now),
            pystray.MenuItem("Unblock Now", self.unblock_now),
            pystray.MenuItem("Test Toast", self.test_toast),
            pystray.MenuItem("Restart Service", self.restart_service),
            pystray.MenuItem("Stop Service", self.stop_service),
            pystray.MenuItem("Start Service", self.start_service),
            pystray.MenuItem("Open Logs", self.open_logs),
            pystray.MenuItem("Quit Tray", self.quit_tray),
        )

    def run(self):
        self._start_threads()
        self.icon.run()

    def _start_threads(self):
        self._poll_thread = threading.Thread(target=self._poll_status, daemon=True)
        self._poll_thread.start()
        self._event_thread = threading.Thread(target=self._listen_events, daemon=True)
        self._event_thread.start()
        self._start_audio_monitor()

    def _start_audio_monitor(self):
        config = self._read_config()
        self._audio_monitor = AudioMonitor(
            threshold_db=config.get("threshold_db", 70.0),
            user_offset_db=config.get("user_offset_db", 70.0),
            debounce_seconds=config.get("debounce_seconds", 1.0),
            cooldown_seconds=config.get("cooldown_seconds", 10.0),
            mic_regex=config.get("internal_mic_name_regex", ""),
            on_trigger=self._handle_audio_trigger,
            on_db_update=self._handle_audio_level,
            logger=self.logger,
        )
        self._audio_monitor.start()

    def _handle_audio_trigger(self, db_value: float) -> None:
        self.client.send_noise_event(db_value)

    def _handle_audio_level(self, db_value: float) -> None:
        now = time.time()
        if now - self._last_level_post < 1.0:
            return
        self._last_level_post = now
        device_name = self._audio_monitor.device_name if self._audio_monitor else ""
        self.client.send_noise_level(db_value, device_name)

    def _poll_status(self):
        while not self.stop_event.is_set():
            self._load_auth_token()
            status = self.client.get_status()
            if status:
                self.status = status
                self._status_fallback_notify(status)
                if self._audio_monitor and status.get("audio_source") == "tray":
                    self._audio_monitor.update_config(
                        threshold_db=status.get("threshold_db", 70.0),
                        user_offset_db=status.get("user_offset_db", 70.0),
                        debounce_seconds=status.get("debounce_seconds", 1.0),
                        cooldown_seconds=status.get("cooldown_seconds", 10.0),
                        mic_regex=status.get("internal_mic_name_regex", ""),
                    )
            elif self.client.is_unauthorized():
                self._clear_auth_token()
                self.client.jwt_token = ""
            time.sleep(2)

    def _listen_events(self):
        self.client.listen_events(self._handle_event, self.stop_event)

    def _handle_event(self, event: dict):
        event_type = event.get("event_type")
        msg = event.get("message", "")
        db_val = event.get("db_value")
        count = event.get("count")
        threshold = self.status.get("threshold_db")
        block_seconds = self.status.get("block_seconds")
        if event_type == "warning" and db_val is not None:
            title = "Noise Warning"
            body = f"🔴 WARNING! NOISE {db_val:.1f} dBFS (threshold {threshold}) — {count}/3"
            self._blink_icon()
        elif event_type == "block":
            title = "Internet Block"
            if msg and "Manual" in msg:
                body = f"Manual internet block mode on ({block_seconds}s)"
            else:
                body = f"Noise threshold reached; internet block mode on ({block_seconds}s)"
        elif event_type == "recover":
            title = "Internet Restored"
            body = "Internet access restored; monitoring resumed"
        else:
            title = "NoiseGuard"
            body = msg
        if not self.notifier.notify(title, body):
            try:
                self.icon.notify(body, title)
            except Exception:
                pass

    def show_status(self, _icon, _item):
        status = self.client.get_status() or {}
        if not status:
            if not self.client.jwt_token:
                self.notifier.notify("NoiseGuard Status", "Login required to view status.")
            else:
                self.notifier.notify("NoiseGuard Status", "Service not reachable. Start the service first.")
            return
        current_db = status.get("current_db")
        threshold = status.get("threshold_db")
        state = status.get("state")
        count = status.get("count")
        device = status.get("device_name")
        msg = f"State: {state}\nDevice: {device}\nDB: {current_db}\nThreshold: {threshold}\nCount: {count}"
        if not self.notifier.notify("NoiseGuard Status", msg):
            try:
                self.icon.notify(msg, "NoiseGuard Status")
            except Exception:
                pass

    def pause(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        if self.client.pause():
            self.notifier.notify("NoiseGuard", "Paused")

    def resume(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        if self.client.resume():
            self.notifier.notify("NoiseGuard", "Resumed")

    def test_toast(self, _icon, _item):
        if not self.client.trigger_test_toast():
            self.notifier.notify("NoiseGuard", "Test toast failed")

    def login(self, _icon, _item):
        thread = threading.Thread(target=self._open_login_window, daemon=True)
        thread.start()

    def logout(self, _icon, _item):
        try:
            self.client.logout()
        except Exception:
            pass
        self._clear_auth_token()
        self.client.jwt_token = ""
        self.notifier.notify("NoiseGuard", "Logged out")

    def block_now(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        if not self.client.block_now():
            self.notifier.notify("NoiseGuard", "Block now failed")

    def unblock_now(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        if not self.client.unblock_now():
            self.notifier.notify("NoiseGuard", "Unblock now failed")

    def open_web_ui(self, _icon, _item):
        url = "http://127.0.0.1:8787/ui"
        try:
            os.startfile(url)
        except Exception:
            self.notifier.notify("NoiseGuard", "Could not open web UI")

    def open_settings(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        status = self.client.get_status()
        if not status and self.client.is_unauthorized():
            self._clear_auth_token()
            self.client.jwt_token = ""
            self.notifier.notify("NoiseGuard", "Session expired. Please login again.")
            return
        thread = threading.Thread(target=self._open_settings_window, daemon=True)
        thread.start()

    def restart_service(self, _icon, _item):
        self._sc_command("stop")
        time.sleep(1)
        self._sc_command("start")

    def stop_service(self, _icon, _item):
        self._sc_command("stop")

    def start_service(self, _icon, _item):
        self._sc_command("start")

    def _sc_command(self, action: str):
        try:
            subprocess.run(["sc", action, "NoiseGuardSvc"], capture_output=True, text=True)
        except Exception:
            self.notifier.notify("NoiseGuard", "Service control failed")

    def open_logs(self, _icon, _item):
        try:
            self._ensure_program_data()
            os.startfile(LOG_DIR)
        except Exception:
            self.notifier.notify("NoiseGuard", "Could not open log folder")

    def quit_tray(self, _icon, _item):
        if not self.client.jwt_token:
            self.notifier.notify("NoiseGuard", "Login required. Use Tray > Login first.")
            return
        self.stop_event.set()
        if self._audio_monitor:
            self._audio_monitor.stop()
        self.icon.stop()

    def _read_config(self) -> dict:
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except Exception:
            return DEFAULT_CONFIG.copy()

    def _load_auth_token(self) -> None:
        token = self._read_auth_token()
        if token:
            self.client.jwt_token = token

    def _ensure_program_data(self) -> None:
        try:
            os.makedirs(PROGRAM_DATA_DIR, exist_ok=True)
            os.makedirs(LOG_DIR, exist_ok=True)
        except Exception:
            return

    def _open_settings_window(self) -> None:
        import tkinter as tk
        self._ensure_program_data()
        root = tk.Tk()
        root.withdraw()
        status = self.client.get_status() or {}
        config = DEFAULT_CONFIG.copy()
        config.update(self._read_config())
        config.update(status)

        def _save(payload):
            result = self.client.update_config(payload)
            if not result:
                msg = self.client.last_error or "Failed to save config."
                self.notifier.notify("NoiseGuard", msg)
            return bool(result and result.get("status") == "ok")

        SettingsWindow(root, config, _save)
        root.mainloop()

    def _read_auth_token(self) -> str:
        try:
            with open(TRAY_AUTH_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data.get("token", "")
        except Exception:
            return ""

    def _save_auth_token(self, token: str) -> None:
        self._ensure_program_data()
        with open(TRAY_AUTH_PATH, "w", encoding="utf-8") as handle:
            json.dump({"token": token}, handle)

    def _clear_auth_token(self) -> None:
        try:
            if os.path.exists(TRAY_AUTH_PATH):
                os.remove(TRAY_AUTH_PATH)
        except Exception:
            pass

    def _open_login_window(self) -> None:
        import tkinter as tk
        from tkinter import ttk

        self._ensure_program_data()
        root = tk.Tk()
        root.title("NoiseGuard Login")
        root.geometry("320x200")
        root.resizable(False, False)

        ttk.Label(root, text="Username").pack(pady=5)
        user_entry = ttk.Entry(root, width=30)
        user_entry.pack(pady=5)

        ttk.Label(root, text="Password").pack(pady=5)
        pass_entry = ttk.Entry(root, width=30, show="*")
        pass_entry.pack(pady=5)

        def _do_login():
            username = user_entry.get()
            password = pass_entry.get()
            if self.client.login_with_credentials(username, password):
                self._save_auth_token(self.client.jwt_token)
                self.notifier.notify("NoiseGuard", "Login OK")
                root.destroy()
            else:
                self.notifier.notify("NoiseGuard", "Login failed")

        ttk.Button(root, text="Login", command=_do_login).pack(pady=10)
        root.mainloop()

    def _status_fallback_notify(self, status: dict) -> None:
        state = status.get("state")
        count = status.get("count", 0)
        current_db = status.get("current_db")
        threshold = status.get("threshold_db")
        block_seconds = status.get("block_seconds")
        block_reason = status.get("block_reason")

        if self._last_state != state and state == "BLOCKING":
            title = "Internet Block"
            if block_reason == "MANUAL":
                body = f"Manual internet block mode on ({block_seconds}s)"
            else:
                body = f"Noise threshold reached; internet block mode on ({block_seconds}s)"
            if not self.notifier.notify(title, body):
                try:
                    self.icon.notify(body, title)
                except Exception:
                    pass

        if count > self._last_count:
            max_warn = min(count, 3)
            for idx in range(self._last_count + 1, max_warn + 1):
                title = "Noise Warning"
                if current_db is None:
                    body = f"🔴 WARNING! NOISE dBFS=N/A (threshold {threshold}) — {idx}/3"
                else:
                    body = f"🔴 WARNING! NOISE {current_db:.1f} dBFS (threshold {threshold}) — {idx}/3"
                if not self.notifier.notify(title, body):
                    try:
                        self.icon.notify(body, title)
                    except Exception:
                        pass
                self._blink_icon()

        if self._last_state == "BLOCKING" and state == "NORMAL":
            title = "Internet Restored"
            body = "Internet access restored; monitoring resumed"
            if not self.notifier.notify(title, body):
                try:
                    self.icon.notify(body, title)
                except Exception:
                    pass

        self._last_count = count
        self._last_state = state

    def _blink_icon(self) -> None:
        with self._blink_lock:
            if self._blink_active:
                return
            self._blink_active = True

        def _worker():
            try:
                for _ in range(2):
                    self.icon.icon = self.alert_icon
                    time.sleep(0.4)
                    self.icon.icon = self.base_icon
                    time.sleep(0.4)
            finally:
                with self._blink_lock:
                    self._blink_active = False

        threading.Thread(target=_worker, daemon=True).start()


if __name__ == "__main__":
    tray = NoiseGuardTray()
    tray.run()
