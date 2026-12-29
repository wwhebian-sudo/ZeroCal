"""Minimalist Chinese / English localization helper for 晴历 (ZeroCal)."""

from __future__ import annotations

TAB_LABELS_ZH = ["1天气", "2预报", "3日历", "4黄历", "5日程", "6时钟"]
TAB_LABELS_EN = ["1Wx", "2Week", "3Cal", "4Almn", "5Evt", "6Clk"]

WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]
WEEKDAYS_EN = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
WEEKDAY_FULL_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

WMO_EN = {
    0: "Clear",
    1: "Mostly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime Fog",
    51: "Lt Drizzle",
    53: "Drizzle",
    55: "Hv Drizzle",
    56: "Freezing Dzl",
    57: "Freezing Dzl",
    61: "Light Rain",
    63: "Rain",
    65: "Heavy Rain",
    66: "Freezing Rain",
    67: "Freezing Rain",
    71: "Light Snow",
    73: "Snow",
    75: "Heavy Snow",
    77: "Snow Grains",
    80: "Showers",
    81: "Showers",
    82: "Heavy Shwr",
    85: "Snow Shwr",
    86: "Heavy Snow",
    95: "T-Storm",
    96: "T-Storm Hail",
    99: "Severe Storm",
}

AQI_EN = {
    "优": "Good",
    "良": "Mod",
    "轻度": "USG",
    "中度": "Unhthy",
    "重度": "Very U",
    "--": "--",
}

WIND_EN = {
    "北风": "N",
    "东北风": "NE",
    "东风": "E",
    "东南风": "SE",
    "南风": "S",
    "西南风": "SW",
    "西风": "W",
    "西北风": "NW",
}


def get_tabs(lang: str) -> list[str]:
    return TAB_LABELS_EN if lang == "en" else TAB_LABELS_ZH
