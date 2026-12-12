"""Build Spidey's transparent Zoro animation strips from the supplied sprite sheets.

Run: python scripts/zoro_frames.py <directory containing the WhatsApp JPEGs>
The generated strips use the same index format as bot_overlay.PetFrames.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "pet" / "frames"
BASE = "WhatsApp Image 2026-12-11 at 2.38.43 PM"
SIZE = (176, 222)


def cut(sheet: Image.Image, column: int, total: int) -> Image.Image:
    left = round(column * sheet.width / total)
    right = round((column + 1) * sheet.width / total)
    crop = sheet.crop((left, 0, right, sheet.height)).convert("RGB")
    # The sheets have a vivid pink gradient, including JPEG edge noise.
    pixels = crop.load()
    mask = Image.new("L", crop.size)
    alpha = mask.load()
    for y in range(crop.height):
        for x in range(crop.width):
            r, g, b = pixels[x, y]
            pink = r > 140 and b > 110 and r > g * 1.35 and b > g * 1.25
            alpha[x, y] = 0 if pink else 255
    box = mask.getbbox()
    if not box:
        raise ValueError(f"No character in cell {column}")
    # Crop to the figure, then fit every pose to one stable baseline and centre.
    crop = crop.crop(box)
    mask = mask.crop(box).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.45))
    scale = min(150 / crop.width, 205 / crop.height)
    dims = (max(1, round(crop.width * scale)), max(1, round(crop.height * scale)))
    crop = crop.resize(dims, Image.Resampling.LANCZOS)
    mask = mask.resize(dims, Image.Resampling.LANCZOS)
    crop.putalpha(mask)
    frame = Image.new("RGBA", SIZE)
    frame.alpha_composite(crop, ((SIZE[0] - dims[0]) // 2, 212 - dims[1]))
    return frame


def main(source: Path) -> None:
    idle = Image.open(source / f"{BASE} (1).jpeg")
    emotion = Image.open(source / f"{BASE} (2).jpeg")
    run = Image.open(source / f"{BASE} (4).jpeg")
    poses = {
        "idle": [cut(idle, i, 5) for i in range(5)],
        "emotion": [cut(emotion, i, 8) for i in range(8)],
        "run": [cut(run, i, 8) for i in range(8)],
    }
    e, a, r = poses["emotion"], poses["idle"], poses["run"]
    strips = {
        "idle": a, "idle_l": [a[0]], "idle_r": [a[4]], "blink": [e[2]],
        "happy": [a[0], a[1], a[0], a[4]], "love": [a[1]],
        "wink": [a[0]], "sleepy": [e[4], e[5]], "surprised": [e[1]],
        "sad": [e[3], e[4], e[5]], "dizzy": [e[1], e[2]],
        "talk": [e[3], e[1]], "listen": [e[1], a[0]],
        "think": [e[2], e[4]], "yawn": [e[3], e[5]],
        "celebrate": [a[1], a[2], a[3]], "carry": [e[1]],
        "wave": [a[0], a[1], a[2], a[3], a[4]], "walk": r,
        "cheer": [a[1], a[2], a[3]], "blep": [a[0]],
        "grumpy": [e[6], e[3]], "headset": [e[3], e[1]],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    for name, frames in strips.items():
        sheet = Image.new("RGBA", (SIZE[0] * len(frames), SIZE[1]))
        for i, frame in enumerate(frames):
            sheet.alpha_composite(frame, (i * SIZE[0], 0))
        sheet.save(OUT / f"{name}.png", optimize=True)
    index = {"fps": 8, "scale": 1.0, "clip": [0, 0, *SIZE], "feet_y": 212,
             "head": [88, 54, 31], "strips": {name: {"frames": len(frames)} for name, frames in strips.items()}}
    (OUT / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(f"Built {len(strips)} Zoro states in {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "pet" / "source")
