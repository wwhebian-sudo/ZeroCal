"""Perpetual calendar, lunar date, holidays, and Chinese almanac powered by lunar-python."""

from __future__ import annotations

import calendar
import datetime
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from lunar_python import Solar
from lunar_python.util import HolidayUtil

WEEKDAYS_CN = ["一", "二", "三", "四", "五", "六", "日"]

DAILY_QUOTES = [
    "心若向阳，无畏悲伤。",
    "且停且忘且随风，且行且看且从容。",
    "万物皆有裂痕，那是光照进来的地方。",
    "慢慢来，谁还没有一个努力的过程。",
    "保持热爱，奔赴山海。",
    "今天也要好好吃饭，早点睡觉。",
    "山高路远，看世界也找自己。",
    "把忙碌留给生活，把温柔留给自己。",
    "日子是用来过好的，不是用来赶路的。",
    "星光不问赶路人，时光不负有心人。",
    "愿你眼中有光，脚下有路。",
    "凡是过往，皆为序章。",
    "平淡的日子里，藏着细小的欢喜。",
    "知足且上进，温柔而坚定。",
]


@dataclass
class DayCell:
    date: datetime.date
    in_month: bool
    is_today: bool
    solar_day: int
    sub_label: str  # lunar day / solar term / festival
    sub_kind: str   # "normal" | "month" | "jieqi" | "festival"
    holiday_tag: str  # "" | "休" | "班"
    has_event: bool = False


@dataclass
class DayDetail:
    date: datetime.date
    weekday_str: str
    lunar_str: str
    ganzhi_str: str
    zodiac: str
    constellation: str
    jieqi: str
    festivals: List[str]
    holiday_name: str
    holiday_work: Optional[bool]
    yi: List[str]
    ji: List[str]
    chong_sha: str
    pengzu: str
    xingshen: str
    ji_shen: List[str]
    xiong_sha: List[str]
    wu_hou: str
    quote: str
    next_weekend_days: int
    next_solar_term: str
    next_solar_term_days: int


def _next_occurrence(ev_date: datetime.date, repeat: str, today: datetime.date) -> Optional[datetime.date]:
    if repeat == "yearly":
        try:
            cand = datetime.date(today.year, ev_date.month, ev_date.day)
        except ValueError:
            cand = datetime.date(today.year, 2, 28)
        if cand < today:
            try:
                cand = datetime.date(today.year + 1, ev_date.month, ev_date.day)
            except ValueError:
                cand = datetime.date(today.year + 1, 2, 28)
        return cand
    if repeat == "monthly":
        last_day = calendar.monthrange(today.year, today.month)[1]
        cand = datetime.date(today.year, today.month, min(ev_date.day, last_day))
        if cand < today:
            ny = today.year + (1 if today.month == 12 else 0)
            nm = 1 if today.month == 12 else today.month + 1
            last_day2 = calendar.monthrange(ny, nm)[1]
            cand = datetime.date(ny, nm, min(ev_date.day, last_day2))
        return cand
    return ev_date


def event_matches_date(ev: Dict, d: datetime.date) -> bool:
    try:
        ev_date = datetime.date.fromisoformat(str(ev.get("date", "")))
    except ValueError:
        return False
    rep = ev.get("repeat", "none")
    if rep == "yearly":
        return ev_date.month == d.month and ev_date.day == d.day
    if rep == "monthly":
        last_day = calendar.monthrange(d.year, d.month)[1]
        return min(ev_date.day, last_day) == d.day
    return ev_date == d


def upcoming_events(events: List[Dict], today: Optional[datetime.date] = None) -> List[Tuple[Dict, int, datetime.date]]:
    today = today or datetime.date.today()
    items: List[Tuple[Dict, int, datetime.date]] = []
    for ev in events:
        try:
            ev_date = datetime.date.fromisoformat(str(ev.get("date", "")))
        except ValueError:
            continue
        rep = ev.get("repeat", "none")
        target = _next_occurrence(ev_date, rep, today)
        if target is None:
            continue
        delta = (target - today).days
        items.append((ev, delta, target))
    # Upcoming first (delta >= 0), then past sorted most recent first
    future = sorted([x for x in items if x[1] >= 0], key=lambda x: x[1])
    past = sorted([x for x in items if x[1] < 0], key=lambda x: -x[1])
    return future + past


