"""iOS-inspired 320x170 graphics primitives, fonts, sky gradients, and vector weather icons."""

from __future__ import annotations

import math
import os
import random
from functools import lru_cache
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDTH = 320
HEIGHT = 170

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _find_font(candidates: List[str]) -> str:
    for p in candidates:
        if os.path.exists(p):
            return p
    return candidates[-1]


_FONT_REG = _find_font(FONT_CANDIDATES)
_FONT_BOLD = _find_font(FONT_BOLD_CANDIDATES)


@lru_cache(maxsize=48)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = _FONT_BOLD if bold else _FONT_REG
    # NotoSansCJK TTC: index 2 is usually Simplified Chinese (SC), fallback to 0
    if path.endswith(".ttc"):
        for idx in (2, 0):
            try:
                f = ImageFont.truetype(path, size, index=idx)
                return f
            except Exception:
                continue
    return ImageFont.truetype(path, size)


def sky_palette(icon_kind: str, is_night: bool) -> Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    """Return (top_rgb, bottom_rgb, accent_rgb) matching iOS Weather vibe."""
    if is_night:
        if icon_kind in ("rain", "heavy_rain", "storm"):
            return (12, 18, 38), (28, 36, 62), (96, 165, 250)
        return (10, 15, 34), (24, 38, 72), (147, 197, 253)
    if icon_kind == "sun":
        return (24, 88, 178), (64, 156, 232), (255, 214, 70)
    if icon_kind == "partly":
        return (36, 86, 148), (82, 128, 180), (255, 214, 90)
    if icon_kind == "cloud":
        return (44, 58, 78), (78, 96, 118), (186, 210, 236)
    if icon_kind in ("rain", "heavy_rain"):
        return (26, 40, 66), (48, 70, 102), (96, 182, 255)
    if icon_kind == "snow":
        return (56, 78, 108), (110, 134, 164), (218, 240, 255)
    if icon_kind == "storm":
        return (20, 24, 46), (52, 46, 82), (250, 204, 21)
    if icon_kind == "fog":
        return (56, 66, 76), (92, 104, 114), (210, 220, 230)
    return (24, 36, 64), (48, 66, 104), (96, 182, 255)


_GRAD_CACHE: dict[Tuple[Tuple[int, int, int], Tuple[int, int, int], bool], Image.Image] = {}


