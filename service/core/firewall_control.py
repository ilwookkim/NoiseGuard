from __future__ import annotations

import subprocess
import os
from typing import Optional, Tuple


def _run_powershell(command: str) -> Tuple[bool, str]:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
    )
    output = (proc.stdout or proc.stderr).strip()
    return proc.returncode == 0, output


def _remove_group(group_name: str) -> None:
    _run_powershell(f"Get-NetFirewallRule -Group '{group_name}' | Remove-NetFirewallRule")


def detect_edge_path(configured_path: str = "") -> Optional[str]:
    candidates = [
        configured_path,
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def ensure_rules_exist(service_exe: str, tray_exe: str, edge_exe: str, group_name: str, logger) -> bool:
    # Recreate rules to avoid duplicates and ensure known-good state.
    _remove_group(group_name)

    block_rule = (
        "New-NetFirewallRule -DisplayName 'NoiseGuard Block All Outbound' "
        "-Direction Outbound -Action Block -Program Any -Profile Any "
        "-RemoteAddress Internet "
        f"-Group '{group_name}'"
    )
    ok, out = _run_powershell(block_rule)
    if not ok:
        logger.error("Failed to create block rule: %s", out)
        return False

    allow_rules = []
    if service_exe:
        allow_rules.append(
            "New-NetFirewallRule -DisplayName 'NoiseGuard Allow Service' "
            "-Direction Outbound -Action Allow "
            f"-Program '{service_exe}' -Profile Any -OverrideBlockRules True "
            f"-Group '{group_name}'"
        )
    if tray_exe:
        allow_rules.append(
            "New-NetFirewallRule -DisplayName 'NoiseGuard Allow Tray' "
            "-Direction Outbound -Action Allow "
            f"-Program '{tray_exe}' -Profile Any -OverrideBlockRules True "
            f"-Group '{group_name}'"
        )
    if edge_exe:
        allow_rules.append(
            "New-NetFirewallRule -DisplayName 'NoiseGuard Allow Edge' "
            "-Direction Outbound -Action Allow "
            f"-Program '{edge_exe}' -Profile Any -OverrideBlockRules True "
            f"-Group '{group_name}'"
        )

    for rule in allow_rules:
        ok, out = _run_powershell(rule)
        if not ok:
            logger.error("Failed to create allow rule: %s", out)
            return False

    return True


def enable_block_mode(group_name: str, logger) -> bool:
    ok, out = _run_powershell(f"Enable-NetFirewallRule -Group '{group_name}'")
    if not ok:
        logger.error("Failed to enable firewall group: %s", out)
    return ok


def disable_block_mode(group_name: str, logger) -> bool:
    ok, out = _run_powershell(f"Disable-NetFirewallRule -Group '{group_name}'")
    if not ok:
        logger.error("Failed to disable firewall group: %s", out)
    return ok


def get_block_mode_state(group_name: str) -> Optional[bool]:
    ok, out = _run_powershell(
        f"Get-NetFirewallRule -Group '{group_name}' | Select-Object -First 1 -ExpandProperty Enabled"
    )
    if not ok or not out:
        return None
    return out.strip().lower() == "true"


def ensure_rule_group(service_exe: str, tray_exe: str, edge_exe: str, group_name: str, logger) -> bool:
    return ensure_rules_exist(service_exe, tray_exe, edge_exe, group_name, logger)


def is_block_enabled(group_name: str) -> Optional[bool]:
    return get_block_mode_state(group_name)


def self_test_block_mode(group_name: str) -> str:
    return "Manual test: verify Edge can access Internet while other apps are blocked."
