from __future__ import annotations

import subprocess
from typing import Optional, Tuple


def _run_powershell(command: str) -> Tuple[bool, str]:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
    )
    output = (proc.stdout or proc.stderr).strip()
    return proc.returncode == 0, output


def detect_wifi_adapter() -> Optional[str]:
    cmd = (
        "Get-NetAdapter | "
        "Where-Object { ($_.InterfaceDescription -match 'Wi-Fi|Wireless|802.11') -or ($_.Name -match 'Wi-Fi|Wireless|802.11') } | "
        "Select-Object -First 1 -ExpandProperty Name"
    )
    ok, output = _run_powershell(cmd)
    if ok and output:
        return output.strip()

    proc = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True)
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            if "Name" in line:
                parts = line.split(":", 1)
                if len(parts) == 2:
                    return parts[1].strip()
    return None


def disable_wifi(adapter_name: Optional[str]) -> bool:
    if not adapter_name:
        return False
    cmd = f"Disable-NetAdapter -Name '{adapter_name}' -Confirm:$false"
    ok, _ = _run_powershell(cmd)
    if ok:
        return True
    proc = subprocess.run(
        ["netsh", "interface", "set", "interface", adapter_name, "disable"],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def enable_wifi(adapter_name: Optional[str]) -> bool:
    if not adapter_name:
        return False
    cmd = f"Enable-NetAdapter -Name '{adapter_name}' -Confirm:$false"
    ok, _ = _run_powershell(cmd)
    if ok:
        return True
    proc = subprocess.run(
        ["netsh", "interface", "set", "interface", adapter_name, "enable"],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0
