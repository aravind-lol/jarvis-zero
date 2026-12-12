"""Ctrl+Alt+Shift+J: starts Spidey if it isn't running, stops it if it is. The quick path (no PowerShell).

The Desktop shortcut "Spidey" carries the chord and runs this with pythonw. Starting launches the backend, the
floating bot (with its panel) and the key helper all at once, so the bot is on screen while the backend is still
loading. Stopping ends Spidey's own processes and a live call's window; MausBot is left running either way.
toggle-spidey.ps1 does the same and is kept for the shortcut's set-up (-Install)."""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv" / "Scripts"
DATA = ROOT / "data"
NO_WINDOW = 0x08000000 | 0x00000200            # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
SCRIPTS = {"bot_overlay.py", "jarvis_panel.py", "jarvis_board.py", "jarvis_island.py", "jarvis_memes.py",
           "jarvis_apps.py", "spidey_keys.py"}            # Spidey's own scripts, matched by their full path


def log(line: str) -> None:
    DATA.mkdir(exist_ok=True)
    with (DATA / "toggle.log").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


def role(p: psutil.Process) -> str:
    """'backend', 'part' (the bot, its windows, the key helper) or '' for anything else, even in the same venv."""
    try:
        exe, args = p.info["exe"] or "", list(p.info["cmdline"] or [])
    except (KeyError, TypeError):
        return ""
    try:
        if Path(exe).resolve().parent != VENV.resolve():
            return ""
    except OSError:
        return ""
    if args[1:3] == ["-m", "jarvis"]:                # exactly `python -m jarvis` (not pytest or a script mentioning it)
        return "backend"
    for a in args[1:2]:                              # the script it runs, by its full path inside this project
        try:
            if Path(a).resolve().parent == (ROOT / "scripts").resolve() and Path(a).name in SCRIPTS:
                return "part"
        except OSError:
            pass
    return ""


def spidey_processes() -> list[psutil.Process]:
    return [p for p in psutil.process_iter(["pid", "exe", "cmdline"]) if p.pid != os.getpid() and role(p)]


def port_open() -> bool:
    return any(c.laddr and c.laddr.port == 8600 and c.status == psutil.CONN_LISTEN
               for c in psutil.net_connections("tcp4"))


def stop(procs: list[psutil.Process]) -> None:
    log(f"stop: {len(procs)} processes")
    for p in procs:
        try:
            p.kill()
        except psutil.Error:
            pass
    for p in psutil.process_iter(["name", "cmdline"]):          # a live call's window (its own Brave profile only)
        try:
            if (p.info["name"] or "").lower() == "brave.exe" and "brave-call" in " ".join(p.info["cmdline"] or []):
                p.kill()
        except (psutil.Error, TypeError):
            pass
    if (Path(os.environ.get("TEMP", "")) / "spidey-mausbot-window.json").exists():   # MausBot's window back as it was
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(ROOT / "backend" / "jarvis" / "mausbot_call.ps1"), "-Action", "restore"],
                         creationflags=NO_WINDOW, close_fds=True)


def token() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("JARVIS_API_TOKEN="):
            return line.split("=", 1)[1].strip()
    return ""


def start() -> None:
    log("start")
    DATA.mkdir(exist_ok=True)
    env = {**os.environ, "SPIDEY_KEYS": "helper"}                # the key helper owns every shortcut
    subprocess.Popen([str(VENV / "python.exe"), "-m", "jarvis"], cwd=ROOT / "backend", env=env,
                     stdout=open(DATA / "server.log", "wb"), stderr=open(DATA / "server.err.log", "wb"),
                     creationflags=NO_WINDOW, close_fds=True)
    subprocess.Popen([str(VENV / "pythonw.exe"), str(ROOT / "scripts" / "bot_overlay.py"), "--panel"], cwd=ROOT,
                     stdout=open(DATA / "overlay.out.log", "wb"), stderr=open(DATA / "overlay.err.log", "wb"),
                     creationflags=NO_WINDOW, close_fds=True)
    subprocess.Popen([str(VENV / "pythonw.exe"), str(ROOT / "scripts" / "spidey_keys.py")], cwd=ROOT,
                     creationflags=NO_WINDOW, close_fds=True)
    # Hands-free voice mode listens all the time: switch the mic on once the backend answers.
    try:
        s = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    if s.get("io_mode") != "chat" and s.get("mode") == "hands_free":
        for _ in range(150):
            if port_open():
                try:
                    c = http.client.HTTPConnection("127.0.0.1", 8600, timeout=5)
                    c.request("POST", "/api/listen/start", body="{}", headers={"x-jarvis-token": token(),
                              "Content-Type": "application/json"})
                    c.getresponse().read()
                except OSError:
                    pass
                break
            time.sleep(0.2)


def main() -> None:
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if k32.CreateMutexW(None, False, "SpideyToggle") and ctypes.get_last_error() == 183:
        return                                       # a press is still being handled: a quick second press is ignored
    procs = spidey_processes()
    if any(role(p) == "backend" for p in procs):
        stop(procs)
    else:
        if procs:                                    # a leftover bot or helper without its backend: start clean
            stop(procs)
        start()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:                         # noqa: BLE001 — pythonw has no console: the reason goes to the log
        log(f"error: {type(exc).__name__}: {exc}")
        sys.exit(1)
