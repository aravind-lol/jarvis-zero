"""Records Spidey's character (assets/pet/spidey.html, the design reference's own SVG and CSS) as frames for the bot.

Run once after changing the character:  .venv\\Scripts\\python.exe scripts\\pet_frames.py
It opens the page in a headless Brave on this laptop (a local file, a fresh temporary profile, no network), steps each
move's CSS animations to exact times and saves a transparent PNG strip per move in assets/pet/frames/, plus index.json.
The floating bot only reads those PNGs, so Brave is never needed while Spidey runs."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "assets" / "pet" / "spidey.html"
OUT = ROOT / "assets" / "pet" / "frames"
FPS = 12
SCALE = 0.8                         # stored size: enough for a 200% screen, light on disk
CLIP = (12, 14, 176, 222)          # x, y, w, h in the character's own units (1 px each): the body without the floor
FEET_Y = 212                        # where the soles meet the floor, inside the clip
HEAD = (88, 82, 60)                 # head centre x, y and radius inside the clip (for the bot's ring and thinking dots)

# name: (classes, seconds per loop, eye direction -1/0/1, calm). Calm strips leave hops, tilts and spins to the bot.
STRIPS = {
    "idle": ("s-idle e-open m-smile", 3.2, 0, True),
    "idle_l": ("s-idle e-open m-smile", 3.2, -1, True),
    "idle_r": ("s-idle e-open m-smile", 3.2, 1, True),
    "blink": ("s-idle e-closed m-smile", 3.2, 0, True),
    "happy": ("s-happy e-happy m-open b-on", 2.4, 0, True),
    "love": ("s-love e-heart m-open b-on", 2.4, 0, True),
    "wink": ("s-shy e-wink m-smile b-on", 2.4, 0, True),
    "sleepy": ("s-sleep e-closed m-flat", 3.2, 0, True),
    "surprised": ("s-surprised e-wide m-o", 2.4, 0, True),
    "sad": ("s-sad e-sad m-frown", 3.0, 0, True),
    "dizzy": ("s-dizzy e-spiral m-o", 2.4, 0, True),
    "talk": ("s-talk e-open m-talk", 2.2, 0, True),
    "listen": ("s-listen e-wide m-smile", 2.4, 0, True),
    "think": ("s-think e-squint m-flat", 3.0, 0, True),
    "yawn": ("s-yawn e-closed m-yawn", 3.0, 0, True),
    "celebrate": ("s-celebrate e-star m-grin", 2.4, 0, True),
    "carry": ("s-carry e-wide m-o", 2.1, 0, True),
    "wave": ("s-wave e-happy m-open", 2.7, 0, True),
    "walk": ("s-walk e-open m-smile", 2.5, 0, True),
    "cheer": ("s-cheer e-happy m-open", 2.4, 0, True),
    "blep": ("s-happy e-happy m-grin b-on", 2.4, 0, True),
    "grumpy": ("s-grumpy e-sad m-flat", 1.8, 0, True),
    "headset": ("s-headset e-open m-talk", 2.2, 0, True),
}


def find_brave() -> str:
    import os
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "")):
        p = Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
        if base and p.exists():
            return str(p)
    sys.exit("Brave is needed once to record the frames (it isn't installed).")


async def record() -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    profile = Path(tempfile.mkdtemp(prefix="spidey-frames-"))
    brave = subprocess.Popen([find_brave(), "--headless=new", f"--remote-debugging-port={port}", "--remote-allow-origins=*",
                              f"--user-data-dir={profile}", "--no-first-run", "--disable-extensions", "--hide-scrollbars",
                              "--window-size=260,300", "--force-device-scale-factor=1", PAGE.as_uri()],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        url = None
        for _ in range(100):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1))
                url = next(t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page" and "spidey" in t.get("url", ""))
                break
            except Exception:
                time.sleep(0.1)
        if not url:
            sys.exit("Brave did not open the character page.")
        async with websockets.connect(url, max_size=2 ** 26) as ws:
            n = 0

            async def cdp(method: str, **params):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == n:
                        if "error" in m:
                            raise RuntimeError(f"{method}: {m['error']}")
                        return m.get("result", {})

            await cdp("Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0})
            await cdp("Emulation.setDeviceMetricsOverride", width=260, height=300, deviceScaleFactor=1, mobile=False)
            OUT.mkdir(parents=True, exist_ok=True)
            index = {"fps": FPS, "scale": SCALE, "clip": CLIP, "feet_y": FEET_Y, "head": HEAD, "strips": {}}
            x, y, w, h = CLIP
            for name, (classes, secs, look, calm) in STRIPS.items():
                count = max(1, round(secs * FPS))
                js = (f"(()=>{{const p=document.getElementById('pet');p.className={json.dumps(classes + (' calm' if calm else ''))};"
                      f"p.querySelectorAll('.pupils').forEach(e=>e.style.transform='translate({look * 5}px,0)');return 1}})()")
                await cdp("Runtime.evaluate", expression=js)
                sheet = Image.new("RGBA", (w * count, h), (0, 0, 0, 0))
                for i in range(count):
                    t_ms = i * 1000 / FPS
                    await cdp("Runtime.evaluate", awaitPromise=True, expression=(
                        "new Promise(r=>{document.getAnimations().forEach(a=>{a.pause();a.currentTime=%f});"
                        "requestAnimationFrame(()=>requestAnimationFrame(()=>r(1)))})" % t_ms))
                    shot = await cdp("Page.captureScreenshot", format="png", fromSurface=True,
                                     clip={"x": x, "y": y, "width": w, "height": h, "scale": 1})
                    frame = Image.open(io.BytesIO(base64.b64decode(shot["data"]))).convert("RGBA")
                    sheet.paste(frame, (i * w, 0))
                sheet = sheet.resize((round(w * SCALE) * count, round(h * SCALE)), Image.LANCZOS)
                # 256 colours with see-through edges: looks the same at the bot's size, a tenth of the file
                sheet = sheet.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
                sheet.save(OUT / f"{name}.png", optimize=True)
                index["strips"][name] = {"frames": count}
                print(f"{name:10} {count} frames", flush=True)
            (OUT / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    finally:
        brave.kill()
        brave.wait(10)
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(record())
