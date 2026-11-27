#!/usr/bin/env python3
"""Render preview.png: weather icons, wind arrows, and a full 128×64 frame."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
LED = Path("/home/piryu/LEDMatrix")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(LED))

from manager import (  # noqa: E402
    CLEAR_CODES,
    DRIZZLE_CODES,
    FOG_CODES,
    ICE_CODES,
    PARTLY_CLOUDY_CODES,
    RAIN_HEAVY_CODES,
    RAIN_LIGHT_CODES,
    SNOW_CODES,
    STORM_CODES,
    COLOR_ORANGE,
    DresdenDeparturesPlugin,
    WeatherIcon,
)

ICONS: list[WeatherIcon] = [
    "sun",
    "partly_cloudy",
    "cloud",
    "drizzle",
    "rain_light",
    "rain_heavy",
    "snow",
    "ice",
    "fog",
    "storm",
]

WIND_FROM_LABELS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
WIND_FROM_DEG = (0, 45, 90, 135, 180, 225, 270, 315)

ICON_CELL = 36
WIND_CELL = 32
PAD = 12
LABEL_H = 22
SCALE = 8


def _font(size: int = 9) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default()


def code_samples() -> dict[str, list[int]]:
    return {
        "sun": sorted(CLEAR_CODES),
        "partly_cloudy": sorted(PARTLY_CLOUDY_CODES),
        "cloud": [3] + [c for c in (4, 10, 11) if c not in CLEAR_CODES],
        "drizzle": sorted(DRIZZLE_CODES),
        "rain_light": sorted(RAIN_LIGHT_CODES),
        "rain_heavy": sorted(RAIN_HEAVY_CODES),
        "snow": sorted(SNOW_CODES),
        "ice": sorted(ICE_CODES),
        "fog": sorted(FOG_CODES),
        "storm": sorted(STORM_CODES),
    }


class _MockDisplay:
    width = 128
    height = 64
    image: Image.Image | None = None

    def update_display(self) -> None:
        pass


class _MockCache:
    def get(self, *_a: Any, **_k: Any) -> Any:
        return None

    def set(self, *_a: Any, **_k: Any) -> None:
        pass


class _MockPluginManager:
    plugins_dir = str(LED / "plugins")


class _FramePreview(DresdenDeparturesPlugin):
    def __init__(self) -> None:
        config = {
            "stop_id": "preview",
            "stop_name": "Postplatz",
            "show_station_header": True,
            "max_departures": 6,
            "sidebar_percent": 40,
            "timezone": "Europe/Berlin",
        }
        super().__init__(
            "dresden-departures-preview",
            config,
            _MockDisplay(),
            _MockCache(),
            _MockPluginManager(),
        )


def _sample_departures(now: datetime) -> list[dict[str, Any]]:
    rows = [
        ("3", "Coschütz", 2),
        ("7", "Weixdorf", 5),
        ("8", "Südvorstadt", 9),
        ("10", "Striesen", 14),
        ("12", "Leutewitz", 18),
        ("4", "Laubegast", 22),
    ]
    out: list[dict[str, Any]] = []
    for line, direction, mins in rows:
        when = now + timedelta(minutes=mins)
        out.append(
            {
                "line": line,
                "direction": direction,
                "minutes": mins,
                "departs_at": when.isoformat(),
            }
        )
    return out


def _sample_weather(now: datetime) -> dict[str, Any]:
    times = [(now + timedelta(hours=i)).replace(minute=0, second=0, microsecond=0) for i in range(48)]
    time_strs = [t.isoformat() for t in times]
    return {
        "temp": 4.2,
        "weather_code": 3,
        "wind_speed": 12,
        "wind_direction": 225,
        "hourly": {
            "time": time_strs,
            "weather_code": [3] * 48,
            "temperature_2m": [float(3 + (i % 5)) for i in range(48)],
        },
    }


def render_frame(preview: DresdenDeparturesPlugin, now: datetime) -> Image.Image:
    preview._station_name = "Postplatz"
    preview._departures = _sample_departures(now)
    preview._weather = _sample_weather(now)
    preview._last_render_key = None
    preview._cached_image = None
    preview.display(force_clear=True)
    assert preview.display_manager.image is not None
    return preview.display_manager.image.copy()


def draw_weather_icons(preview: DresdenDeparturesPlugin, draw: ImageDraw.ImageDraw, y0: int) -> int:
    font = _font()
    samples = code_samples()
    cols = len(ICONS)
    img_w = PAD * 2 + cols * ICON_CELL
    draw.text(
        (PAD, y0),
        "Weather icons @ 12px (current + forecast)",
        fill=COLOR_ORANGE,
        font=font,
    )
    y = y0 + 20
    size = 12
    for col_i, name in enumerate(ICONS):
        x = PAD + col_i * ICON_CELL
        cx = x + (ICON_CELL - size) // 2
        cy = y + 2
        preview._draw_weather_icon(draw, cx, cy, size, name)
        codes = samples.get(name, [])
        code_txt = ",".join(str(c) for c in codes[:6])
        if len(codes) > 6:
            code_txt += "…"
        draw.text((x - 2, y + ICON_CELL + 2), name[:10], fill=COLOR_ORANGE, font=font)
        draw.text((x - 2, y + ICON_CELL + 11), f"WMO {code_txt}", fill=(120, 120, 120), font=font)
    return y + ICON_CELL + LABEL_H + 8


def draw_wind_arrows(preview: DresdenDeparturesPlugin, draw: ImageDraw.ImageDraw, y0: int) -> int:
    font = _font()
    cols = len(WIND_FROM_DEG)
    img_w = PAD * 2 + cols * WIND_CELL
    draw.text(
        (PAD, y0),
        "Wind wedge @ 5px (tip = downwind; label = wind FROM)",
        fill=COLOR_ORANGE,
        font=font,
    )
    y = y0 + 20
    for col_i, (label, from_deg) in enumerate(zip(WIND_FROM_LABELS, WIND_FROM_DEG, strict=True)):
        x = PAD + col_i * WIND_CELL
        cx = x + WIND_CELL // 2
        cy = y + WIND_CELL // 2
        preview._draw_wind_arrow(draw, cx, cy, float(from_deg))
        lw = font.getlength(label) if hasattr(font, "getlength") else len(label) * 5
        draw.text((x + (WIND_CELL - lw) / 2, y + WIND_CELL + 2), label, fill=COLOR_ORANGE, font=font)
        draw.text((x - 2, y + WIND_CELL + 11), f"{from_deg}°", fill=(120, 120, 120), font=font)
    note_y = y + WIND_CELL + LABEL_H + 4
    draw.text(
        (PAD, note_y),
        "Unused on matrix: Dhole wind/cloud_wind @ 32px in assets/weather/dhole/ (too large / wrong style).",
        fill=(140, 140, 140),
        font=font,
    )
    return note_y + 16


def main() -> None:
    preview = _FramePreview()
    now = datetime.now(ZoneInfo("Europe/Berlin"))

    weather_h = 20 + ICON_CELL + LABEL_H + 8
    wind_h = 20 + WIND_CELL + LABEL_H + 24
    frame_h = 64 + 40
    cols_w = max(PAD * 2 + len(ICONS) * ICON_CELL, PAD * 2 + len(WIND_FROM_DEG) * WIND_CELL, 128 + PAD * 2)
    img_h = PAD + weather_h + 12 + wind_h + 12 + frame_h + PAD

    img = Image.new("RGB", (cols_w, img_h), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    y = PAD
    y = draw_weather_icons(preview, draw, y)
    y += 12
    y = draw_wind_arrows(preview, draw, y)
    y += 12

    draw.text((PAD, y), "Full display 128×64 (sample data)", fill=COLOR_ORANGE, font=_font())
    y += 18
    frame = render_frame(preview, now)
    img.paste(frame, (PAD, y))

    out = ROOT / "preview.png"
    scaled = img.resize((cols_w * SCALE, img_h * SCALE), Image.Resampling.NEAREST)
    scaled.save(out)
    print(out)

    old = ROOT / "weather_icon_reference.png"
    if old.is_file():
        old.unlink()


if __name__ == "__main__":
    main()