def make_gradient(top: Tuple[int, int, int], bottom: Tuple[int, int, int], stars: bool = False) -> Image.Image:
    key = (top, bottom, stars)
    base = _GRAD_CACHE.get(key)
    if base is not None:
        return base.copy()
    t = np.linspace(0.0, 1.0, HEIGHT, dtype=np.float32)[:, None]
    arr = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    for ch in range(3):
        col = top[ch] * (1.0 - t) + bottom[ch] * t
        arr[:, :, ch] = np.clip(col, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    if stars:
        rng = random.Random(42)
        d = ImageDraw.Draw(img)
        for _ in range(28):
            x = rng.randint(4, WIDTH - 4)
            y = rng.randint(4, 90)
            b = rng.randint(130, 235)
            r = 1 if b > 200 else 0
            if r:
                d.ellipse((x - 1, y - 1, x + 1, y + 1), fill=(b, b, min(255, b + 15)))
            else:
                d.point((x, y), fill=(b, b, b))
    _GRAD_CACHE[key] = img
    return img.copy()


def glass_card(
    img: Image.Image,
    box: Tuple[int, int, int, int],
    radius: int = 8,
    fill: Tuple[int, int, int, int] = (255, 255, 255, 26),
    outline: Optional[Tuple[int, int, int, int]] = (255, 255, 255, 42),
    width: int = 1,
) -> None:
    x0, y0, x1, y1 = max(0, int(box[0])), max(0, int(box[1])), min(WIDTH, int(box[2])), min(HEIGHT, int(box[3]))
    if x1 <= x0 or y1 <= y0:
        return
    # Fast bbox-only alpha composite (5-8x faster than full-screen RGBA convert)
    crop = img.crop((x0, y0, x1, y1)).convert("RGBA")
    overlay = Image.new("RGBA", crop.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=radius, fill=fill, outline=outline, width=width)
    img.paste(Image.alpha_composite(crop, overlay).convert("RGB"), (x0, y0))


def draw_weather_icon(draw: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, size: int = 34, is_night: bool = False) -> None:
    s = size
    r = s // 3
    if kind in ("sun", "partly") and not is_night:
        sx = cx - (s // 7 if kind == "partly" else 0)
        sy = cy - (s // 7 if kind == "partly" else 0)
        sr = int(r * (0.78 if kind == "partly" else 0.92))
        # Sun rays
        for a in range(0, 360, 45):
            rad = math.radians(a)
            x1 = sx + math.cos(rad) * (sr + 3)
            y1 = sy + math.sin(rad) * (sr + 3)
            x2 = sx + math.cos(rad) * (sr + max(4, s // 6))
            y2 = sy + math.sin(rad) * (sr + max(4, s // 6))
            draw.line((x1, y1, x2, y2), fill=(255, 214, 70), width=max(1, s // 16))
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 210, 60))
    elif kind in ("sun", "partly") and is_night:
        mx = cx - (s // 8 if kind == "partly" else 0)
        my = cy - (s // 8 if kind == "partly" else 0)
        mr = int(r * (0.85 if kind == "partly" else 1.0))
        draw.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(245, 232, 172))
        draw.ellipse((mx - mr + mr * 0.65, my - mr - mr * 0.15, mx + mr + mr * 0.5, my + mr - mr * 0.2), fill=(18, 28, 56))

    if kind in ("partly", "cloud", "rain", "heavy_rain", "snow", "storm", "fog"):
        c_cy = cy + (s // 8 if kind == "partly" else (-s // 10 if kind in ("rain", "heavy_rain", "snow", "storm") else 0))
        w = int(s * 0.42)
        h = int(s * 0.22)
        col = (228, 236, 246) if kind not in ("storm", "heavy_rain") else (188, 198, 214)
        if kind == "fog":
            col = (210, 218, 228)
        draw.rounded_rectangle((cx - w, c_cy - h // 2, cx + w, c_cy + h), radius=h, fill=col)
        draw.ellipse((cx - int(w * 0.72), c_cy - int(h * 1.45), cx + int(w * 0.1), c_cy + int(h * 0.4)), fill=col)
        draw.ellipse((cx - int(w * 0.12), c_cy - int(h * 1.05), cx + int(w * 0.68), c_cy + int(h * 0.4)), fill=col)

    if kind in ("rain", "heavy_rain"):
        n = 3 if kind == "rain" else 4
        dx = max(5, s // 5)
        for i in range(n):
            x = cx - dx * (n - 1) // 2 + i * dx
            y0 = cy + s // 5
            draw.line((x, y0, x - 3, y0 + max(5, s // 4)), fill=(96, 188, 255), width=max(1, s // 15))
    elif kind == "snow":
        dx = max(6, s // 4)
        for i in (-1, 0, 1):
            x = cx + i * dx
            y = cy + s // 4 + (3 if i == 0 else 0)
            rr = max(1, s // 16)
            draw.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(235, 246, 255))
    elif kind == "storm":
        pts = [
            (cx + 1, cy + s // 12),
            (cx - 5, cy + s // 4 + 2),
            (cx, cy + s // 4 + 2),
            (cx - 3, cy + s // 2 - 1),
            (cx + 6, cy + s // 5 + 1),
            (cx + 1, cy + s // 5 + 1),
        ]
        draw.polygon(pts, fill=(255, 212, 48))
    elif kind == "fog":
        for i in range(2):
            y = cy + s // 4 + i * max(4, s // 7)
            draw.line((cx - s // 3, y, cx + s // 3, y), fill=(200, 212, 224), width=2)


THEMES = {
    "ocean": {
        "name": "海洋蓝",
        "cal_bg": ((16, 18, 28), (28, 30, 44)),
        "alm_bg": ((28, 22, 18), (44, 34, 26)),
        "ev_bg": ((14, 20, 34), (24, 34, 56)),
        "sb_bg": (4, 5, 10),
        "accent": (59, 130, 246),
        "clock": (245, 248, 255),
    },
    "midnight": {
        "name": "极夜黑",
        "cal_bg": ((6, 7, 10), (14, 16, 22)),
        "alm_bg": ((12, 10, 8), (22, 18, 14)),
        "ev_bg": ((6, 8, 12), (16, 18, 26)),
        "sb_bg": (0, 0, 0),
        "accent": (148, 163, 184),
        "clock": (226, 232, 240),
    },
    "amber": {
        "name": "琥珀金",
        "cal_bg": ((22, 16, 10), (38, 28, 18)),
        "alm_bg": ((30, 20, 12), (48, 32, 20)),
        "ev_bg": ((22, 16, 10), (40, 28, 18)),
        "sb_bg": (10, 6, 2),
        "accent": (245, 158, 11),
        "clock": (255, 214, 130),
    },
    "forest": {
        "name": "护眼绿",
        "cal_bg": ((10, 22, 18), (18, 38, 30)),
        "alm_bg": ((14, 24, 18), (24, 40, 30)),
        "ev_bg": ((10, 22, 18), (20, 38, 32)),
        "sb_bg": (4, 10, 8),
        "accent": (52, 211, 153),
        "clock": (209, 250, 229),
    },
}


def get_theme(name: str) -> dict:
    return THEMES.get(name, THEMES["ocean"])


def draw_status_bar(
    draw: ImageDraw.ImageDraw,
    title: str,
    time_str: str,
    battery_pct: Optional[int],
    charging: bool,
    wifi_ok: bool,
    page_idx: int,
    page_count: int = 6,
    pomo_badge: str = "",
    lang: str = "zh",
) -> None:
    f_sm = font(10, bold=False)
    f_b = font(10, bold=True)
    # Left title
    draw.text((8, 3), title, font=f_b, fill=(240, 245, 255))
    # Right: [E:EN/E:中 pill] + Wi-Fi dot + [pomo badge] + battery + time
    x = WIDTH - 8
    # Time
    tw = draw.textlength(time_str, font=f_sm)
    draw.text((x - tw, 3), time_str, font=f_sm, fill=(235, 242, 255))
    x -= tw + 6
    # Battery icon
    bw, bh = 16, 8
    by = 6
    draw.rounded_rectangle((x - bw, by, x - 2, by + bh), radius=2, outline=(220, 230, 245), width=1)
    draw.rectangle((x - 1, by + 2, x, by + bh - 2), fill=(220, 230, 245))
    if battery_pct is not None:
        fill_w = max(1, int((bw - 4) * max(0, min(100, battery_pct)) / 100))
        bcol = (74, 222, 128) if (charging or battery_pct > 25) else (248, 113, 113)
        draw.rectangle((x - bw + 2, by + 2, x - bw + 2 + fill_w, by + bh - 2), fill=bcol)
        ptxt = f"{battery_pct}%"
        pw = draw.textlength(ptxt, font=font(8))
        draw.text((x - bw - pw - 3, 5), ptxt, font=font(8), fill=(200, 212, 230))
        x -= bw + pw + 8
    else:
        x -= bw + 6
    # Optional Pomodoro mini badge (visible on all pages!)
    if pomo_badge:
        pbw = draw.textlength(pomo_badge, font=font(8, bold=True))
        draw.rounded_rectangle((x - pbw - 12, 4, x - 2, 15), radius=5, fill=(234, 88, 12))
        draw.ellipse((x - pbw - 9, 7, x - pbw - 5, 11), fill=(255, 240, 220))
        draw.text((x - pbw - 3, 4), pomo_badge, font=font(8, bold=True), fill=(255, 250, 245))
        x -= pbw + 16
    # Wi-Fi indicator dot
    wcol = (74, 222, 128) if wifi_ok else (148, 163, 184)
    draw.ellipse((x - 5, 7, x, 12), fill=wcol)
    x -= 10
    # Crisp language toggle hint pill (E:EN / E:中)
    lt = "E:中" if lang == "en" else "E:EN"
    lw = draw.textlength(lt, font=font(7, bold=True))
    draw.rounded_rectangle((x - lw - 7, 4, x, 15), radius=4, outline=(148, 163, 184), width=1)
    draw.text((x - lw - 3, 5), lt, font=font(7, bold=True), fill=(215, 228, 245))


from .i18n import get_tabs


def draw_page_dots(draw: ImageDraw.ImageDraw, page_idx: int, page_count: int = 6, label: str = "", lang: str = "zh") -> None:
    """Draw a clear iOS-style numbered bottom tab bar so 1-6 switching is obvious."""
    tabs = get_tabs(lang)
    f_tab = font(8, bold=True)
    f_dim = font(8, bold=False)
    tab_w = 48
    gap = 4
    total_w = len(tabs) * tab_w + (len(tabs) - 1) * gap
    x = (WIDTH - total_w) // 2
    y0 = HEIGHT - 14
    y1 = HEIGHT - 2
    for i, name in enumerate(tabs):
        if i == page_idx:
            draw.rounded_rectangle((x, y0, x + tab_w, y1), radius=5, fill=(255, 255, 255))
            tw = draw.textlength(name, font=f_tab)
            draw.text((x + (tab_w - tw) / 2, y0 + 1), name, font=f_tab, fill=(15, 23, 42))
        else:
            draw.rounded_rectangle((x, y0, x + tab_w, y1), radius=5, fill=(30, 40, 62))
            tw = draw.textlength(name, font=f_dim)
            draw.text((x + (tab_w - tw) / 2, y0 + 1), name, font=f_dim, fill=(186, 200, 222))
        x += tab_w + gap


def draw_esc_progress(img: Image.Image, progress: float, lang: str = "zh") -> None:
    """Show a sleek hold-to-exit ESC progress bar overlay."""
    progress = max(0.0, min(1.0, progress))
    pw, ph = 180, 30
    x0 = (WIDTH - pw) // 2
    y0 = (HEIGHT - ph) // 2
    glass_card(img, (x0, y0, x0 + pw, y0 + ph), radius=10, fill=(15, 23, 42, 230), outline=(248, 113, 113, 180), width=1)
    d = ImageDraw.Draw(img)
    txt = "Hold ESC to exit..." if lang == "en" else "按住 ESC 退出晴历..."
    tw = d.textlength(txt, font=font(9, bold=True))
    d.text((x0 + (pw - tw) / 2, y0 + 4), txt, font=font(9, bold=True), fill=(255, 240, 240))
    bx0, bx1 = x0 + 12, x0 + pw - 12
    d.rounded_rectangle((bx0, y0 + 19, bx1, y0 + 25), radius=3, fill=(52, 62, 82))
    fw = max(4, int((bx1 - bx0) * progress))
    d.rounded_rectangle((bx0, y0 + 19, bx0 + fw, y0 + 25), radius=3, fill=(248, 113, 113))


def draw_toast(img: Image.Image, msg: str) -> None:
    if not msg:
        return
    d = ImageDraw.Draw(img)
    f = font(11, bold=True)
    tw = d.textlength(msg, font=f)
    pw = int(tw + 24)
    x0 = (WIDTH - pw) // 2
    y0 = (HEIGHT - 24) // 2
    glass_card(img, (x0, y0, x0 + pw, y0 + 24), radius=12, fill=(15, 23, 42, 238), outline=(96, 165, 250, 220), width=1)
    d = ImageDraw.Draw(img)
    d.text((x0 + 12, y0 + 5), msg, font=f, fill=(255, 255, 255))
