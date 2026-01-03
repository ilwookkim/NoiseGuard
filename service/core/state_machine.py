from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from shared.constants import STATE_BLOCKING, STATE_NORMAL, STATE_PAUSED, EVENT_WARNING, EVENT_BLOCK, EVENT_RECOVER, EVENT_ERROR


class StateMachine:
    def __init__(
        self,
        block_seconds: int,
        on_event: Callable[[str, str, Optional[float], Optional[int]], None],
        wifi_block_fn: Callable[[], bool],
        wifi_unblock_fn: Callable[[], bool],
        logger,
    ) -> None:
        self.block_seconds = block_seconds
        self.on_event = on_event
        self.wifi_block_fn = wifi_block_fn
        self.wifi_unblock_fn = wifi_unblock_fn
        self.logger = logger
        self.state = STATE_NORMAL
        self.count = 0
        self.block_end_time = None
        self.block_reason = None
        self._block_thread = None
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()

    def update_config(self, block_seconds: int) -> None:
        self.block_seconds = block_seconds

    def pause(self) -> None:
        with self._lock:
            self.state = STATE_PAUSED
            self.logger.info("Paused")

    def resume(self) -> None:
        with self._lock:
            self.state = STATE_NORMAL
            self.count = 0
            self.logger.info("Resumed and reset count")

    def handle_trigger(self, db_value: float) -> None:
        with self._lock:
            if self.state != STATE_NORMAL:
                return
            self.count += 1
            if self.count <= 3:
                self.on_event(EVENT_WARNING, f"Noise warning {self.count}/3", db_value, self.count)
                return
            self._start_block(reason="AUTO", duration=self.block_seconds, db_value=db_value)

    def manual_block(self, duration: int) -> bool:
        with self._lock:
            return self._start_block(reason="MANUAL", duration=duration, db_value=None)

    def manual_unblock(self) -> bool:
        with self._lock:
            if self.state != STATE_BLOCKING:
                return True
            self._cancel_event.set()
            ok = self.wifi_unblock_fn()
            if not ok:
                self.on_event(EVENT_ERROR, "Failed to disable firewall block mode", None, None)
                return False
            self.state = STATE_NORMAL
            self.count = 0
            self.block_end_time = None
            self.block_reason = None
            self.on_event(EVENT_RECOVER, "Internet access restored; monitoring resumed", None, None)
            return True

    def _start_block(self, reason: str, duration: int, db_value: Optional[float]) -> bool:
        now = time.time()
        if self.state == STATE_BLOCKING:
            self.block_reason = reason
            self.block_end_time = now + duration
            return True

        self.state = STATE_BLOCKING
        self.block_reason = reason
        self.block_end_time = now + duration
        self._cancel_event.clear()
        if reason == "MANUAL":
            msg = "Manual internet block mode on"
        else:
            msg = "Noise threshold reached; internet block mode on"
        self.on_event(EVENT_BLOCK, msg, db_value, self.count)
        self._block_thread = threading.Thread(target=self._block_worker, name="InternetBlock", daemon=True)
        self._block_thread.start()
        return True

    def _block_worker(self) -> None:
        ok = self.wifi_block_fn()
        if not ok:
            self.on_event(EVENT_ERROR, "Failed to enable firewall block mode", None, None)
        while not self._cancel_event.is_set():
            remaining = self.get_remaining_block_seconds()
            if remaining is None or remaining <= 0:
                break
            time.sleep(min(1, remaining))

        if self._cancel_event.is_set():
            return

        ok = self.wifi_unblock_fn()
        if not ok:
            self.on_event(EVENT_ERROR, "Failed to disable firewall block mode", None, None)
        with self._lock:
            self.state = STATE_NORMAL
            self.count = 0
            self.block_end_time = None
            self.block_reason = None
        self.on_event(EVENT_RECOVER, "Internet access restored; monitoring resumed", None, None)

    def get_remaining_block_seconds(self) -> Optional[int]:
        if self.state != STATE_BLOCKING or not self.block_end_time:
            return None
        remaining = int(self.block_end_time - time.time())
        return max(remaining, 0)