@lru_cache(maxsize=24)
def _build_month_base(year: int, month: int) -> Tuple[Tuple[Tuple[datetime.date, bool, int, str, str, str], ...], ...]:
    cal = calendar.Calendar(firstweekday=0)  # Monday first
    dates = list(cal.itermonthdates(year, month))
    while len(dates) < 42:
        dates.append(dates[-1] + datetime.timedelta(days=1))
    dates = dates[:42]

    rows: List[Tuple[Tuple[datetime.date, bool, int, str, str, str], ...]] = []
    for r in range(6):
        row: List[Tuple[datetime.date, bool, int, str, str, str]] = []
        for c in range(7):
            d = dates[r * 7 + c]
            solar = Solar.fromYmd(d.year, d.month, d.day)
            lunar = solar.getLunar()
            jieqi = lunar.getJieQi()
            fests = lunar.getFestivals() + solar.getFestivals()
            if fests:
                sub = fests[0][:3]
                sub_kind = "festival"
            elif jieqi:
                sub = jieqi
                sub_kind = "jieqi"
            elif lunar.getDay() == 1:
                sub = f"{lunar.getMonthInChinese()}月"
                sub_kind = "month"
            else:
                sub = lunar.getDayInChinese()
                sub_kind = "normal"

            h = HolidayUtil.getHoliday(d.year, d.month, d.day)
            h_tag = ""
            if h is not None:
                h_tag = "班" if h.isWork() else "休"
            row.append((d, d.month == month, d.day, sub, sub_kind, h_tag))
        rows.append(tuple(row))
    return tuple(rows)


def build_month_grid(
    year: int,
    month: int,
    today: Optional[datetime.date] = None,
    events: Optional[List[Dict]] = None,
) -> List[List[DayCell]]:
    today = today or datetime.date.today()
    events = events or []
    base = _build_month_base(year, month)
    rows: List[List[DayCell]] = []
    for r in range(6):
        row: List[DayCell] = []
        for d, in_m, sday, sub, sub_kind, h_tag in base[r]:
            has_ev = any(event_matches_date(ev, d) for ev in events)
            row.append(
                DayCell(
                    date=d,
                    in_month=in_m,
                    is_today=(d == today),
                    solar_day=sday,
                    sub_label=sub,
                    sub_kind=sub_kind,
                    holiday_tag=h_tag,
                    has_event=has_ev,
                )
            )
        rows.append(row)
    return rows


@lru_cache(maxsize=128)
def get_day_detail(d: datetime.date) -> DayDetail:
    solar = Solar.fromYmd(d.year, d.month, d.day)
    lunar = solar.getLunar()
    wd = WEEKDAYS_CN[d.weekday()]
    h = HolidayUtil.getHoliday(d.year, d.month, d.day)
    h_name = h.getName() if h is not None else ""
    h_work = h.isWork() if h is not None else None

    fests = list(dict.fromkeys(lunar.getFestivals() + solar.getFestivals()))
    jieqi = lunar.getJieQi() or ""
    lunar_str = f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
    ganzhi_str = f"{lunar.getYearInGanZhi()}年 {lunar.getMonthInGanZhi()}月 {lunar.getDayInGanZhi()}日"

    yi = list(lunar.getDayYi())[:8]
    ji = list(lunar.getDayJi())[:8]
    chong_sha = f"冲{lunar.getDayChongDesc()} 煞{lunar.getDaySha()}"
    pengzu = f"{lunar.getPengZuGan()} {lunar.getPengZuZhi()}"
    xingshen = f"{lunar.getDayTianShen()}({lunar.getDayTianShenType()}) {lunar.getDayTianShenLuck()}"
    ji_shen = list(lunar.getDayJiShen())[:5]
    xiong_sha = list(lunar.getDayXiongSha())[:5]
    wu_hou = lunar.getWuHou() or ""

    # Next weekend
    wd_idx = d.weekday()
    next_weekend = 0 if wd_idx >= 5 else (5 - wd_idx)

    # Next solar term
    next_jq = lunar.getNextJieQi(True)
    if next_jq is not None:
        jq_name = next_jq.getName()
        jq_solar = next_jq.getSolar()
        jq_date = datetime.date(jq_solar.getYear(), jq_solar.getMonth(), jq_solar.getDay())
        jq_days = (jq_date - d).days
    else:
        jq_name = ""
        jq_days = 0

    quote = DAILY_QUOTES[d.toordinal() % len(DAILY_QUOTES)]

    return DayDetail(
        date=d,
        weekday_str=f"星期{wd}",
        lunar_str=lunar_str,
        ganzhi_str=ganzhi_str,
        zodiac=lunar.getYearShengXiao(),
        constellation=solar.getXingZuo() + "座",
        jieqi=jieqi,
        festivals=fests,
        holiday_name=h_name,
        holiday_work=h_work,
        yi=yi,
        ji=ji,
        chong_sha=chong_sha,
        pengzu=pengzu,
        xingshen=xingshen,
        ji_shen=ji_shen,
        xiong_sha=xiong_sha,
        wu_hou=wu_hou,
        quote=quote,
        next_weekend_days=next_weekend,
        next_solar_term=jq_name,
        next_solar_term_days=jq_days,
    )
