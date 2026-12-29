#!/usr/bin/env python3
"""晴历 (ZeroCal) entry point for M5Stack Cardputer Zero (320x170)."""

from __future__ import annotations

import argparse
import calendar
import datetime
import os
import signal
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from zerocal.audio import play_chime
from zerocal.config import Config, load_events
from zerocal.fb import Framebuffer
from zerocal.gfx import HEIGHT, WIDTH, draw_esc_progress, draw_toast
from zerocal.input_evdev import EvdevReader
from zerocal.sysinfo import SystemStats, get_system_stats, set_brightness
from zerocal.views import (
    PAGE_NAMES,
    render_almanac,
    render_calendar,
    render_events,
    render_forecast,
    render_standby,
    render_weather,
)
from zerocal.weather import detect_city_by_ip, fetch_weather, get_cached_weather
from zerocal.web import WebServerThread


class ZeroCalApp:
    def __init__(self, use_fb: bool = True) -> None:
        self.cfg = Config.load()
        self.use_fb = use_fb
        self.fb: Optional[Framebuffer] = Framebuffer("/dev/fb0") if use_fb else None
        self.reader: Optional[EvdevReader] = EvdevReader() if use_fb else None
        self.running = True
        self.lock = threading.Lock()

        self.page_idx = 0
        self.selected_date = datetime.date.today()
        self.event_selected = 0
        self.event_show_detail = False
        self.events: List[Dict[str, Any]] = load_events()
        self.stats: SystemStats = get_system_stats()
        self.weather: Optional[Dict[str, Any]] = get_cached_weather(self.cfg.current_city)

        self._toast_msg = ""
        self._toast_until = 0.0
        self._last_stats_at = 0.0
        self._last_weather_at = 0.0
        self._last_input_at = time.time()
        self._dimmed = False
        self._night_applied = False
        self._dirty = True
        self._last_sec = -1

        # Weather/Forecast frame cache
        self._frame_cache: Dict[str, Tuple[tuple, Image.Image]] = {}

        # Pomodoro state
        self.pomo_running = False
        self.pomo_mode = "work"
        self.pomo_total_sec = self.cfg.pomodoro_work_min * 60
        self.pomo_remaining_sec = self.pomo_total_sec
        self._pomo_last_tick = time.time()

        # Long-press ESC to exit (2.0s)
        self._esc_down_at: Optional[float] = None
        self._esc_hold_sec = 2.0

        self.web: Optional[WebServerThread] = None

    def _pomo_badge(self) -> str:
        if not self.pomo_running:
            return ""
        mins = max(1, (self.pomo_remaining_sec + 59) // 60)
        return f"{mins}m"

    def _is_night_hours(self, now: datetime.datetime) -> bool:
        if not self.cfg.night_mode_enabled:
            return False
        s, e = self.cfg.night_start_hour, self.cfg.night_end_hour
        if s > e:
            return now.hour >= s or now.hour < e
        return s <= now.hour < e

    def toast(self, msg: str, duration: float = 1.8) -> None:
        self._toast_msg = msg
        self._toast_until = time.time() + duration
        self._dirty = True

    def _wake_backlight(self) -> None:
        self._last_input_at = time.time()
        if self._dimmed:
            set_brightness(self.cfg.normal_brightness)
            self._dimmed = False
            self.stats.brightness = self.cfg.normal_brightness

    def refresh_weather_async(self, auto_geo: bool = False, force_geo: bool = False) -> None:
        def _worker() -> None:
            if force_geo or (auto_geo and (not self.cfg.auto_geo_done or self.cfg.geo_version < 3)):
                detected = detect_city_by_ip()
                if detected:
                    exists = next(
                        (i for i, c in enumerate(self.cfg.cities) if c.get("name") == detected["name"]),
                        None,
                    )
                    if exists is None:
                        self.cfg.cities.insert(0, detected)
                        self.cfg.city_index = 0
                    else:
                        self.cfg.city_index = exists
                    self.cfg.auto_geo_done = True
                    self.cfg.geo_version = 3
                    self.cfg.save()
                    if force_geo:
                        self.toast(f"已定位：{detected['name']}")
            city = self.cfg.current_city
            data = fetch_weather(city)
            with self.lock:
                if data is not None:
                    self.weather = data
                    self._last_weather_at = time.time()
                    self._frame_cache.clear()
                    self.toast(f"{city.get('name', '')} 天气已更新")
                else:
                    self.toast("天气更新失败，使用缓存")
                self._dirty = True

        threading.Thread(target=_worker, daemon=True).start()

    def _shift_month(self, delta: int) -> None:
        y = self.selected_date.year
        m = self.selected_date.month + delta
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        last_day = calendar.monthrange(y, m)[1]
        self.selected_date = datetime.date(y, m, min(self.selected_date.day, last_day))

    def _pomo_toggle(self) -> None:
        self.pomo_running = not self.pomo_running
        self._pomo_last_tick = time.time()
        self.toast("番茄钟开始" if self.pomo_running else "番茄钟暂停")

    def _pomo_reset(self) -> None:
        self.pomo_running = False
        self.pomo_mode = "work"
        self.pomo_total_sec = self.cfg.pomodoro_work_min * 60
        self.pomo_remaining_sec = self.pomo_total_sec
        self.toast("番茄钟已重置")

    def _cycle_brightness(self) -> None:
        levels = [20, 50, 75, 100]
        cur = self.cfg.normal_brightness
        nxt = levels[0]
        for lv in levels:
            if lv > cur:
                nxt = lv
                break
        self.cfg.normal_brightness = nxt
        self.cfg.save()
        set_brightness(nxt)
        self._dimmed = False
        self._night_applied = False
        self.stats.brightness = nxt
        self.toast(f"亮度 {nxt}%")

    def handle_key(self, key: str) -> None:
        self._wake_backlight()
        if key in ("1", "2", "3", "4", "5", "6"):
            self.page_idx = int(key) - 1
            self.event_show_detail = False
            self._dirty = True
            return
        if key == "r":
            self.toast("刷新天气中...")
            self.refresh_weather_async()
            return
        if key == "i":
            self.toast("正在通过 IP 重新定位...")
            self.refresh_weather_async(force_geo=True)
            return
        if key == "g":
            self.cfg.city_index = (self.cfg.city_index + 1) % len(self.cfg.cities)
            self.cfg.save()
            self.weather = get_cached_weather(self.cfg.current_city)
            self._frame_cache.clear()
            self.toast(f"切换城市：{self.cfg.current_city.get('name', '')}")
            self.refresh_weather_async()
            self._dirty = True
            return
        if key == "t":
            self.selected_date = datetime.date.today()
            self.toast("已回到今天")
            self._dirty = True
            return
        if key == "e":
            self.cfg.lang = "en" if self.cfg.lang == "zh" else "zh"
            self.cfg.save()
            self._frame_cache.clear()
            self.toast("English" if self.cfg.lang == "en" else "已切换中文")
            self._dirty = True
            return
        if key == "b":
            self._cycle_brightness()
            return
        if key == "s":
            if self.page_idx != 5:
                self.page_idx = 5
                self._dirty = True
            else:
                self._cycle_brightness()
            return

        page = PAGE_NAMES[self.page_idx]
        if page in ("calendar", "almanac"):
            if key == "LEFT":
                self.selected_date -= datetime.timedelta(days=1)
            elif key == "RIGHT":
                self.selected_date += datetime.timedelta(days=1)
            elif key == "UP":
                self.selected_date -= datetime.timedelta(days=7 if page == "calendar" else 1)
            elif key == "DOWN":
                self.selected_date += datetime.timedelta(days=7 if page == "calendar" else 1)
            elif key == "[":
                self._shift_month(-1)
            elif key == "]":
                self._shift_month(1)
            self._dirty = True
        elif page == "events":
            if self.event_show_detail:
                if key in ("ENTER", "BACK", "SPACE"):
                    self.event_show_detail = False
            else:
                if key == "UP":
                    self.event_selected = max(0, self.event_selected - 1)
                elif key == "DOWN":
                    self.event_selected = min(max(0, len(self.events) - 1), self.event_selected + 1)
                elif key == "ENTER" and self.events:
                    self.event_show_detail = True
            self._dirty = True
        elif page == "standby":
            if key == "SPACE":
                self._pomo_toggle()
            elif key == "BACK":
                self._pomo_reset()

    def _web_state(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "page": self.page_idx,
                "city_index": self.cfg.city_index,
                "city_name": self.cfg.current_city.get("name", ""),
                "cities": self.cfg.cities,
                "events": self.events,
                "brightness": self.stats.brightness,
                "time": datetime.datetime.now().strftime("%H:%M"),
                "pomo_running": self.pomo_running,
                "pomo_remaining_sec": self.pomo_remaining_sec,
                "theme": self.cfg.theme,
                "lang": self.cfg.lang,
                "pomodoro_work_min": self.cfg.pomodoro_work_min,
                "pomodoro_break_min": self.cfg.pomodoro_break_min,
                "custom_quote": self.cfg.custom_quote,
                "night_mode_enabled": self.cfg.night_mode_enabled,
            }

    def _web_dispatch(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            if path == "reload_events":
                self.events = load_events()
                self.event_selected = min(self.event_selected, max(0, len(self.events) - 1))
                self._dirty = True
                return {"ok": True}
            if path == "/api/page":
                p = int(body.get("page", 0))
                self.page_idx = max(0, min(len(PAGE_NAMES) - 1, p))
                self.event_show_detail = False
                self._wake_backlight()
                self._dirty = True
                return {"ok": True, "page": self.page_idx}
            if path == "/api/settings":
                if "theme" in body and body["theme"] in ("ocean", "midnight", "amber", "forest"):
                    self.cfg.theme = str(body["theme"])
                if "lang" in body and body["lang"] in ("zh", "en"):
                    self.cfg.lang = str(body["lang"])
                if "custom_quote" in body:
                    self.cfg.custom_quote = str(body["custom_quote"])[:40]
                if "night_mode_enabled" in body:
                    self.cfg.night_mode_enabled = bool(body["night_mode_enabled"])
                    self._night_applied = False
                if "pomodoro_work_min" in body:
                    self.cfg.pomodoro_work_min = max(1, min(120, int(body["pomodoro_work_min"])))
                    if not self.pomo_running and self.pomo_mode == "work":
                        self.pomo_total_sec = self.cfg.pomodoro_work_min * 60
                        self.pomo_remaining_sec = self.pomo_total_sec
                if "pomodoro_break_min" in body:
                    self.cfg.pomodoro_break_min = max(1, min(60, int(body["pomodoro_break_min"])))
                self.cfg.save()
                self._frame_cache.clear()
                self._dirty = True
                return {"ok": True}
            if path == "/api/city/select":
                idx = int(body.get("index", 0)) % max(1, len(self.cfg.cities))
                self.cfg.city_index = idx
                self.cfg.save()
                self.weather = get_cached_weather(self.cfg.current_city)
                self._frame_cache.clear()
                self.refresh_weather_async()
                self._dirty = True
                return {"ok": True}
            if path == "/api/city/auto_geo":
                self.toast("正在通过 IP 重新定位...")
                self.refresh_weather_async(force_geo=True)
                return {"ok": True, "city": "定位中..."}
            if path == "/api/city/add":
                city = {
                    "name": str(body.get("name", "")).strip(),
                    "region": str(body.get("region", "")).strip(),
                    "lat": float(body.get("lat", 33.95)),
                    "lon": float(body.get("lon", 118.30)),
                    "tz": str(body.get("tz", "Asia/Shanghai")),
                }
                if city["name"]:
                    self.cfg.cities.append(city)
                    self.cfg.city_index = len(self.cfg.cities) - 1
                    self.cfg.save()
                    self.weather = get_cached_weather(city)
                    self._frame_cache.clear()
                    self.refresh_weather_async()
                    self._dirty = True
                    return {"ok": True}
                return {"ok": False}
            if path == "/api/city/delete":
                idx = int(body.get("index", -1))
                if 0 <= idx < len(self.cfg.cities) and len(self.cfg.cities) > 1:
                    self.cfg.cities.pop(idx)
                    self.cfg.city_index = self.cfg.city_index % len(self.cfg.cities)
                    self.cfg.save()
                    self._frame_cache.clear()
                    self._dirty = True
                    return {"ok": True}
                return {"ok": False}
            if path == "/api/weather/refresh":
                self.refresh_weather_async()
                return {"ok": True}
            if path == "/api/pomodoro":
                act = body.get("action", "toggle")
                if act == "toggle":
                    self._pomo_toggle()
                elif act == "reset":
                    self._pomo_reset()
                self._dirty = True
                return {"ok": True}
            if path == "/api/brightness":
                val = max(5, min(100, int(body.get("value", 75))))
                self.cfg.normal_brightness = val
                self.cfg.save()
                set_brightness(val)
                self._dimmed = False
                self._night_applied = False
                self.stats.brightness = val
                self._dirty = True
                return {"ok": True}
        return {"ok": False, "error": "unknown"}

    def render_page(self, page_idx: int, now: Optional[datetime.datetime] = None) -> Image.Image:
        now = now or datetime.datetime.now()
        name = PAGE_NAMES[page_idx]
        badge = self._pomo_badge()
        city_pos = f"{self.cfg.city_index + 1}/{len(self.cfg.cities)}" if len(self.cfg.cities) > 1 else ""

        if name in ("weather", "forecast"):
            fetched_at = self.weather.get("fetched_at") if self.weather else None
            ckey = (
                name,
                self.cfg.lang,
                self.cfg.city_index,
                len(self.cfg.cities),
                fetched_at,
                now.strftime("%Y-%m-%d %H:%M"),
                self.stats.battery_pct,
                self.stats.charging,
                self.stats.wifi_ok,
                badge,
            )
            cached = self._frame_cache.get(name)
            if cached is not None and cached[0] == ckey:
                img = cached[1].copy()
            else:
                if name == "weather":
                    img = render_weather(self.weather, self.cfg.current_city, self.stats, now, page_idx, city_pos=city_pos, pomo_badge=badge, lang=self.cfg.lang)
                else:
                    img = render_forecast(self.weather, self.cfg.current_city, self.stats, now, page_idx, pomo_badge=badge, lang=self.cfg.lang)
                self._frame_cache[name] = (ckey, img.copy())
        elif name == "calendar":
            img = render_calendar(self.selected_date, self.events, self.stats, now, page_idx, theme_name=self.cfg.theme, pomo_badge=badge, lang=self.cfg.lang)
        elif name == "almanac":
            img = render_almanac(self.selected_date, self.stats, now, page_idx, theme_name=self.cfg.theme, custom_quote=self.cfg.custom_quote, pomo_badge=badge, lang=self.cfg.lang)
        elif name == "events":
            img = render_events(self.events, self.event_selected, self.event_show_detail, self.stats, now, page_idx, theme_name=self.cfg.theme, pomo_badge=badge, lang=self.cfg.lang)
        else:
            img = render_standby(
                self.weather,
                self.cfg.current_city,
                self.stats,
                now,
                self.pomo_running,
                self.pomo_mode,
                self.pomo_remaining_sec,
                self.pomo_total_sec,
                page_idx,
                theme_name=self.cfg.theme,
                lang=self.cfg.lang,
            )

        if self._esc_down_at is not None:
            prog = (time.monotonic() - self._esc_down_at) / self._esc_hold_sec
            draw_esc_progress(img, prog, lang=self.cfg.lang)
        elif time.time() < self._toast_until and self._toast_msg:
            draw_toast(img, self._toast_msg)
        return img

    def dump_screenshots(self, out_dir: str) -> None:
        os.makedirs(out_dir, exist_ok=True)
        if not self.weather:
            data = fetch_weather(self.cfg.current_city)
            if data:
                self.weather = data
        now = datetime.datetime.now()
        for i, name in enumerate(PAGE_NAMES):
            img = self.render_page(i, now)
            path = os.path.join(out_dir, f"{i + 1}_{name}.png")
            img.save(path)
            print("saved", path)

    def run(self) -> None:
        # Instant first-frame paint before slow background tasks
        set_brightness(self.cfg.night_brightness if self._is_night_hours(datetime.datetime.now()) else self.cfg.normal_brightness)
        if self.fb is not None:
            try:
                self.fb.blit(self.render_page(self.page_idx, datetime.datetime.now()))
                self._dirty = False
            except Exception:
                pass

        if self.cfg.web_enabled:
            self.web = WebServerThread(self.cfg.web_port, self._web_state, self._web_dispatch)
            self.web.start()

        self.refresh_weather_async(auto_geo=True)

        def _sig_handler(_signum: int, _frame: Any) -> None:
            self.running = False

        signal.signal(signal.SIGTERM, _sig_handler)
        signal.signal(signal.SIGINT, _sig_handler)

        try:
            while self.running:
                now_ts = time.time()
                now = datetime.datetime.now()

                if self.reader is not None:
                    poll_t = 0.03 if self._esc_down_at is not None else 0.05
                    for key, val in self.reader.poll_events(timeout=poll_t):
                        if key == "ESC":
                            if val == 1:
                                self._esc_down_at = time.monotonic()
                                self._dirty = True
                            elif val == 0:
                                if self._esc_down_at is not None:
                                    held = time.monotonic() - self._esc_down_at
                                    self._esc_down_at = None
                                    if held < self._esc_hold_sec:
                                        self.toast("长按 ESC 2秒退出", duration=1.4)
                                    self._dirty = True
                        elif val == 1 or (val == 2 and key in ("UP", "DOWN", "LEFT", "RIGHT", "[", "]")):
                            self.handle_key(key)
                else:
                    time.sleep(0.05)

                if self._esc_down_at is not None:
                    held = time.monotonic() - self._esc_down_at
                    self._dirty = True
                    if held >= self._esc_hold_sec:
                        self.running = False
                        break

                if now_ts - self._last_stats_at >= 10.0:
                    self.stats = get_system_stats()
                    self._last_stats_at = now_ts
                    self._dirty = True

                # Night eye-care auto mode (23:00-07:00)
                if self._is_night_hours(now) and not self._night_applied and now_ts - self._last_input_at >= 30.0:
                    set_brightness(self.cfg.night_brightness)
                    self._dimmed = True
                    self._night_applied = True
                    self.page_idx = 5  # Gently switch to StandBy clock
                    self._dirty = True

                if now_ts - self._last_weather_at >= self.cfg.refresh_minutes * 60:
                    self._last_weather_at = now_ts
                    self.refresh_weather_async()

                if self.pomo_running and now_ts - self._pomo_last_tick >= 1.0:
                    elapsed = int(now_ts - self._pomo_last_tick)
                    self._pomo_last_tick += elapsed
                    self.pomo_remaining_sec -= elapsed
                    if self.pomo_remaining_sec <= 0:
                        if self.pomo_mode == "work":
                            play_chime("done", self.cfg.sound_enabled)
                            self.pomo_mode = "break"
                            self.pomo_total_sec = self.cfg.pomodoro_break_min * 60
                            self.pomo_remaining_sec = self.pomo_total_sec
                            self.toast("专注完成！开始休息")
                        else:
                            play_chime("break", self.cfg.sound_enabled)
                            self.pomo_mode = "work"
                            self.pomo_total_sec = self.cfg.pomodoro_work_min * 60
                            self.pomo_remaining_sec = self.pomo_total_sec
                            self.pomo_running = False
                            self.toast("休息结束，准备下一轮")
                    self._dirty = True

                if (
                    PAGE_NAMES[self.page_idx] == "standby"
                    and not self._dimmed
                    and now_ts - self._last_input_at >= self.cfg.standby_dim_seconds
                ):
                    set_brightness(self.cfg.standby_dim_level)
                    self._dimmed = True

                if PAGE_NAMES[self.page_idx] == "standby":
                    if now.second != self._last_sec:
                        self._last_sec = now.second
                        self._dirty = True
                elif now.second == 0 and self._last_sec != 0:
                    self._last_sec = 0
                    self._dirty = True
                else:
                    self._last_sec = now.second

                if self._toast_msg and now_ts >= self._toast_until:
                    self._toast_msg = ""
                    self._dirty = True

                if self._dirty and self.fb is not None:
                    with self.lock:
                        img = self.render_page(self.page_idx, now)
                        self._dirty = False
                    self.fb.blit(img)
        finally:
            if self.fb is not None:
                try:
                    # Clear screen cleanly on exit so APPLaunch doesn't flash stale toast
                    self.fb.blit(Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0)))
                except Exception:
                    pass
            if self.web is not None:
                self.web.stop()
            if self.reader is not None:
                self.reader.close()
            if self.fb is not None:
                self.fb.close()
            os._exit(0)


def main() -> None:
    parser = argparse.ArgumentParser(description="晴历 (ZeroCal) - iOS-style calendar & weather for Cardputer Zero")
    parser.add_argument("--fb", action="store_true", help="Render directly to /dev/fb0")
    parser.add_argument("--dump", type=str, default="", help="Dump screenshots of all 6 pages to directory and exit")
    parser.add_argument("--lang", type=str, default="", help="Override language (zh|en) for dump")
    args = parser.parse_args()

    if args.dump:
        app = ZeroCalApp(use_fb=False)
        if args.lang in ("zh", "en"):
            app.cfg.lang = args.lang
        app.dump_screenshots(args.dump)
        return

    app = ZeroCalApp(use_fb=True)
    app.run()


if __name__ == "__main__":
    main()
