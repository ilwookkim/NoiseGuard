from __future__ import annotations

import json
import os
from typing import Any, Dict

from shared.constants import CONFIG_PATH, DEFAULT_CONFIG, PROGRAM_DATA_DIR
from shared.models import ConfigModel


def ensure_program_data() -> None:
    os.makedirs(PROGRAM_DATA_DIR, exist_ok=True)


def load_config() -> ConfigModel:
    ensure_program_data()
    if not os.path.exists(CONFIG_PATH):
        config = ConfigModel(**DEFAULT_CONFIG)
        save_config(config)
        return config
    with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    merged: Dict[str, Any] = {**DEFAULT_CONFIG, **data}
    return ConfigModel(**merged)


def save_config(config: ConfigModel) -> None:
    ensure_program_data()
    temp_path = CONFIG_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        payload = config.dict()
        if payload.get("edge_exe_path", "") == "":
            payload.pop("edge_exe_path", None)
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    os.replace(temp_path, CONFIG_PATH)


def ensure_token(config: ConfigModel) -> ConfigModel:
    if not config.api_token:
        config.api_token = secrets.token_urlsafe(24)
        save_config(config)
    return config
