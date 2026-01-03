from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from shared.constants import LOG_DIR, EVENT_LOG_SOURCE


def setup_logging() -> logging.Logger:
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("noise_guard")
    logger.setLevel(logging.INFO)

    log_path = os.path.join(LOG_DIR, "service.log")
    handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(threadName)s %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    try:
        import win32evtlogutil
        import win32evtlog

        win32evtlogutil.AddSourceToRegistry(
            EVENT_LOG_SOURCE,
            msgDLL=None,
            eventLogType="Application",
        )

        class EventLogHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                try:
                    win32evtlogutil.ReportEvent(
                        EVENT_LOG_SOURCE,
                        eventID=1,
                        eventCategory=0,
                        eventType=win32evtlog.EVENTLOG_INFORMATION_TYPE,
                        strings=[self.format(record)],
                    )
                except Exception:
                    pass

        event_handler = EventLogHandler()
        event_handler.setFormatter(formatter)
        logger.addHandler(event_handler)
    except Exception:
        pass

    logger.info("Logging initialized")
    return logger
