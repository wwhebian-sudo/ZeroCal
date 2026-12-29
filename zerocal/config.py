"""ZeroCal configuration, events, and cache storage."""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

CONFIG_DIR = os.path.expanduser("~/.config/zerocal")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
EVENTS_PATH = os.path.join(CONFIG_DIR, "events.json")
WEATHER_CACHE_PATH = os.path.join(CONFIG_DIR, "weather_cache.json")

_lock = threading.Lock()


DEFAULT_CITIES: List[Dict[str, Any]] = [
    {"name": "南京", "region": "江苏", "lat": 32.0607, "lon": 118.7630, "tz": "Asia/Shanghai"},
    {"name": "上海", "region": "上海", "lat": 31.2304, "lon": 121.4737, "tz": "Asia/Shanghai"},
    {"name": "北京", "region": "北京", "lat": 39.9042, "lon": 116.4074, "tz": "Asia/Shanghai"},
    {"name": "深圳", "region": "广东", "lat": 22.5431, "lon": 114.0579, "tz": "Asia/Shanghai"},
]

DEFAULT_EVENTS: List[Dict[str, Any]] = [
    {"id": "ny2027", "title": "元旦", "date": "2027-01-01", "repeat": "yearly", "color": "#FF6B6B"},
    {"id": "cny2027", "title": "春节", "date": "2027-02-06", "repeat": "none", "color": "#FF9F43"},
    {"id": "payday", "title": "发薪日", "date": "2027-01-15", "repeat": "monthly", "color": "#2ECC71"},
]


def _ensure_dir() -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)


def load_json(path: str, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data: Any) -> None:
    _ensure_dir()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


@dataclass
class Config:
    cities: List[Dict[str, Any]] = field(default_factory=lambda: [dict(c) for c in DEFAULT_CITIES])
    city_index: int = 0
    refresh_minutes: int = 20
    web_port: int = 8765
    web_enabled: bool = True
    standby_dim_seconds: int = 90
    standby_dim_level: int = 18
    normal_brightness: int = 75
    pomodoro_work_min: int = 25
    pomodoro_break_min: int = 5
    sound_enabled: bool = True
    use_24h: bool = True
    auto_geo_done: bool = False
    geo_version: int = 3
    theme: str = "ocean"  # ocean | midnight | amber | forest
    custom_quote: str = ""
    night_mode_enabled: bool = True
    night_start_hour: int = 23
    night_end_hour: int = 7
    night_brightness: int = 15
    lang: str = "zh"  # zh | en

    @property
    def current_city(self) -> Dict[str, Any]:
        if not self.cities:
            return DEFAULT_CITIES[0]
        return self.cities[self.city_index % len(self.cities)]

    @classmethod
    def load(cls) -> "Config":
        raw = load_json(CONFIG_PATH, {})
        cfg = cls()
        if isinstance(raw, dict):
            for k in asdict(cfg).keys():
                if k in raw:
                    setattr(cfg, k, raw[k])
        if not cfg.cities:
            cfg.cities = [dict(c) for c in DEFAULT_CITIES]
        cfg.city_index = cfg.city_index % len(cfg.cities)
        return cfg

    def save(self) -> None:
        with _lock:
            save_json(CONFIG_PATH, asdict(self))


def load_events() -> List[Dict[str, Any]]:
    with _lock:
        if not os.path.exists(EVENTS_PATH):
            save_json(EVENTS_PATH, DEFAULT_EVENTS)
            return [dict(e) for e in DEFAULT_EVENTS]
        raw = load_json(EVENTS_PATH, [])
        if isinstance(raw, list):
            return raw
        return []


def save_events(events: List[Dict[str, Any]]) -> None:
    with _lock:
        save_json(EVENTS_PATH, events)


def add_event(title: str, date_str: str, repeat: str = "none", color: str = "#5AC8FA") -> Dict[str, Any]:
    events = load_events()
    ev = {
        "id": uuid.uuid4().hex[:8],
        "title": title.strip()[:24] or "日程",
        "date": date_str.strip(),
        "repeat": repeat if repeat in ("none", "monthly", "yearly") else "none",
        "color": color,
    }
    events.append(ev)
    save_events(events)
    return ev


def delete_event(event_id: str) -> bool:
    events = load_events()
    new_events = [e for e in events if e.get("id") != event_id]
    if len(new_events) == len(events):
        return False
    save_events(new_events)
    return True


def load_weather_cache() -> Dict[str, Any]:
    raw = load_json(WEATHER_CACHE_PATH, {})
    return raw if isinstance(raw, dict) else {}


def save_weather_cache(cache: Dict[str, Any]) -> None:
    with _lock:
        save_json(WEATHER_CACHE_PATH, cache)
