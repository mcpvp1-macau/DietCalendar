#!/usr/bin/env python3
"""Generate the local PWA icons from the selected SVG source."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "logo" / "a-bowl.svg"
OUT = ROOT / "app" / "static" / "icons"
SOURCE_SIZE = 1024


def main() -> None:
    missing = [tool for tool in ("qlmanage", "sips") if shutil.which(tool) is None]
    if missing:
        print(f"提示：缺少 macOS 工具 {', '.join(missing)}，跳过图标生成。")
        return

    if not SOURCE.is_file():
        raise FileNotFoundError(f"图标源文件不存在：{SOURCE}")

    OUT.mkdir(parents=True, exist_ok=True)
    outputs = (
        ("icon-180.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
        ("apple-touch-icon.png", 180),
        ("favicon-32.png", 32),
    )

    with tempfile.TemporaryDirectory(prefix="diet-icons-") as tmp_dir:
        subprocess.run(
            ["qlmanage", "-t", "-s", str(SOURCE_SIZE), "-o", tmp_dir, str(SOURCE)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        source_png = Path(tmp_dir) / f"{SOURCE.name}.png"
        if not source_png.is_file():
            raise RuntimeError(f"渲染失败：{SOURCE.name}")

        for filename, size in outputs:
            subprocess.run(
                ["sips", "-z", str(size), str(size), str(source_png), "--out", str(OUT / filename)],
                check=True,
                stdout=subprocess.DEVNULL,
            )

    print(f"已从 {SOURCE} 生成 {len(outputs)} 个 PNG 图标到 {OUT}")


if __name__ == "__main__":
    main()
