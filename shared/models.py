from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ConfigModel(BaseModel):
    threshold_db: float = Field(70.0, ge=0)
    user_offset_db: float = 0.0
    block_seconds: int = Field(120, ge=4)
    debounce_seconds: float = Field(1.0, ge=0.0)
    cooldown_seconds: float = Field(10.0, ge=0)
    internal_mic_name_regex: str = "Microphone Array|Internal|Built-in|내장|Array|Mikrofonrekke.*Intel"
    audio_source: str = "tray"
    allow_lan: bool = False
    api_token: str = ""
    service_exe_path: str = r"C:\\Program Files\\NoiseGuard\\NoiseGuardSvc.exe"
    tray_exe_path: str = r"C:\\Program Files\\NoiseGuard\\NoiseGuardTray.exe"
    edge_exe_path: str = ""
    firewall_group_name: str = "NoiseGuard Internet Block"


class StatusModel(BaseModel):
    state: str
    current_db: Optional[float]
    threshold_db: float
    user_offset_db: float
    count: int
    device_name: Optional[str]
    remaining_block_seconds: Optional[int]
    last_event_id: int
    block_seconds: int
    debounce_seconds: float
    cooldown_seconds: float
    block_reason: Optional[str] = None
    audio_source: str


class ConfigUpdateModel(BaseModel):
    threshold_db: Optional[float] = None
    user_offset_db: Optional[float] = None
    block_seconds: Optional[int] = None
    debounce_seconds: Optional[float] = None
    cooldown_seconds: Optional[float] = None
    internal_mic_name_regex: Optional[str] = None
    audio_source: Optional[str] = None
    allow_lan: Optional[bool] = None
    api_token: Optional[str] = None
    service_exe_path: Optional[str] = None
    tray_exe_path: Optional[str] = None
    edge_exe_path: Optional[str] = None
    firewall_group_name: Optional[str] = None


class EventModel(BaseModel):
    event_id: int
    event_type: str
    message: str
    db_value: Optional[float] = None
    count: Optional[int] = None
    timestamp: str
