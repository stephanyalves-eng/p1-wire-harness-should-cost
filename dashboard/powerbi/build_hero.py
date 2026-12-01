"""Prepare the Home page hero image from the supplied photo.

    python dashboard/powerbi/build_hero.py

The source (assets/source/harness-hero.webp, 2000 x 667, supplied by the author) is cropped to the
hero band's 1280 x 333 proportion and resized to twice that for sharp rendering. Its left side is
then blended toward Deep Forest, strongest at the top, so the Ivory title written over that area
keeps its contrast: the photo has a light spot in its top-left corner. The colour comes from
tokens.json. The result is written to assets/brand/p1-hero-harness.jpg and registered by
build_chrome.py.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "assets" / "source" / "harness-hero.webp"
OUT = HERE / "assets" / "brand" / "p1-hero-harness.jpg"
BAND = (1280, 333)  # hero band on the 1280 x 720 canvas
SCALE = 2
CROP_TOP = 0  # keep the top of the photo: the copper coil stays below the text block
FADE_END = 0.55  # share of the width over which the left-side blend fades out
MAX_ALPHA = 0.82  # blend strength at the top-left corner


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))


def build() -> Path:
    tokens = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))["light"]
    forest = _hex(tokens["sa-forest-900"])
    photo = Image.open(SOURCE).convert("RGB")
    w, h = photo.size
    crop_h = round(w * BAND[1] / BAND[0])
    photo = photo.crop((0, CROP_TOP, w, CROP_TOP + crop_h))
    size = (BAND[0] * SCALE, BAND[1] * SCALE)
    photo = photo.resize(size, Image.LANCZOS)
    # alpha mask: strongest at the top-left, gone by FADE_END of the width
    mask = Image.new("L", size)
    px = mask.load()
    fade_w = size[0] * FADE_END
    for y in range(size[1]):
        vertical = 1 - 0.45 * y / size[1]
        for x in range(int(fade_w)):
            px[x, y] = round(255 * MAX_ALPHA * (1 - x / fade_w) ** 1.4 * vertical)
    tinted = Image.composite(Image.new("RGB", size, forest), photo, mask)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tinted.save(OUT, quality=86, optimize=True, progressive=True)
    return OUT


if __name__ == "__main__":
    print(f"wrote {build()}")
