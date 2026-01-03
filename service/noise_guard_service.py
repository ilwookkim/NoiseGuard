from __future__ import annotations

import os
import sys
import threading
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import servicemanager
import win32event
import win32service
import win32serviceutil
import win32timezone
import uvicorn

from service.core.audio_monitor import AudioMonitor
from service.core.config import load_config, save_config
from service.core.auth_store import load_auth
from service.core.logging_setup import setup_logging
from service.core.state_machine import StateMachine
from service.core.firewall_control import detect_edge_path, ensure_rules_exist, enable_block_mode, disable_block_mode
from service.core.api_server import create_app, EventBroker
from shared.constants import SERVICE_NAME, SERVICE_DISPLAY_NAME, SERVICE_DESCRIPTION, API_HOST_LOCAL, API_HOST_LAN, API_PORT, EVENT_WARNING, EVENT_BLOCK, EVENT_RECOVER, EVENT_ERROR
from shared.models import StatusModel, ConfigModel, ConfigUpdateModel


class NoiseGuardCore:
    def __init__(self) -> None:
        self.logger = setup_logging()
        self.config = load_config()
        load_auth()
        self.current_db = None
        self.device_name = None
        self.broker = EventBroker()
        self.state_machine = StateMachine(
            block_seconds=self.config.block_seconds,
            on_event=self._on_event,
            wifi_block_fn=self._enable_block_mode,
            wifi_unblock_fn=self._disable_block_mode,
            logger=self.logger,
        )

        self.audio_monitor = AudioMonitor(
            threshold_db=self.config.threshold_db,
            user_offset_db=self.config.user_offset_db,
            debounce_seconds=self.config.debounce_seconds,
            cooldown_seconds=self.config.cooldown_seconds,
            mic_regex=self.config.internal_mic_name_regex,
            on_trigger=self.state_machine.handle_trigger,
            on_db_update=self._on_db_update,
            logger=self.logger,
        )

    def _on_db_update(self, db_value: float) -> None:
        self.current_db = db_value
        self.device_name = self.audio_monitor.device_name

    def _resolve_firewall_paths(self) -> tuple[str, str, str]:
        service_path = self.config.service_exe_path or ""
        tray_path = self.config.tray_exe_path or ""
        edge_path = detect_edge_path(self.config.edge_exe_path or "")
        group = self.config.firewall_group_name

        if service_path and not os.path.exists(service_path):
            self.logger.warning("Service exe path not found: %s", service_path)
            service_path = sys.executable

        if tray_path and not os.path.exists(tray_path):
            self.logger.warning("Tray exe path not found: %s", tray_path)
            tray_path = sys.executable

        if not edge_path:
            self.logger.warning("Edge exe path not found; check edge_exe_path in config")
            edge_path = ""

        return service_path, tray_path, edge_path, group

    def _enable_block_mode(self) -> bool:
        service_path, tray_path, edge_path, group = self._resolve_firewall_paths()
        ok = ensure_rules_exist(service_path, tray_path, edge_path, group, self.logger)
        if not ok:
            return False
        ok = enable_block_mode(group, self.logger)
        self.logger.info("Firewall block mode enable: %s", ok)
        return ok

    def _disable_block_mode(self) -> bool:
        _, _, _, group = self._resolve_firewall_paths()
        ok = disable_block_mode(group, self.logger)
        self.logger.info("Firewall block mode disable: %s", ok)
        return ok

    def _on_event(self, event_type: str, message: str, db_value, count) -> None:
        self.logger.info("Event %s: %s", event_type, message)
        self.broker.add(event_type, message, db_value, count)

    def start(self) -> None:
        if self.config.audio_source == "service":
            self.audio_monitor.start()
        else:
            self.logger.info("Audio source set to tray; service monitor disabled")

    def stop(self) -> None:
        if self.config.audio_source == "service":
            self.audio_monitor.stop()

    def update_config(self, cfg: ConfigUpdateModel) -> ConfigModel:
        try:
            current = self.config.dict()
            updates = cfg.dict(exclude_none=True)
            current.update(updates)
            self.config = ConfigModel(**current)
            save_config(self.config)
            if self.config.audio_source == "service":
                self.audio_monitor.update_config(
                    threshold_db=self.config.threshold_db,
                    user_offset_db=self.config.user_offset_db,
                    debounce_seconds=self.config.debounce_seconds,
                    cooldown_seconds=self.config.cooldown_seconds,
                    mic_regex=self.config.internal_mic_name_regex,
                )
            self.state_machine.update_config(self.config.block_seconds)
            return self.config
        except Exception as exc:
            self.logger.exception("Update config failed: %s", exc)
            raise

    def pause(self) -> None:
        self.state_machine.pause()

    def resume(self) -> None:
        self.state_machine.resume()

    def trigger_test(self) -> None:
        self._on_event(EVENT_WARNING, "Test toast event", self.current_db, self.state_machine.count)
    
    def trigger_block_on(self) -> bool:
        return self._enable_block_mode()

    def trigger_block_off(self) -> bool:
        return self._disable_block_mode()

    def trigger_block_now(self) -> bool:
        return self.state_machine.manual_block(self.config.block_seconds)

    def trigger_unblock_now(self) -> bool:
        return self.state_machine.manual_unblock()

    def update_noise_level(self, db_value: float, device_name: str) -> None:
        self.current_db = db_value
        if device_name:
            self.device_name = device_name

    def trigger_noise_event(self, db_value: float) -> None:
        self.current_db = db_value
        self.state_machine.handle_trigger(db_value)

    def status(self) -> StatusModel:
        return StatusModel(
            state=self.state_machine.state,
            current_db=self.current_db,
            threshold_db=self.config.threshold_db,
            user_offset_db=self.config.user_offset_db,
            count=self.state_machine.count,
            device_name=self.device_name,
            remaining_block_seconds=self.state_machine.get_remaining_block_seconds(),
            last_event_id=self.broker.last_event_id,
            block_seconds=self.config.block_seconds,
            debounce_seconds=self.config.debounce_seconds,
            cooldown_seconds=self.config.cooldown_seconds,
            block_reason=self.state_machine.block_reason,
            audio_source=self.config.audio_source,
        )


