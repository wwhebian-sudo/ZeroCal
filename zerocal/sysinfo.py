"""System telemetry helpers for Cardputer Zero (battery, Wi-Fi, IP, backlight)."""

from __future__ import annotations

import glob
import os
import socket
import subprocess
from dataclasses import dataclass
from typing import Optional


@dataclass
class SystemStats:
    battery_pct: Optional[int] = None
    charging: bool = False
    wifi_ok: bool = False
    ip: str = ""
    brightness: int = 75


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def get_battery() -> tuple[Optional[int], bool]:
    base = "/sys/class/power_supply/bq27220-0"
    if not os.path.isdir(base):
        candidates = glob.glob("/sys/class/power_supply/*")
        base = candidates[0] if candidates else ""
    if not base:
        return None, False
    cap = _read_text(os.path.join(base, "capacity"))
    status = _read_text(os.path.join(base, "status"))
    pct = int(cap) if cap.isdigit() else None
    charging = status.lower() in ("charging", "full")
    return pct, charging


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(("223.5.5.5", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            out = subprocess.check_output(["hostname", "-I"], timeout=1.0).decode().strip()
            return out.split()[0] if out else ""
        except Exception:
            return ""


def _backlight_dir() -> str:
    p = "/sys/class/backlight/backlight"
    if os.path.isdir(p):
        return p
    dirs = glob.glob("/sys/class/backlight/*")
    return dirs[0] if dirs else ""


def get_brightness() -> int:
    d = _backlight_dir()
    if not d:
        return 75
    cur = _read_text(os.path.join(d, "brightness"))
    mx = _read_text(os.path.join(d, "max_brightness"))
    try:
        c = int(cur)
        m = max(1, int(mx))
        return int(round(c * 100 / m))
    except Exception:
        return 75


def set_brightness(percent: int) -> bool:
    d = _backlight_dir()
    if not d:
        return False
    percent = max(0, min(100, int(percent)))
    mx_txt = _read_text(os.path.join(d, "max_brightness"))
    try:
        mx = max(1, int(mx_txt))
        val = int(round(percent * mx / 100))
        with open(os.path.join(d, "brightness"), "w", encoding="utf-8") as f:
            f.write(str(val))
        return True
    except Exception:
        return False


def get_system_stats() -> SystemStats:
    pct, chg = get_battery()
    ip = get_local_ip()
    return SystemStats(
        battery_pct=pct,
        charging=chg,
        wifi_ok=bool(ip and not ip.startswith("127.")),
        ip=ip,
        brightness=get_brightness(),
    )
