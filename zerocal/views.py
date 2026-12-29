"""Six iOS-inspired 320x170 views for 晴历 (ZeroCal) with aggressive caching & themes."""

from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from .calendar_data import DayDetail, WEEKDAYS_CN, build_month_grid, event_matches_date, get_day_detail, upcoming_events
from .gfx import (
    HEIGHT,
    WIDTH,
    draw_page_dots,
    draw_status_bar,
    draw_weather_icon,
    font,
    get_theme,
    glass_card,
    make_gradient,
    sky_palette,
)
from .i18n import AQI_EN, MONTHS_EN, WEEKDAYS_EN, WEEKDAY_FULL_EN, WIND_EN, WMO_EN
from .sysinfo import SystemStats
from .weather import aqi_label, is_night_now, life_advice, smart_alert, weather_info, wind_dir_cn

PAGE_NAMES = ["weather", "forecast", "calendar", "almanac", "events", "standby"]
WEEKDAY_SHORT = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# Cache the 42-cell calendar grid layer per (year, month, today, event_sig, theme)
_CAL_BASE_CACHE: Dict[tuple, Image.Image] = {}


def _fmt_deg(val: float) -> str:
    return f"{int(round(val))}°"


def _temp_color(t: float) -> Tuple[int, int, int]:
    stops = [
        (-5, (96, 165, 250)),
        (8, (56, 189, 248)),
        (16, (74, 222, 128)),
        (24, (250, 204, 21)),
        (33, (248, 113, 113)),
    ]
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t0 <= t <= t1:
            f = (t - t0) / (t1 - t0)
            return tuple(int(c0[k] + (c1[k] - c0[k]) * f) for k in range(3))  # type: ignore
    return (255, 255, 255)


def _current_weather_meta(weather: Optional[Dict[str, Any]]) -> Tuple[int, str, str, bool]:
    if not weather:
        return 0, "暂无数据", "cloud", False
    cur = weather.get("current", {})
    code = int(cur.get("weather_code", 0) or 0)
    desc, icon = weather_info(code)
    night = is_night_now(weather)
    return code, desc, icon, night