class NoiseGuardService(win32serviceutil.ServiceFramework):
    _svc_name_ = SERVICE_NAME
    _svc_display_name_ = SERVICE_DISPLAY_NAME
    _svc_description_ = SERVICE_DESCRIPTION

    def __init__(self, args):
        super().__init__(args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        self.core = NoiseGuardCore()
        self.server_thread = None

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)

    def SvcDoRun(self):
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )
        self.core.start()
        self._start_api()
        win32event.WaitForSingleObject(self.hWaitStop, win32event.INFINITE)
        self.core.stop()

    def _start_api(self) -> None:
        config = self.core.config
        if config.allow_lan:
            ensure_token(config)
        host = API_HOST_LAN if config.allow_lan else API_HOST_LOCAL
        app = create_app(
            state_provider=self.core.status,
            config_provider=lambda: self.core.config,
            update_config=self.core.update_config,
            pause_fn=self.core.pause,
            resume_fn=self.core.resume,
            trigger_test_fn=self.core.trigger_test,
            trigger_block_on=self.core.trigger_block_on,
            trigger_block_off=self.core.trigger_block_off,
            trigger_block_now=self.core.trigger_block_now,
            trigger_unblock_now=self.core.trigger_unblock_now,
            update_noise_level=self.core.update_noise_level,
            trigger_noise_event=self.core.trigger_noise_event,
            broker=self.core.broker,
            logger=self.core.logger,
        )
        self.server_thread = threading.Thread(
            target=uvicorn.run,
            kwargs={
                "app": app,
                "host": host,
                "port": API_PORT,
                "log_level": "warning",
                "log_config": None,
            },
            daemon=True,
        )
        self.server_thread.start()


def run_console() -> None:
    core = NoiseGuardCore()
    core.start()

    # Mirror logs to console for debugging audio capture.
    import logging
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    core.logger.addHandler(stream_handler)

    def _print_levels():
        while True:
            db = core.current_db
            device = core.device_name
            print(f"[Level] dBFS={db} device={device}")
            time.sleep(1)

    threading.Thread(target=_print_levels, daemon=True).start()

    app = create_app(
        state_provider=core.status,
        config_provider=lambda: core.config,
        update_config=core.update_config,
        pause_fn=core.pause,
        resume_fn=core.resume,
        trigger_test_fn=core.trigger_test,
        trigger_block_on=core.trigger_block_on,
        trigger_block_off=core.trigger_block_off,
        trigger_block_now=core.trigger_block_now,
        trigger_unblock_now=core.trigger_unblock_now,
        update_noise_level=core.update_noise_level,
        trigger_noise_event=core.trigger_noise_event,
        broker=core.broker,
        logger=core.logger,
    )
    config = core.config
    host = API_HOST_LAN if config.allow_lan else API_HOST_LOCAL
    uvicorn.run(app, host=host, port=API_PORT, log_level="info", log_config=None)


def _write_boot_error(message: str) -> None:
    try:
        os.makedirs(os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "NoiseGuard", "logs"), exist_ok=True)
        path = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "NoiseGuard", "logs", "service_boot.log")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        args = [arg.lower() for arg in sys.argv[1:]]
        if "console" in args:
            run_console()
        elif any(cmd in args for cmd in ("install", "update", "remove", "start", "stop", "restart", "debug")):
            win32serviceutil.HandleCommandLine(NoiseGuardService)
        else:
            servicemanager.Initialize()
            servicemanager.PrepareToHostSingle(NoiseGuardService)
            servicemanager.StartServiceCtrlDispatcher()
    except Exception as exc:
        _write_boot_error(f"Service boot error: {exc}")
        raise
