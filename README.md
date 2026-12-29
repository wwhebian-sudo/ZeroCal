# ZeroCal 晴历

Bilingual (ZH/EN) iOS-style **Weather, 7-Day Forecast, Perpetual Lunar Calendar, Chinese Almanac, Countdowns & StandBy Clock + Pomodoro Timer** for **M5Stack CardputerZero** (320×170 `/dev/fb0` + `tca8418c` evdev).

为 **M5Stack CardputerZero** 打造的 iOS 风格中英双语**天气、7日预报、万年历、老黄历、倒数日与 StandBy 待机时钟 + 番茄钟**应用。原生直写 `/dev/fb0`（RGB565）并独占接管 `tca8418c` 键盘输入（`EVIOCGRAB`），不与桌面抢键。

---

## Screenshots / 实机截图

| Weather / 天气 | 7-Day / 7日预报 | Calendar / 万年历 |
| :---: | :---: | :---: |
| ![Weather](screenshots/01_weather.png) | ![Forecast](screenshots/02_forecast.png) | ![Calendar](screenshots/03_calendar.png) |

| Almanac / 老黄历 | Events / 倒数日 | StandBy / 待机时钟 |
| :---: | :---: | :---: |
| ![Almanac](screenshots/04_almanac.png) | ![Events](screenshots/05_events.png) | ![StandBy](screenshots/06_standby.png) |

---

## Features / 核心功能

- **6 iOS-style views** with clear numbered bottom tab bar (`1`–`6` direct switch, zero arrow conflict).
- **Live Weather & Air Quality** (`Open-Meteo`, zero API key): dynamic sky gradient & starfield, 8-hour temperature curve + precipitation bars, 7-day gradient range bars, sunrise/sunset arc, PM2.5 / US AQI / wind / pressure, life advice, and smart rain/temperature-swing alerts.
- **Accurate IPv6 Geo-Location & Offline Cache**: prefers `myip.ipip.net` (IPv6) + `pypinyin` + Open-Meteo Geocoding with fallback to `ip-api.com`; caches weather JSON locally for offline use.
- **Perpetual Lunar Calendar & Almanac** (`lunar-python`): 42-cell month grid with lunar dates, solar terms, traditional festivals, statutory holidays (`休`/`班`), GanZhi, zodiac, constellation, Yi/Ji (`宜`/`忌`), ChongSha, PengZu, XingShen, and daily quotes.
- **Countdowns & Events**: yearly/monthly repeat rules, calendar dot indicators, and `Enter` detail popup modal.
- **StandBy Clock + Pomodoro Timer**: fixed-coordinate non-jittering blink colon, auto-dim night eye-care mode (23:00–07:00), global mini Pomodoro badge in the status bar, and ES8389 audio chime via `aplay`.
- **Built-in LAN Web Manager** (`http://<Zero-IP>:8765`): manage cities (Chinese/English search & IP auto-locate), events/countdowns, language (`中文`/`English`), 4 themes (Ocean / Midnight / Amber / Forest), Pomodoro durations, custom daily quote, brightness, and night mode.
- **Fast & Lean**: LRU-cached lunar/month data, cached calendar grid layer (~49ms warm redraw), bbox-only glass card compositing, `EVIOCGRAB` exclusive keyboard ownership, and instant exit (`<300ms`).

---

## Controls / 按键说明

| Key | Action |
| :--- | :--- |
| `1` – `6` | Switch page directly (`1Wx`/`1天气` .. `6Clk`/`6时钟`) |
| `Z` / `C` / `F` / `X` | CardputerZero bare arrows (no `Fn` needed) for Calendar/Almanac/Events |
| `[` / `]` | Previous / Next month (Calendar) |
| `T` | Jump to Today |
| `G` | Cycle saved cities |
| `I` | Re-detect city via IP |
| `R` | Force refresh weather |
| `E` | Toggle Chinese / English (`E:EN` / `E:中` pill in status bar) |
| `B` / `S` | Cycle brightness / Jump to StandBy clock |
| `Space` / `Backspace` | Start-pause / Reset Pomodoro (StandBy page) |
| `Enter` | Open / Close event detail modal (Events page) |
| Hold `ESC` (2s) | Exit cleanly back to launcher |

---

## Install / 安装

```bash
# Install Python helper libraries (if not already installed)
pip3 install --break-system-packages lunar-python pypinyin

# Install .deb package
sudo dpkg -i zerocal_1.1.0_arm64.deb
```

Source code is licensed under [MIT](LICENSE).
