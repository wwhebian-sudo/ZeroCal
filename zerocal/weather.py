"""Open-Meteo Weather, Air Quality, Geocoding, and offline cache."""

from __future__ import annotations

import datetime
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import load_weather_cache, save_weather_cache

WMO_DESC: Dict[int, Tuple[str, str]] = {
    0: ("晴", "sun"),
    1: ("晴朗", "sun"),
    2: ("多云", "partly"),
    3: ("阴", "cloud"),
    45: ("雾", "fog"),
    48: ("冻雾", "fog"),
    51: ("小毛雨", "rain"),
    53: ("毛毛雨", "rain"),
    55: ("密毛雨", "rain"),
    56: ("冻毛雨", "rain"),
    57: ("强冻雨", "rain"),
    61: ("小雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "heavy_rain"),
    66: ("冻雨", "rain"),
    67: ("强冻雨", "heavy_rain"),
    71: ("小雪", "snow"),
    73: ("中雪", "snow"),
    75: ("大雪", "snow"),
    77: ("雪粒", "snow"),
    80: ("阵雨", "rain"),
    81: ("中阵雨", "rain"),
    82: ("强阵雨", "heavy_rain"),
    85: ("阵雪", "snow"),
    86: ("强阵雪", "snow"),
    95: ("雷阵雨", "storm"),
    96: ("雷雨冰雹", "storm"),
    99: ("强雷暴", "storm"),
}


def weather_info(code: int) -> Tuple[str, str]:
    return WMO_DESC.get(int(code), ("未知", "cloud"))


def wind_dir_cn(deg: Optional[float]) -> str:
    if deg is None:
        return ""
    dirs = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]
    return dirs[int((deg + 22.5) % 360 // 45)] + "风"


def aqi_label(us_aqi: Optional[int]) -> Tuple[str, Tuple[int, int, int]]:
    if us_aqi is None:
        return "--", (140, 150, 165)
    if us_aqi <= 50:
        return "优", (62, 207, 142)
    if us_aqi <= 100:
        return "良", (250, 204, 21)
    if us_aqi <= 150:
        return "轻度", (251, 146, 60)
    if us_aqi <= 200:
        return "中度", (248, 113, 113)
    return "重度", (192, 132, 252)


def life_advice(data: Dict[str, Any]) -> List[str]:
    cur = data.get("current", {})
    daily = data.get("daily", {})
    temp = cur.get("temperature_2m", 20)
    code = int(cur.get("weather_code", 0) or 0)
    uv = cur.get("uv_index", 0) or 0
    pop_max = (daily.get("precipitation_probability_max") or [0])[0] or 0

    tips: List[str] = []
    if temp <= 2:
        tips.append("寒冷：羽绒服/厚外套")
    elif temp <= 10:
        tips.append("偏冷：毛衣+大衣保暖")
    elif temp <= 18:
        tips.append("微凉：薄外套/卫衣")
    elif temp <= 26:
        tips.append("舒适：长袖/薄衬衫")
    else:
        tips.append("偏热：短袖注意补水")

    if code >= 51 or pop_max >= 50:
        tips.append(f"带伞：今日降雨概率{int(pop_max)}%")
    elif code in (45, 48):
        tips.append("注意：能见度较低")
    else:
        tips.append("出行：适宜户外活动")

    if uv >= 6:
        tips.append("防晒：紫外线较强")
    elif uv >= 3:
        tips.append("防晒：建议适当遮阳")
    else:
        tips.append("紫外线弱：无需防晒")
    return tips


def smart_alert(data: Dict[str, Any], now: Optional[datetime.datetime] = None) -> str:
    """Return a short actionable alert (upcoming rain or tomorrow's temp drop/rise)."""
    now = now or datetime.datetime.now()
    hourly = data.get("hourly", {}) or {}
    daily = data.get("daily", {}) or {}
    times = hourly.get("time", []) or []
    hpops = hourly.get("precipitation_probability", []) or []
    hcodes = hourly.get("weather_code", []) or []
    now_key = now.strftime("%Y-%m-%dT%H:00")
    start = 0
    for i, ts in enumerate(times):
        if ts >= now_key:
            start = i
            break
    # Check next 6 hours for rain/snow
    for offset in range(1, min(7, len(times) - start)):
        idx = start + offset
        pop = int(hpops[idx] or 0) if idx < len(hpops) else 0
        code = int(hcodes[idx] or 0) if idx < len(hcodes) else 0
        if code >= 51 or pop >= 60:
            kind = "雪" if code in (71, 73, 75, 77, 85, 86) else "雨"
            return f"约{offset}小时后有{kind}"
    # Check tomorrow temperature swing
    tmaxs = daily.get("temperature_2m_max", []) or []
    if len(tmaxs) >= 2:
        diff = float(tmaxs[1]) - float(tmaxs[0])
        if diff <= -4:
            return f"明日降温 {abs(int(round(diff)))}°"
        if diff >= 5:
            return f"明日升温 {int(round(diff))}°"
    return ""


def is_night_now(data: Dict[str, Any]) -> bool:
    try:
        daily = data.get("daily", {})
        sr = daily.get("sunrise", [None])[0]
        ss = daily.get("sunset", [None])[0]
        if not sr or not ss:
            h = datetime.datetime.now().hour
            return h < 6 or h >= 18
        now_t = datetime.datetime.now().strftime("%H:%M")
        sr_t = sr.split("T")[1][:5]
        ss_t = ss.split("T")[1][:5]
        return now_t < sr_t or now_t >= ss_t
    except Exception:
        h = datetime.datetime.now().hour
        return h < 6 or h >= 18


def city_key(city: Dict[str, Any]) -> str:
    return f"{city.get('lat', 0):.3f},{city.get('lon', 0):.3f}"


import re
import subprocess


def detect_city_by_ip(timeout: float = 5.0) -> Optional[Dict[str, Any]]:
    # 1. Prefer domestic IPv6-capable API (myip.ipip.net) via curl to avoid ISP IPv4 NAT city drift
    try:
        out = subprocess.check_output(
            ["curl", "-s", "--max-time", str(int(timeout)), "https://myip.ipip.net"],
            timeout=timeout + 2,
        ).decode("utf-8", errors="ignore").strip()
        # Example: "当前 IP：2409:8a20:...  来自于：中国 江苏 宿迁  移动"
        m = re.search(r"来自于：\s*\S+\s+(\S+)\s+(\S+)", out)
        if m:
            region = m.group(1).strip()
            city_name = m.group(2).strip()
            if city_name and city_name not in ("移动", "联通", "电信", "未知"):
                hits = search_cities(city_name, count=3, timeout=timeout)
                chosen = next((h for h in hits if region[:2] in h.get("region", "")), hits[0] if hits else None)
                if chosen:
                    chosen["name"] = city_name
                    chosen["region"] = region
                    return chosen
    except Exception:
        pass

    # 2. Fallback: ip-api.com
    try:
        r = requests.get("http://ip-api.com/json/?lang=zh-CN", timeout=timeout)
        j = r.json()
        if j.get("status") == "success":
            return {
                "name": j.get("city") or "当前位置",
                "region": j.get("regionName") or "",
                "lat": float(j["lat"]),
                "lon": float(j["lon"]),
                "tz": j.get("timezone") or "Asia/Shanghai",
            }
    except Exception:
        pass
    return None


def _to_pinyin(text: str) -> str:
    try:
        from pypinyin import lazy_pinyin
        return "".join(lazy_pinyin(text))
    except Exception:
        return ""


def search_cities(query: str, count: int = 6, timeout: float = 6.0) -> List[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return []
    candidates = [q]
    if any("\u4e00" <= ch <= "\u9fff" for ch in q):
        # Strip trailing 市/区/县 if present
        q_clean = re.sub(r"[市区县]$", "", q)
        if q_clean and q_clean != q:
            candidates.append(q_clean)
        py = _to_pinyin(q_clean or q)
        if py:
            candidates.append(py.capitalize())

    for cand in candidates:
        try:
            r = requests.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": cand, "count": count, "language": "zh", "format": "json"},
                timeout=timeout,
            )
            j = r.json()
            results = j.get("results", []) or []
            if results:
                out: List[Dict[str, Any]] = []
                for item in results:
                    cn_name = item.get("admin2") or item.get("name", q)
                    if cn_name.endswith("市") and len(cn_name) >= 3:
                        cn_name = cn_name[:-1]
                    out.append(
                        {
                            "name": cn_name if any("\u4e00" <= ch <= "\u9fff" for ch in q) else item.get("name", q),
                            "region": item.get("admin1") or item.get("country") or "",
                            "lat": round(float(item["latitude"]), 4),
                            "lon": round(float(item["longitude"]), 4),
                            "tz": item.get("timezone") or "Asia/Shanghai",
                        }
                    )
                return out
        except Exception:
            continue
    return []


def fetch_weather(city: Dict[str, Any], timeout: float = 8.0) -> Optional[Dict[str, Any]]:
    lat = city.get("lat", 32.0607)
    lon = city.get("lon", 118.7630)
    tz = city.get("tz", "Asia/Shanghai")

    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "weather_code,wind_speed_10m,wind_direction_10m,"
            "surface_pressure,uv_index,precipitation"
        ),
        "hourly": "temperature_2m,weather_code,precipitation_probability",
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "sunrise,sunset,uv_index_max,precipitation_probability_max"
        ),
        "timezone": tz,
        "forecast_days": 7,
    }
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=timeout)
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None

    # Fetch Air Quality (best-effort)
    aqi_data: Dict[str, Any] = {}
    try:
        ra = requests.get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "pm2_5,pm10,us_aqi,european_aqi",
            },
            timeout=timeout,
        )
        if ra.ok:
            aqi_data = ra.json().get("current", {}) or {}
    except Exception:
        pass

    data["aqi"] = aqi_data
    data["city_name"] = city.get("name", "")
    data["fetched_at"] = time.time()
    data["fetched_str"] = datetime.datetime.now().strftime("%H:%M")

    # Save to cache
    cache = load_weather_cache()
    cache[city_key(city)] = data
    save_weather_cache(cache)
    return data


def get_cached_weather(city: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    cache = load_weather_cache()
    return cache.get(city_key(city))
