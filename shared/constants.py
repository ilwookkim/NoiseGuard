from __future__ import annotations

SERVICE_NAME = "NoiseGuardSvc"
SERVICE_DISPLAY_NAME = "Noise Guard Service"
SERVICE_DESCRIPTION = "Monitors noise and controls Wi-Fi blocking based on thresholds."

TRAY_APP_NAME = "NoiseGuardTray"
API_PORT = 8787
API_HOST_LOCAL = "127.0.0.1"
API_HOST_LAN = "0.0.0.0"

PROGRAM_DATA_DIR = r"C:\ProgramData\NoiseGuard"
CONFIG_PATH = PROGRAM_DATA_DIR + r"\config.json"
AUTH_PATH = PROGRAM_DATA_DIR + r"\auth.json"
TRAY_AUTH_PATH = PROGRAM_DATA_DIR + r"\tray_auth.json"
LOG_DIR = PROGRAM_DATA_DIR + r"\logs"

EVENT_LOG_SOURCE = "NoiseGuard"

DEFAULT_CONFIG = {
    "threshold_db": 70.0,
    "user_offset_db": 70.0,
    "block_seconds": 120,
    "debounce_seconds": 1.0,
    "cooldown_seconds": 10.0,
    "internal_mic_name_regex": "Microphone Array|Internal|Built-in|내장|Array|Mikrofonrekke.*Intel",
    "audio_source": "tray",
    "allow_lan": False,
    "api_token": "",
    "service_exe_path": r"C:\\Program Files\\NoiseGuard\\NoiseGuardSvc.exe",
    "tray_exe_path": r"C:\\Program Files\\NoiseGuard\\NoiseGuardTray.exe",
    "edge_exe_path": "",
    "firewall_group_name": "NoiseGuard Internet Block",
}

STATE_NORMAL = "NORMAL"
STATE_BLOCKING = "BLOCKING"
STATE_PAUSED = "PAUSED"

EVENT_WARNING = "warning"
EVENT_BLOCK = "block"
EVENT_RECOVER = "recover"
EVENT_ERROR = "error"
