from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Optional

import bcrypt

from shared.constants import AUTH_PATH, PROGRAM_DATA_DIR


@dataclass
class AuthInfo:
    username: str
    password_hash: str
    jwt_secret: str
    jwt_exp_hours: int
    failed_attempts: int
    lock_until: float


def _ensure_dir() -> None:
    os.makedirs(PROGRAM_DATA_DIR, exist_ok=True)


def _default_auth() -> AuthInfo:
    hashed = bcrypt.hashpw(b"1234", bcrypt.gensalt()).decode("utf-8")
    return AuthInfo(
        username="admin",
        password_hash=hashed,
        jwt_secret=secrets.token_urlsafe(32),
        jwt_exp_hours=24,
        failed_attempts=0,
        lock_until=0.0,
    )


def load_auth() -> AuthInfo:
    _ensure_dir()
    if not os.path.exists(AUTH_PATH):
        auth = _default_auth()
        save_auth(auth)
        return auth
    with open(AUTH_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return AuthInfo(
        username=data.get("username", "admin"),
        password_hash=data.get("password_hash", _default_auth().password_hash),
        jwt_secret=data.get("jwt_secret", secrets.token_urlsafe(32)),
        jwt_exp_hours=int(data.get("jwt_exp_hours", 24)),
        failed_attempts=int(data.get("failed_attempts", 0)),
        lock_until=float(data.get("lock_until", 0.0)),
    )


def save_auth(auth: AuthInfo) -> None:
    _ensure_dir()
    payload = {
        "username": auth.username,
        "password_hash": auth.password_hash,
        "jwt_secret": auth.jwt_secret,
        "jwt_exp_hours": auth.jwt_exp_hours,
        "failed_attempts": auth.failed_attempts,
        "lock_until": auth.lock_until,
    }
    temp_path = AUTH_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    os.replace(temp_path, AUTH_PATH)


def verify_password(auth: AuthInfo, password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), auth.password_hash.encode("utf-8"))


def update_password(auth: AuthInfo, new_password: str) -> AuthInfo:
    auth.password_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    auth.failed_attempts = 0
    auth.lock_until = 0.0
    save_auth(auth)
    return auth


def register_failure(auth: AuthInfo, max_attempts: int, lock_seconds: int) -> AuthInfo:
    auth.failed_attempts += 1
    if auth.failed_attempts >= max_attempts:
        auth.lock_until = time.time() + lock_seconds
    save_auth(auth)
    return auth


def clear_failures(auth: AuthInfo) -> AuthInfo:
    auth.failed_attempts = 0
    auth.lock_until = 0.0
    save_auth(auth)
    return auth