def render_weather(
    weather: Optional[Dict[str, Any]],
    city: Dict[str, Any],
    stats: SystemStats,
    now: datetime.datetime,
    page_idx: int,
    city_pos: str = "",
    pomo_badge: str = "",
    lang: str = "zh",
) -> Image.Image:
    code, desc, icon, night = _current_weather_meta(weather)
    if lang == "en":
        desc = WMO_EN.get(code, desc)
    top, bot, accent = sky_palette(icon, night)
    img = make_gradient(top, bot, stars=night)
    d = ImageDraw.Draw(img)

    title = f"◎ {city.get('name', '宿迁')}"
    if city_pos:
        title += f" {city_pos}"
    draw_status_bar(d, title, now.strftime("%H:%M"), stats.battery_pct, stats.charging, stats.wifi_ok, page_idx, pomo_badge=pomo_badge, lang=lang)

    if not weather:
        glass_card(img, (16, 40, 304, 126), radius=12)
        d = ImageDraw.Draw(img)
        msg = "Loading weather..." if lang == "en" else "正在获取天气数据..."
        tw = d.textlength(msg, font=font(14, bold=True))
        d.text(((WIDTH - tw) // 2, 68), msg, font=font(14, bold=True), fill=(240, 246, 255))
        sub = "Press R to refresh" if lang == "en" else "按 R 刷新 · 请检查网络连接"
        sw = d.textlength(sub, font=font(10))
        d.text(((WIDTH - sw) // 2, 92), sub, font=font(10), fill=(195, 210, 232))
        draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
        return img

    cur = weather.get("current", {})
    daily = weather.get("daily", {})
    hourly = weather.get("hourly", {})
    aqi = weather.get("aqi", {})

    temp = cur.get("temperature_2m", 0.0)
    feels = cur.get("apparent_temperature", temp)
    hum = cur.get("relative_humidity_2m", 0)
    wind = cur.get("wind_speed_10m", 0)
    uv = cur.get("uv_index", 0) or 0
    tmax = (daily.get("temperature_2m_max") or [temp])[0]
    tmin = (daily.get("temperature_2m_min") or [temp])[0]
    us_aqi = aqi.get("us_aqi")
    aqi_txt, aqi_col = aqi_label(int(us_aqi) if us_aqi is not None else None)

    draw_weather_icon(d, icon, 44, 52, size=48, is_night=night)
    t_str = _fmt_deg(temp)
    d.text((78, 22), t_str, font=font(42, bold=True), fill=(255, 255, 255))
    tw = d.textlength(t_str, font=font(42, bold=True))
    tx = int(84 + tw)
    d.text((tx, 29), desc, font=font(14, bold=True), fill=(248, 252, 255))

    # Smart weather alert badge (upcoming rain or tomorrow temp swing)
    alert = smart_alert(weather, now)
    if alert:
        al_x = tx + int(d.textlength(desc, font=font(14, bold=True))) + 8
        al_w = int(d.textlength(alert, font=font(8, bold=True))) + 10
        if al_x + al_w < WIDTH - 6:
            d.rounded_rectangle((al_x, 31, al_x + al_w, 45), radius=6, fill=(245, 158, 11))
            d.text((al_x + 5, 33), alert, font=font(8, bold=True), fill=(24, 18, 8))

    feels_lbl = f"Feels {_fmt_deg(feels)}" if lang == "en" else f"体感{_fmt_deg(feels)}"
    upd_lbl = f"Upd {weather.get('fetched_str', '--:--')} · G:City E:中" if lang == "en" else f"更新 {weather.get('fetched_str', '--:--')} · G切城 E:EN"
    d.text((tx, 49), f"↑{_fmt_deg(tmax)} ↓{_fmt_deg(tmin)}  {feels_lbl}", font=font(10), fill=(215, 230, 248))
    d.text((tx, 64), upd_lbl, font=font(8), fill=(185, 206, 230))

    aqi_disp = AQI_EN.get(aqi_txt, aqi_txt) if lang == "en" else aqi_txt
    pills = [
        (f"{'Hum' if lang == 'en' else '湿'} {int(hum)}%", (215, 232, 252)),
        (f"{'Wind' if lang == 'en' else '风'} {wind:.0f}km/h", (215, 232, 252)),
        (f"UV {uv:.0f}", (255, 220, 120)),
        (f"AQI {int(us_aqi) if us_aqi is not None else '--'} {aqi_disp}", aqi_col),
    ]
    px = 8
    py = 82
    f_pill = font(9, bold=True)
    for txt, col in pills:
        pw = int(d.textlength(txt, font=f_pill) + 12)
        if px + pw > WIDTH - 6:
            break
        glass_card(img, (px, py, px + pw, py + 17), radius=8, fill=(0, 0, 0, 62), outline=(255, 255, 255, 45))
        d = ImageDraw.Draw(img)
        d.text((px + 6, py + 3), txt, font=f_pill, fill=col)
        px += pw + 4

    glass_card(img, (8, 104, WIDTH - 8, HEIGHT - 16), radius=10, fill=(10, 18, 34, 110), outline=(255, 255, 255, 38))
    d = ImageDraw.Draw(img)
    times = hourly.get("time", []) or []
    htemps = hourly.get("temperature_2m", []) or []
    hpops = hourly.get("precipitation_probability", []) or []

    now_key = now.strftime("%Y-%m-%dT%H:00")
    start_idx = 0
    for i, ts in enumerate(times):
        if ts >= now_key:
            start_idx = i
            break
    slice_n = min(8, len(times) - start_idx)
    if slice_n > 0:
        col_w = (WIDTH - 28) / slice_n
        st = [float(htemps[start_idx + i]) for i in range(slice_n)]
        lo, hi = min(st), max(st)
        span = max(1.0, hi - lo)
        pts: List[Tuple[float, float]] = []
        for i in range(slice_n):
            cx = 14 + col_w * (i + 0.5)
            hh = times[start_idx + i].split("T")[1][:2]
            lbl = ("Now" if lang == "en" else "现在") if i == 0 else (f"{hh}h" if lang == "en" else f"{hh}时")
            lw = d.textlength(lbl, font=font(8))
            d.text((cx - lw / 2, 108), lbl, font=font(8), fill=(255, 255, 255) if i == 0 else (188, 206, 230))
            ty = 141 - (st[i] - lo) / span * 10
            pts.append((cx, ty))
            tt = _fmt_deg(st[i])
            tw2 = d.textlength(tt, font=font(8, bold=True))
            d.text((cx - tw2 / 2, ty - 12), tt, font=font(8, bold=True), fill=(255, 255, 255))
            pop = int(hpops[start_idx + i] or 0) if start_idx + i < len(hpops) else 0
            if pop > 0:
                bh = max(2, int(pop / 100 * 10))
                d.rounded_rectangle((cx - 4, 150 - bh, cx + 4, 150), radius=1, fill=(96, 182, 255))
                if pop >= 20:
                    pt = f"{pop}%"
                    pw2 = d.textlength(pt, font=font(7))
                    d.text((cx - pw2 / 2, 141), pt, font=font(7), fill=(165, 216, 255))
        if len(pts) >= 2:
            d.line(pts, fill=accent, width=2)
            for px0, py0 in pts:
                d.ellipse((px0 - 2, py0 - 2, px0 + 2, py0 + 2), fill=(255, 255, 255))

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img


def render_forecast(
    weather: Optional[Dict[str, Any]],
    city: Dict[str, Any],
    stats: SystemStats,
    now: datetime.datetime,
    page_idx: int,
    pomo_badge: str = "",
    lang: str = "zh",
) -> Image.Image:
    _, _, icon, night = _current_weather_meta(weather)
    top, bot, _ = sky_palette(icon, night)
    img = make_gradient(top, bot, stars=night)
    d = ImageDraw.Draw(img)

    hdr = f"7-Day · {city.get('name', '宿迁')}" if lang == "en" else f"7日预报 · {city.get('name', '宿迁')}"
    draw_status_bar(d, hdr, now.strftime("%H:%M"), stats.battery_pct, stats.charging, stats.wifi_ok, page_idx, pomo_badge=pomo_badge, lang=lang)

    if not weather:
        glass_card(img, (16, 48, 304, 118), radius=12)
        d = ImageDraw.Draw(img)
        d.text((100, 74), "No data, press R" if lang == "en" else "暂无预报数据，按 R 刷新", font=font(11), fill=(230, 240, 255))
        draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
        return img

    daily = weather.get("daily", {})
    cur = weather.get("current", {})
    aqi = weather.get("aqi", {})

    glass_card(img, (8, 22, 198, HEIGHT - 16), radius=10, fill=(10, 18, 34, 128), outline=(255, 255, 255, 36))
    d = ImageDraw.Draw(img)
    dates = daily.get("time", [])[:7]
    tmaxs = daily.get("temperature_2m_max", [])[:7]
    tmins = daily.get("temperature_2m_min", [])[:7]
    codes = daily.get("weather_code", [])[:7]
    pops = daily.get("precipitation_probability_max", [])[:7]

    if dates:
        g_min = min(tmins)
        g_max = max(tmaxs)
        g_span = max(1.0, g_max - g_min)
        row_h = 18
        y0 = 26
        for i, ds in enumerate(dates):
            dt = datetime.date.fromisoformat(ds)
            day_lbl = ("Today" if lang == "en" else "今天") if i == 0 else (WEEKDAY_FULL_EN[dt.weekday()] if lang == "en" else WEEKDAY_SHORT[dt.weekday()])
            y = y0 + i * row_h
            d.text((14, y + 1), day_lbl, font=font(9, bold=(i == 0)), fill=(255, 255, 255) if i == 0 else (210, 224, 242))
            _, ic = weather_info(int(codes[i] or 0))
            draw_weather_icon(d, ic, 52, y + 7, size=14, is_night=False)
            pop = int(pops[i] or 0) if i < len(pops) else 0
            if pop >= 30:
                d.text((62, y + 2), f"{pop}%", font=font(7), fill=(125, 200, 255))
            d.text((82, y + 1), _fmt_deg(tmins[i]), font=font(9), fill=(180, 202, 228))
            bx0, bx1 = 104, 166
            bw = bx1 - bx0
            d.rounded_rectangle((bx0, y + 5, bx1, y + 10), radius=2, fill=(42, 58, 84))
            fx0 = int(bx0 + (tmins[i] - g_min) / g_span * bw)
            fx1 = max(fx0 + 4, int(bx0 + (tmaxs[i] - g_min) / g_span * bw))
            steps = max(2, fx1 - fx0)
            for sx in range(steps):
                frac = sx / max(1, steps - 1)
                tv = tmins[i] + (tmaxs[i] - tmins[i]) * frac
                d.line((fx0 + sx, y + 5, fx0 + sx, y + 10), fill=_temp_color(tv))
            d.text((172, y + 1), _fmt_deg(tmaxs[i]), font=font(9, bold=True), fill=(255, 255, 255))

    glass_card(img, (204, 22, WIDTH - 8, 76), radius=10, fill=(10, 18, 34, 128), outline=(255, 255, 255, 36))
    d = ImageDraw.Draw(img)
    sr = (daily.get("sunrise") or [""])[0]
    ss = (daily.get("sunset") or [""])[0]
    sr_t = sr.split("T")[1][:5] if "T" in sr else "06:45"
    ss_t = ss.split("T")[1][:5] if "T" in ss else "17:15"
    d.text((212, 26), "Sun Arc" if lang == "en" else "日出日落", font=font(9, bold=True), fill=(255, 214, 96))
    d.arc((218, 38, 298, 86), start=180, end=360, fill=(100, 120, 150), width=2)
    try:
        sh, sm = map(int, sr_t.split(":"))
        eh, em = map(int, ss_t.split(":"))
        prog = max(0.0, min(1.0, (now.hour * 60 + now.minute - (sh * 60 + sm)) / max(1, (eh * 60 + em) - (sh * 60 + sm))))
    except Exception:
        prog = 0.5
    ang = math.radians(180 + prog * 180)
    sx, sy = 258 + math.cos(ang) * 40, 62 + math.sin(ang) * 24
    if 0.0 < prog < 1.0:
        d.ellipse((sx - 4, sy - 4, sx + 4, sy + 4), fill=(255, 214, 70))
    d.text((212, 62), sr_t, font=font(8), fill=(220, 232, 248))
    d.text((WIDTH - 14 - d.textlength(ss_t, font=font(8)), 62), ss_t, font=font(8), fill=(220, 232, 248))

    glass_card(img, (204, 80, WIDTH - 8, 121), radius=10, fill=(10, 18, 34, 134), outline=(255, 255, 255, 38))
    d = ImageDraw.Draw(img)
    us_aqi = aqi.get("us_aqi")
    pm25 = aqi.get("pm2_5")
    aqi_txt, aqi_col = aqi_label(int(us_aqi) if us_aqi is not None else None)
    aqi_disp = AQI_EN.get(aqi_txt, aqi_txt) if lang == "en" else aqi_txt
    d.text((212, 83), f"{'Air' if lang == 'en' else '空气'} {aqi_disp}", font=font(9, bold=True), fill=aqi_col)
    if us_aqi is not None:
        d.text((266, 84), f"AQI {int(us_aqi)}", font=font(8), fill=(235, 242, 255))
    pm_str = f"PM2.5 {pm25:.0f}" if pm25 is not None else "PM2.5 --"
    press = cur.get("surface_pressure")
    pr_str = f"{press:.0f}hPa" if press is not None else "--hPa"
    wdir = wind_dir_cn(cur.get("wind_direction_10m"))
    wdir_disp = WIND_EN.get(wdir, wdir) if lang == "en" else wdir
    d.text((212, 97), f"{pm_str} · {pr_str}", font=font(8), fill=(205, 220, 240))
    if wdir:
        d.text((212, 108), f"{'Wind' if lang == 'en' else '风向'} {wdir_disp} {cur.get('wind_speed_10m', 0):.0f}km/h", font=font(7), fill=(170, 190, 215))

    glass_card(img, (204, 124, WIDTH - 8, HEIGHT - 16), radius=10, fill=(10, 18, 34, 128), outline=(255, 255, 255, 36))
    d = ImageDraw.Draw(img)
    tips = life_advice(weather)
    d.text((212, 127), tips[0][:12], font=font(8), fill=(240, 246, 255))
    if len(tips) > 1:
        d.text((212, 140), tips[1][:12], font=font(8), fill=(190, 222, 255))

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img


def _get_calendar_base(
    year: int,
    month: int,
    today: datetime.date,
    events: List[Dict[str, Any]],
    theme_name: str,
    lang: str = "zh",
) -> Image.Image:
    ev_sig = tuple((e.get("id", ""), e.get("date", ""), e.get("repeat", "")) for e in events)
    key = (year, month, today, ev_sig, theme_name, lang)
    cached = _CAL_BASE_CACHE.get(key)
    if cached is not None:
        return cached.copy()

    th = get_theme(theme_name)
    img = make_gradient(th["cal_bg"][0], th["cal_bg"][1], stars=False)
    d = ImageDraw.Draw(img)

    grid_x, grid_y = 6, 21
    cell_w, cell_h = 28, 21
    wds = WEEKDAYS_EN if lang == "en" else WEEKDAYS_CN
    for c, wd in enumerate(wds):
        col = (255, 118, 118) if c >= 5 else (160, 174, 196)
        cx = grid_x + c * cell_w + cell_w // 2
        ww = d.textlength(wd, font=font(8, bold=True))
        d.text((cx - ww / 2, grid_y), wd, font=font(8, bold=True), fill=col)

    grid = build_month_grid(year, month, today=today, events=events)
    gy0 = grid_y + 12
    f_num = font(9, bold=False)
    f_num_b = font(9, bold=True)
    f_sub = font(6)
    f_tag = font(6, bold=True)

    for r in range(6):
        for c in range(7):
            cell = grid[r][c]
            x = grid_x + c * cell_w
            y = gy0 + r * cell_h
            if cell.is_today:
                d.rounded_rectangle((x + 1, y, x + cell_w - 1, y + cell_h - 1), radius=5, outline=(255, 107, 107), width=1)
            if not cell.in_month:
                num_col, sub_col = (72, 82, 98), (58, 66, 80)
            elif c >= 5:
                num_col, sub_col = (255, 136, 136), (180, 130, 138)
            else:
                num_col, sub_col = (242, 246, 252), (148, 163, 184)
            if cell.in_month:
                if cell.sub_kind == "festival":
                    sub_col = (255, 118, 118)
                elif cell.sub_kind == "jieqi":
                    sub_col = (74, 222, 128)
                elif cell.sub_kind == "month":
                    sub_col = (125, 195, 255)
            ns = str(cell.solar_day)
            fn = f_num_b if cell.is_today else f_num
            nw = d.textlength(ns, font=fn)
            d.text((x + (cell_w - nw) / 2, y + 1), ns, font=fn, fill=num_col)
            sl = cell.sub_label[:2]
            sw = d.textlength(sl, font=f_sub)
            d.text((x + (cell_w - sw) / 2, y + 11), sl, font=f_sub, fill=sub_col)
            if cell.holiday_tag:
                hcol = (74, 222, 128) if cell.holiday_tag == "休" else (251, 146, 60)
                d.text((x + cell_w - 8, y), cell.holiday_tag, font=f_tag, fill=hcol)
            if cell.has_event:
                d.ellipse((x + 3, y + 3, x + 6, y + 6), fill=(250, 204, 21))

    # Right detail card frame (pre-baked once per month!)
    glass_card(img, (206, 21, WIDTH - 6, HEIGHT - 16), radius=10, fill=(255, 255, 255, 18), outline=(255, 255, 255, 36))

    # Keep cache bounded
    if len(_CAL_BASE_CACHE) > 8:
        _CAL_BASE_CACHE.clear()
    _CAL_BASE_CACHE[key] = img
    return img.copy()


def render_calendar(
    selected_date: datetime.date,
    events: List[Dict[str, Any]],
    stats: SystemStats,
    now: datetime.datetime,
    page_idx: int,
    theme_name: str = "ocean",
    pomo_badge: str = "",
    lang: str = "zh",
) -> Image.Image:
    th = get_theme(theme_name)
    today = now.date()
    img = _get_calendar_base(selected_date.year, selected_date.month, today, events, theme_name, lang=lang)
    d = ImageDraw.Draw(img)

    title = f"{MONTHS_EN[selected_date.month - 1]} {selected_date.year}" if lang == "en" else f"{selected_date.year}年{selected_date.month}月"
    draw_status_bar(d, title, now.strftime("%H:%M"), stats.battery_pct, stats.charging, stats.wifi_ok, page_idx, pomo_badge=pomo_badge, lang=lang)

    # Draw ONLY the selected cell highlight on top of cached grid (~1ms!)
    grid_x, grid_y = 6, 21
    cell_w, cell_h = 28, 21
    gy0 = grid_y + 12
    grid = build_month_grid(selected_date.year, selected_date.month, today=today, events=events)
    for r in range(6):
        for c in range(7):
            cell = grid[r][c]
            if cell.date == selected_date:
                x = grid_x + c * cell_w
                y = gy0 + r * cell_h
                d.rounded_rectangle((x + 1, y, x + cell_w - 1, y + cell_h - 1), radius=5, fill=th["accent"])
                ns = str(cell.solar_day)
                nw = d.textlength(ns, font=font(9, bold=True))
                d.text((x + (cell_w - nw) / 2, y + 1), ns, font=font(9, bold=True), fill=(255, 255, 255))
                sl = cell.sub_label[:2]
                sw = d.textlength(sl, font=font(6))
                d.text((x + (cell_w - sw) / 2, y + 11), sl, font=font(6), fill=(232, 242, 255))
                if cell.holiday_tag:
                    hcol = (187, 247, 208) if cell.holiday_tag == "休" else (254, 215, 170)
                    d.text((x + cell_w - 8, y), cell.holiday_tag, font=font(6, bold=True), fill=hcol)
                if cell.has_event:
                    d.ellipse((x + 3, y + 3, x + 6, y + 6), fill=(250, 204, 21))
                break

    # Right detail card contents
    detail = get_day_detail(selected_date)
    rx0, rx1 = 206, WIDTH - 6
    d.text((rx0 + 8, 24), f"{selected_date.day}", font=font(28, bold=True), fill=(255, 107, 107) if selected_date.weekday() >= 5 else (255, 255, 255))
    d.text((rx0 + 48, 28), f"{detail.weekday_str}", font=font(9, bold=True), fill=(230, 238, 250))
    d.text((rx0 + 48, 41), f"{detail.zodiac}年 · {detail.constellation}", font=font(8), fill=(168, 184, 208))
    d.line((rx0 + 8, 59, rx1 - 8, 59), fill=(66, 76, 98), width=1)
    d.text((rx0 + 8, 63), f"农历 {detail.lunar_str}", font=font(10, bold=True), fill=(255, 214, 102))
    d.text((rx0 + 8, 78), detail.ganzhi_str, font=font(8), fill=(185, 200, 222))

    tag = detail.holiday_name or (detail.festivals[0] if detail.festivals else detail.jieqi)
    y_info = 92
    if tag:
        tw = min(92, int(d.textlength(tag, font=font(8, bold=True)) + 10))
        d.rounded_rectangle((rx0 + 8, y_info, rx0 + 8 + tw, y_info + 14), radius=6, fill=(239, 68, 68))
        d.text((rx0 + 13, y_info + 2), tag[:8], font=font(8, bold=True), fill=(255, 255, 255))
        y_info += 17

    wk_txt = "今天就是周末" if detail.next_weekend_days == 0 else f"距周末 {detail.next_weekend_days} 天"
    d.text((rx0 + 8, y_info), wk_txt, font=font(8), fill=(147, 197, 253))
    y_info += 12
    if detail.next_solar_term:
        d.text((rx0 + 8, y_info), f"距{detail.next_solar_term} {detail.next_solar_term_days} 天", font=font(8), fill=(74, 222, 128))
        y_info += 12

    day_evs = [e for e in events if event_matches_date(e, selected_date)]
    if day_evs:
        d.text((rx0 + 8, min(140, y_info + 2)), f"• {day_evs[0].get('title', '')[:8]}", font=font(8, bold=True), fill=(250, 204, 21))

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img


def render_almanac(
    selected_date: datetime.date,
    stats: SystemStats,
    now: datetime.datetime,
    page_idx: int,
    theme_name: str = "ocean",
    custom_quote: str = "",
    pomo_badge: str = "",
    lang: str = "zh",
) -> Image.Image:
    th = get_theme(theme_name)
    detail: DayDetail = get_day_detail(selected_date)
    img = make_gradient(th["alm_bg"][0], th["alm_bg"][1], stars=False)
    d = ImageDraw.Draw(img)

    title = f"Almanac · {MONTHS_EN[selected_date.month - 1]} {selected_date.day}" if lang == "en" else f"老黄历 · {selected_date.month}月{selected_date.day}日"
    draw_status_bar(d, title, now.strftime("%H:%M"), stats.battery_pct, stats.charging, stats.wifi_ok, page_idx, pomo_badge=pomo_badge, lang=lang)

    glass_card(img, (8, 22, WIDTH - 8, 52), radius=9, fill=(255, 228, 180, 24), outline=(255, 210, 120, 60))
    d = ImageDraw.Draw(img)
    d.text((16, 26), f"农历{detail.lunar_str} · {detail.weekday_str}", font=font(11, bold=True), fill=(255, 216, 132))
    d.text((16, 40), f"{detail.ganzhi_str}  {detail.xingshen}", font=font(8), fill=(224, 206, 178))
    if detail.wu_hou:
        ww = d.textlength(detail.wu_hou, font=font(8))
        d.text((WIDTH - 16 - ww, 28), detail.wu_hou, font=font(8), fill=(235, 196, 120))

    glass_card(img, (8, 57, 156, 108), radius=9, fill=(34, 197, 94, 24), outline=(74, 222, 128, 65))
    glass_card(img, (164, 57, WIDTH - 8, 108), radius=9, fill=(239, 68, 68, 24), outline=(248, 113, 113, 65))
    d = ImageDraw.Draw(img)

    d.ellipse((14, 63, 30, 79), fill=(34, 197, 94))
    d.text((17, 65), "宜", font=font(9, bold=True), fill=(255, 255, 255))
    d.text((34, 64), " ".join(detail.yi[:4]), font=font(9), fill=(220, 252, 231))
    d.text((34, 80), " ".join(detail.yi[4:8]), font=font(9), fill=(187, 247, 208))

    d.ellipse((170, 63, 186, 79), fill=(239, 68, 68))
    d.text((173, 65), "忌", font=font(9, bold=True), fill=(255, 255, 255))
    d.text((190, 64), " ".join(detail.ji[:4]), font=font(9), fill=(254, 226, 226))
    d.text((190, 80), " ".join(detail.ji[4:8]), font=font(9), fill=(254, 202, 202))

    d.text((12, 112), f"冲煞：{detail.chong_sha}", font=font(8), fill=(236, 214, 180))
    d.text((12, 124), f"百忌：{detail.pengzu[:22]}", font=font(8), fill=(208, 188, 158))

    glass_card(img, (8, 136, WIDTH - 8, HEIGHT - 16), radius=7, fill=(0, 0, 0, 65), outline=(255, 215, 130, 45))
    d = ImageDraw.Draw(img)
    q_txt = custom_quote.strip() or detail.quote
    q = f"「{q_txt[:22]}」"
    qw = d.textlength(q, font=font(9))
    d.text(((WIDTH - qw) // 2, 139), q, font=font(9), fill=(255, 232, 184))

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img


def render_events(
    events: List[Dict[str, Any]],
    selected_idx: int,
    show_detail: bool,
    stats: SystemStats,
    now: datetime.datetime,
    page_idx: int,
    theme_name: str = "ocean",
    pomo_badge: str = "",
    lang: str = "zh",
) -> Image.Image:
    th = get_theme(theme_name)
    img = make_gradient(th["ev_bg"][0], th["ev_bg"][1], stars=False)
    d = ImageDraw.Draw(img)
    hdr = "Countdowns" if lang == "en" else "倒数日 · 日程"
    draw_status_bar(d, hdr, now.strftime("%H:%M"), stats.battery_pct, stats.charging, stats.wifi_ok, page_idx, pomo_badge=pomo_badge, lang=lang)

    items = upcoming_events(events, now.date())
    if not items:
        glass_card(img, (16, 42, 304, 120), radius=12)
        d = ImageDraw.Draw(img)
        d.text((88, 66), "还没有日程或倒数日", font=font(12, bold=True), fill=(240, 246, 255))
        tip = f"手机打开 http://{stats.ip or '设备IP'}:8765 添加"
        tw = d.textlength(tip, font=font(9))
        d.text(((WIDTH - tw) // 2, 92), tip, font=font(9), fill=(156, 186, 224))
        draw_page_dots(d, page_idx, len(PAGE_NAMES))
        return img

    sel = max(0, min(len(items) - 1, selected_idx))
    scroll_idx = max(0, min(max(0, len(items) - 4), sel - 2))
    visible = items[scroll_idx : scroll_idx + 4]
    y = 24
    for i, (ev, delta, target) in enumerate(visible):
        real_idx = scroll_idx + i
        is_sel = real_idx == sel
        color_hex = str(ev.get("color", "#5AC8FA")).lstrip("#")
        try:
            accent = tuple(int(color_hex[k : k + 2], 16) for k in (0, 2, 4))
        except Exception:
            accent = (90, 200, 250)

        fill = (255, 255, 255, 36) if is_sel else (255, 255, 255, 18)
        outline = (255, 255, 255, 95) if is_sel else (255, 255, 255, 30)
        glass_card(img, (8, y, WIDTH - 8, y + 29), radius=8, fill=fill, outline=outline)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((12, y + 5, 16, y + 24), radius=2, fill=accent)
        title = str(ev.get("title", "日程"))[:14]
        d.text((22, y + 4), title, font=font(11, bold=True), fill=(255, 255, 255))
        rep = ev.get("repeat", "none")
        rep_txt = {"yearly": "每年", "monthly": "每月"}.get(rep, "")
        d.text((22, y + 17), f"{target.isoformat()} {rep_txt}".strip(), font=font(7), fill=(170, 188, 212))

        if delta == 0:
            badge, bcol = ("Today!" if lang == "en" else "今天!"), (255, 107, 107)
        elif delta > 0:
            badge, bcol = (f"{delta}d left" if lang == "en" else f"还有 {delta} 天"), accent
        else:
            badge, bcol = (f"{-delta}d ago" if lang == "en" else f"已过 {-delta} 天"), (148, 163, 184)
        bw = int(d.textlength(badge, font=font(10, bold=True)) + 14)
        d.rounded_rectangle((WIDTH - 16 - bw, y + 6, WIDTH - 16, y + 23), radius=8, fill=bcol)
        d.text((WIDTH - 9 - bw, y + 8), badge, font=font(10, bold=True), fill=(15, 23, 42))
        y += 31

    if stats.ip:
        hint = f"手机管理 {stats.ip}:8765 · Enter详情"
        hw = d.textlength(hint, font=font(7))
        d.text(((WIDTH - hw) // 2, HEIGHT - 24), hint, font=font(7), fill=(140, 164, 196))

    # Optional detail popup modal
    if show_detail and items:
        ev, delta, target = items[sel]
        glass_card(img, (28, 34, WIDTH - 28, 134), radius=12, fill=(12, 18, 34, 240), outline=(255, 255, 255, 110))
        d = ImageDraw.Draw(img)
        d.text((42, 46), str(ev.get("title", "日程")), font=font(14, bold=True), fill=(255, 255, 255))
        rep_txt = {"yearly": "每年重复", "monthly": "每月重复"}.get(ev.get("repeat", "none"), "单次日程")
        d.text((42, 70), f"日期：{target.isoformat()}（{rep_txt}）", font=font(9), fill=(200, 216, 240))
        status_txt = "就在今天！" if delta == 0 else (f"还有 {delta} 天" if delta > 0 else f"已过去 {-delta} 天")
        d.text((42, 88), f"倒计时：{status_txt}", font=font(10, bold=True), fill=(250, 204, 21))
        d.text((42, 112), "按 Enter 或 Backspace 关闭 · 手机Web可增删", font=font(8), fill=(148, 163, 184))

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img


def render_standby(
    weather: Optional[Dict[str, Any]],
    city: Dict[str, Any],
    stats: SystemStats,
    now: datetime.datetime,
    pomo_running: bool,
    pomo_mode: str,
    pomo_remaining_sec: int,
    pomo_total_sec: int,
    page_idx: int,
    theme_name: str = "ocean",
    lang: str = "zh",
) -> Image.Image:
    th = get_theme(theme_name)
    img = Image.new("RGB", (WIDTH, HEIGHT), th["sb_bg"])
    d = ImageDraw.Draw(img)
    detail = get_day_detail(now.date())

    date_txt = (
        f"{WEEKDAY_FULL_EN[now.weekday()]}, {MONTHS_EN[now.month - 1]} {now.day} · {detail.lunar_str}"
        if lang == "en"
        else f"{now.month}月{now.day}日 {detail.weekday_str} · 农历{detail.lunar_str}"
    )
    d.text((12, 8), date_txt, font=font(10), fill=(180, 192, 210))
    bat_txt = f"{stats.battery_pct}%" if stats.battery_pct is not None else ""
    if stats.charging:
        bat_txt += " 充电中"
    bw = d.textlength(bat_txt, font=font(9))
    d.text((WIDTH - 12 - bw, 9), bat_txt, font=font(9), fill=(74, 222, 128) if stats.charging else (175, 188, 205))

    hh, mm = now.strftime("%H"), now.strftime("%M")
    clock_col = (255, 168, 76) if pomo_running and pomo_mode == "work" else th["clock"]
    f_clk = font(64, bold=True)
    # Draw HH, colon, MM at fixed positions so digits never shift when colon blinks
    hh_w = int(d.textlength("00", font=f_clk))
    col_w = int(d.textlength(":", font=f_clk))
    d.text((12, 28), hh, font=f_clk, fill=clock_col)
    if now.second % 2 == 0:
        d.text((12 + hh_w + 2, 24), ":", font=f_clk, fill=clock_col)
    d.text((12 + hh_w + col_w + 4, 28), mm, font=f_clk, fill=clock_col)
    d.text((12 + hh_w * 2 + col_w + 8, 70), now.strftime("%S"), font=font(18, bold=True), fill=(120, 134, 156))

    glass_card(img, (226, 28, WIDTH - 10, 104), radius=12, fill=(255, 255, 255, 16), outline=(255, 255, 255, 32))
    d = ImageDraw.Draw(img)
    if weather:
        cur = weather.get("current", {})
        code, desc, icon, night = _current_weather_meta(weather)
        if lang == "en":
            desc = WMO_EN.get(code, desc)
        draw_weather_icon(d, icon, 268, 49, size=26, is_night=night)
        t_str = _fmt_deg(cur.get("temperature_2m", 0))
        tw = d.textlength(t_str, font=font(20, bold=True))
        d.text((268 - tw / 2, 65), t_str, font=font(20, bold=True), fill=(255, 255, 255))
        sub = f"{city.get('name', '')} {desc}"
        sw = d.textlength(sub, font=font(8))
        d.text((268 - sw / 2, 88), sub, font=font(8), fill=(185, 200, 222))
    else:
        d.text((246, 58), "无天气", font=font(10), fill=(150, 162, 180))

    glass_card(img, (12, 114, WIDTH - 10, 150), radius=10, fill=(255, 255, 255, 16), outline=(255, 255, 255, 30))
    d = ImageDraw.Draw(img)
    pm, ps = divmod(max(0, pomo_remaining_sec), 60)
    mode_lbl = ("Focus" if lang == "en" else "专注") if pomo_mode == "work" else ("Break" if lang == "en" else "休息")
    state_lbl = ("Running" if lang == "en" else "进行中") if pomo_running else ("Space to start" if lang == "en" else "按空格开始")
    p_col = (255, 138, 76) if pomo_mode == "work" else (74, 222, 128)
    d.ellipse((22, 122, 32, 132), fill=p_col)
    d.line((27, 120, 29, 123), fill=(74, 222, 128), width=2)
    d.text((36, 120), f"{mode_lbl} · {state_lbl}", font=font(9, bold=True), fill=p_col)
    ptxt = f"{pm:02d}:{ps:02d}"
    pw = d.textlength(ptxt, font=font(14, bold=True))
    d.text((WIDTH - 20 - pw, 118), ptxt, font=font(14, bold=True), fill=(248, 250, 255))
    bx0, bx1 = 22, WIDTH - 20
    d.rounded_rectangle((bx0, 138, bx1, 144), radius=3, fill=(40, 48, 66))
    frac = 1.0 - (pomo_remaining_sec / max(1, pomo_total_sec))
    fw = max(2, int((bx1 - bx0) * max(0.0, min(1.0, frac))))
    d.rounded_rectangle((bx0, 138, bx0 + fw, 144), radius=3, fill=p_col)

    draw_page_dots(d, page_idx, len(PAGE_NAMES), lang=lang)
    return img
