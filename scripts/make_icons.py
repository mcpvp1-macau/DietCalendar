#!/usr/bin/env python3
"""Generate the local PWA icons used by Diet Calendar."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional


def use_project_venv_if_needed() -> None:
    try:
        import PIL  # noqa: F401
    except ModuleNotFoundError:
        project = Path(__file__).resolve().parents[1]
        venv_python = project / ".venv" / "bin" / "python"
        if venv_python.is_file() and os.environ.get("DIETCAL_ICON_VENV") != "1":
            env = os.environ.copy()
            env["DIETCAL_ICON_VENV"] = "1"
            os.execve(str(venv_python), [str(venv_python), __file__, *sys.argv[1:]], env)


use_project_venv_if_needed()

from PIL import Image, ImageDraw, ImageFont  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "static" / "icons"
SOURCE_SIZE = 1024


def find_font() -> Optional[Path]:
    candidates = [
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
    ]
    return next((path for path in candidates if path.is_file()), None)


def make_source() -> Image.Image:
    size = SOURCE_SIZE
    image = Image.new("RGBA", (size, size), "#111111")
    draw = ImageDraw.Draw(image)
    white = "#ffffff"
    stroke = 26

    font_path = find_font()
    if font_path:
        try:
            font = ImageFont.truetype(str(font_path), 330, index=0)
            box = draw.textbbox((0, 0), "食", font=font)
            text_x = (size - (box[2] - box[0])) // 2 - box[0]
            draw.text((text_x, 115), "食", font=font, fill=white, stroke_width=2)
        except OSError:
            font_path = None

    # A simple outlined bowl remains recognizable even if no CJK system font exists.
    if not font_path:
        draw.ellipse((350, 190, 674, 470), outline=white, width=stroke)
    draw.line((220, 535, 804, 535), fill=white, width=stroke)
    draw.line(
        ((245, 548), (275, 665), (350, 755), (440, 800), (584, 800), (674, 755), (749, 665), (779, 548)),
        fill=white,
        width=stroke,
        joint="curve",
    )
    draw.line((410, 835, 614, 835), fill=white, width=stroke)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    source = make_source()
    for filename, size in (
        ("icon-180.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
        ("apple-touch-icon.png", 180),
    ):
        source.resize((size, size), Image.Resampling.LANCZOS).save(OUT / filename, "PNG", optimize=True)
    print("Generated PWA icons in", OUT)


if __name__ == "__main__":
    main()
