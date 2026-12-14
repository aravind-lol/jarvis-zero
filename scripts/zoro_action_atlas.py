"""Extract the numbered Zoro poses and matching speech frames into one atlas.

The complete supplied sheet has slightly uneven cell sizes, so its measured grid
boundaries are recorded here. The other supplied sheet is a visual reference.
Each pose is kept once; index.json assigns poses to timed task animations.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/pet/source/zoro-actions-complete.jpeg"
OUT = ROOT / "assets/pet/frames"
GENERATED = ROOT / "assets/pet/generated"
CELL = (176, 222)
XS = (6, 132, 259, 385, 509, 634, 759, 884, 1009, 1129, 1250)
YS = (7, 141, 274, 409, 529, 652, 772, 883, 994, 1115, 1246)

# Frame IDs are the printed numbers in the supplied sheet. One event owns one
# action at a time; persistent states use steady poses to avoid visual flicker.
SEQUENCES = {
    "survey": ([1, 3, 7, 7, 1, 8, 8, 4, 1], 4),
    "check_map": ([31, 91, 91, 91, 92, 92, 91, 91, 93], 2),
    "journal": ([30, 36, 36, 36, 34, 34, 34, 36, 36, 34, 34, 30], 1),
    "tea_break": ([30, 78, 78, 79, 79, 78, 78, 30], 1),
    "settle": ([30, 50, 76, 76, 76, 76, 50, 30], 1),
    "look_up": ([3, 4, 5], 4),
    "stretch": ([75, 80, 9], 3),
    "deep_sleep": ([74], 1),
    "drift_off": ([71, 72, 72], 2),
    "idle": ([1], 1), "idle_l": ([7], 1), "idle_r": ([8], 1), "blink": ([2], 1),
    "listen": ([48], 1), "think": ([31], 1), "talk": ([101, 102, 103, 102], 4),
    "headset": ([101, 102, 103, 102], 4), "explain": ([40, 41], 2), "cheer": ([67], 1),
    "happy": ([17, 19], 3), "love": ([55], 1), "wink": ([60], 1),
    "sleepy": ([73], 1), "surprised": ([67], 1), "sad": ([68], 1),
    "dizzy": ([72], 1), "yawn": ([71], 1), "celebrate": ([51, 53, 54, 55, 80], 4),
    "carry": ([42], 1), "wave": ([11, 12], 3),
    "walk": ([21, 23], 6), "walk_l": ([21, 23], 6), "walk_r": ([22, 24], 6),
    "jump": ([25, 26, 27, 28, 29], 6),
    "sword": ([81, 82, 83, 84, 85, 86, 87, 88, 89, 90], 8),
    "blep": ([60], 1), "grumpy": ([69], 1),
    "read": ([36], 1), "computer": ([35], 1),
    "read_pages": ([37, 91, 92], 2), "tablet": ([34], 1),
    "point": ([20, 39], 2), "confused": ([44], 1), "facepalm": ([63], 1),
    "thumbs_up": ([16], 1), "greet": ([11, 12, 100], 3),
    "meditate": ([30, 50, 76], 2), "rest": ([74, 75], 1),
    "angry": ([61, 62, 69], 2), "proud": ([56, 95, 96], 2),
    "notice": ([3, 4, 5, 6, 9, 10], 3), "bow": ([13, 14], 2),
    "salute": ([15], 1), "calm": ([18], 1), "focus": ([32, 33, 38], 2),
    "scan": ([43, 45, 46, 47, 49], 2), "idea": ([52], 1),
    "sigh": ([57], 1), "laugh": ([58, 59], 3), "fatigue": ([64, 70], 2),
    "shrug": ([65, 66], 2), "breathe": ([77], 1), "tea": ([78, 79], 2),
    "plan": ([93, 94], 2), "bandana": ([97, 98], 2), "gratitude": ([99], 1),
}

# Every supplied number has a situation, even if it is only used on an explicit
# reaction or in the animation showcase. These groups are catalog metadata.
SITUATIONS = (
    (1, 10, "idle or noticing"), (11, 20, "greeting or acknowledging"),
    (21, 29, "walking running or jumping"), (30, 39, "sitting thinking reading or computing"),
    (40, 49, "explaining listening or asking"), (50, 50, "meditating"),
    (51, 60, "success joy or gratitude"), (61, 70, "frustration fatigue or surprise"),
    (71, 79, "rest sleep or recovery"), (80, 80, "waking and cheering"),
    (81, 90, "sword practice"), (91, 100, "reading planning answering or greeting"),
)
LOOPING = {"idle", "idle_l", "idle_r", "blink", "listen", "think", "talk", "headset", "cheer",
           "sleepy", "read", "computer", "walk", "walk_l", "walk_r"}


def extract(sheet: Image.Image, number: int) -> Image.Image:
    row, col = divmod(number - 1, 10)
    crop = sheet.crop((XS[col] + 4, YS[row] + 4, XS[col + 1] - 3, YS[row + 1] - 3)).convert("RGB")
    rgb = np.asarray(crop).astype(np.int16)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    cream = (r > 218) & (g > 210) & (b > 186) & ((r - g) < 24) & ((g - b) < 35)
    foreground = ~cream
    labels, count = ndimage.label(foreground, structure=np.ones((3, 3), dtype=bool))
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    if not count or not sizes.max():
        raise ValueError(f"Pose {number} has no character")
    body = labels == sizes.argmax()  # excludes the printed number and grid lines
    body = ndimage.binary_fill_holes(body)
    ys, xs = np.where(body)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    alpha = Image.fromarray((body * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.35))
    figure = crop.crop(box)
    alpha = alpha.crop(box)
    # Preserve the body proportions of crouching, seated and airborne poses.
    seated = {25, 28, 30, 32, 34, 35, 36, 46, 50, 64, 73, 75, 76, 78, 79}
    height = 155 if number == 74 else 168 if number in seated else 184 if number in (26, 27, 29) else 205
    scale = min(166 / figure.width, height / figure.height)
    dims = (max(1, round(figure.width * scale)), max(1, round(figure.height * scale)))
    figure = figure.resize(dims, Image.Resampling.LANCZOS)
    figure.putalpha(alpha.resize(dims, Image.Resampling.LANCZOS))
    frame = Image.new("RGBA", CELL)
    frame.alpha_composite(figure, ((CELL[0] - dims[0]) // 2, 212 - dims[1]))
    return frame


def generated_speech(filename: str) -> Image.Image:
    # Every speech frame uses the same body pixels, bounds and scale. Only a
    # feathered mouth region comes from the generated expression variant.
    base = Image.open(GENERATED / "talk_small.png").convert("RGBA")
    figure = base.copy()
    if filename != "talk_small.png":
        variant = Image.open(GENERATED / filename).convert("RGBA")
        if variant.size != base.size:
            raise ValueError(f"Speech frame {filename} has a different canvas")
        mask = Image.new("L", base.size)
        ImageDraw.Draw(mask).ellipse((580, 442, 682, 511), fill=255)
        figure.paste(variant, (0, 0), mask.filter(ImageFilter.GaussianBlur(5)))
    bounds = base.getchannel("A").getbbox()
    if bounds is None:
        raise ValueError(f"Speech frame {filename} is empty")
    figure = figure.crop(bounds)
    scale = min(158 / figure.width, 205 / figure.height)
    dims = (round(figure.width * scale), round(figure.height * scale))
    figure = figure.resize(dims, Image.Resampling.LANCZOS)
    frame = Image.new("RGBA", CELL)
    frame.alpha_composite(figure, ((CELL[0] - dims[0]) // 2, 212 - dims[1]))
    return frame


def main() -> None:
    sheet = Image.open(SOURCE)
    if sheet.size != (1254, 1254):
        raise ValueError(f"Unexpected Zoro sheet dimensions: {sheet.size}")
    atlas = Image.new("RGBA", (CELL[0] * 10, CELL[1] * 11))
    for number in range(1, 101):
        row, col = divmod(number - 1, 10)
        atlas.alpha_composite(extract(sheet, number), (col * CELL[0], row * CELL[1]))
    for number, filename in ((101, "talk_closed.png"), (102, "talk_small.png"),
                             (103, "talk_open.png")):
        atlas.alpha_composite(generated_speech(filename), ((number - 101) * CELL[0], 10 * CELL[1]))
    OUT.mkdir(parents=True, exist_ok=True)
    atlas.save(OUT / "atlas.png", optimize=True)
    poses = {str(n): {"row": (n - 1) // 10, "column": (n - 1) % 10,
                      "situation": next(label for lo, hi, label in SITUATIONS if lo <= n <= hi)}
             for n in range(1, 101)}
    poses.update({str(n): {"row": 10, "column": n - 101, "situation": "speaking"}
                  for n in (101, 102, 103)})
    actions = {name: {"poses": ids, "frames": len(ids), "fps": fps, "loop": name in LOOPING}
               for name, (ids, fps) in SEQUENCES.items()}
    index = {"atlas": "atlas.png", "fps": 8, "scale": 1.0, "clip": [0, 0, *CELL],
             "feet_y": 212, "head": [88, 54, 31], "poses": poses, "strips": actions}
    (OUT / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(f"Built {len(poses)} poses and {len(actions)} timed actions in one atlas")


if __name__ == "__main__":
    main()
