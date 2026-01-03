from __future__ import annotations

import re
from typing import Optional, Tuple

import sounddevice as sd


def list_input_devices():
    devices = sd.query_devices()
    return [
        (idx, d)
        for idx, d in enumerate(devices)
        if d.get("max_input_channels", 0) > 0
    ]


def select_internal_mic(regex_pattern: str) -> Tuple[Optional[int], Optional[str]]:
    pattern = re.compile(regex_pattern, re.IGNORECASE)
    candidates = list_input_devices()
    if not candidates:
        return None, None

    def rank(name: str) -> int:
        if re.search(r"array", name, re.IGNORECASE):
            return 0
        if re.search(r"internal|built-in|내장", name, re.IGNORECASE):
            return 1
        return 2

    matches = []
    for idx, info in candidates:
        name = info.get("name", "")
        if pattern.search(name):
            matches.append((rank(name), idx, name))

    if matches:
        matches.sort()
        _, idx, name = matches[0]
        return idx, name

    idx, info = candidates[0]
    return idx, info.get("name")


def is_device_available(device_index: int) -> bool:
    try:
        info = sd.query_devices(device_index)
    except Exception:
        return False
    return info.get("max_input_channels", 0) > 0
