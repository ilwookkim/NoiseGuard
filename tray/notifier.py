from __future__ import annotations

import logging

try:
    from winotify import Notification
except Exception:
    Notification = None


class ToastNotifierWrapper:
    def __init__(self) -> None:
        self.logger = logging.getLogger("noise_guard_tray")

    def notify(self, title: str, message: str) -> bool:
        if not Notification:
            self.logger.warning("Toast unavailable: %s - %s", title, message)
            return False
        try:
            toast = Notification(app_id="NoiseGuard", title=title, msg=message)
            toast.show()
            return True
        except Exception as exc:
            self.logger.error("Toast failed: %s", exc)
            return False
