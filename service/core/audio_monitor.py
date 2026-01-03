from __future__ import annotations

import math
import threading
import time
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

from service.core.device_select import select_internal_mic, is_device_available


class AudioMonitor:
    def __init__(
        self,
        threshold_db: float,
        user_offset_db: float,
        debounce_seconds: float,
        cooldown_seconds: float,
        mic_regex: str,
        on_trigger: Callable[[float], None],
        on_db_update: Callable[[float], None],
        logger,
    ) -> None:
        self.threshold_db = threshold_db
        self.user_offset_db = user_offset_db
        self.debounce_seconds = debounce_seconds
        self.cooldown_seconds = cooldown_seconds
        self.mic_regex = mic_regex
        self.on_trigger = on_trigger
        self.on_db_update = on_db_update
        self.logger = logger

        self._thread = None
        self._stop_event = threading.Event()
        self._device_index = None
        self._device_name = None
        self._last_trigger_time = 0.0
        self._above_since = None
        self._last_callback_time = 0.0

    @property
    def device_name(self) -> Optional[str]:
        return self._device_name

    def update_config(self, threshold_db: float, user_offset_db: float,
                      debounce_seconds: float, cooldown_seconds: float,
                      mic_regex: str) -> None:
        self.threshold_db = threshold_db
        self.user_offset_db = user_offset_db
        self.debounce_seconds = debounce_seconds
        self.cooldown_seconds = cooldown_seconds
        self.mic_regex = mic_regex

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="AudioMonitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            if self._device_index is None or not is_device_available(self._device_index):
                self._device_index, self._device_name = select_internal_mic(self.mic_regex)
                if self._device_index is None:
                    self.logger.warning("No input device available; retrying")
                    time.sleep(2)
                    continue
                self.logger.info("Selected input device: %s (%s)", self._device_index, self._device_name)

            try:
                with sd.InputStream(
                    device=self._device_index,
                    channels=1,
                    samplerate=44100,
                    blocksize=2048,
                    callback=self._audio_callback,
                ):
                    self.logger.info("Audio stream started on device %s", self._device_name)
                    while not self._stop_event.is_set():
                        if self._last_callback_time == 0:
                            self.logger.debug("Waiting for audio callbacks...")
                        time.sleep(0.2)
            except Exception as exc:
                self.logger.error("Audio stream error: %s", exc)
                self._device_index = None
                time.sleep(1)

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        try:
            if status:
                self.logger.debug("Audio status: %s", status)
            rms = float(np.sqrt(np.mean(indata ** 2)))
            db = -120.0
            if rms > 0:
                db = 20 * math.log10(rms)
            db = db + self.user_offset_db
            self._last_callback_time = time.time()
            self.on_db_update(db)
        except Exception as exc:
            self.logger.error("Audio callback error: %s", exc)

        now = time.time()
        if db >= self.threshold_db:
            if self._above_since is None:
                self._above_since = now
            if (now - self._above_since) >= self.debounce_seconds:
                if (now - self._last_trigger_time) >= self.cooldown_seconds:
                    self._last_trigger_time = now
                    self.on_trigger(db)
        else:
            self._above_since = None
