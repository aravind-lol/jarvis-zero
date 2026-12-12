"""Spidey's keyboard, in its own small process (started with Spidey, ended with it).

The backend loads models and runs a web server; a keyboard hook inside it waits for that busy process on every key
pressed anywhere in Windows, so typing lagged and Windows quietly dropped the hook when it was too slow. Here the hooks
live in a process that does nothing else: Ctrl+Q (hold to talk), Ctrl then Windows (continuous listening), the talk
hotkey and the kill switch. A press is handed to the backend over 127.0.0.1 with Spidey's token, on a separate thread,
so the hook itself always returns at once. Only those chords are acted on; no other keystroke is recorded or sent."""
from __future__ import annotations

import ctypes
import http.client
import json
import queue
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from jarvis.hotkey import CallKeys, GlobalHotkey, KillSwitch  # noqa: E402  (ctypes only: starts in a blink)

PORT = 8600
GONE_S = 20          # the backend gone this long after it was up (Spidey stopped): this helper ends too
WAIT_S = 180         # how long it waits for a backend that hasn't answered yet (a slow first start)


def log(line: str) -> None:
    """pythonw has no console: what went wrong goes to data/keys.log (never a keystroke)."""
    try:
        with (ROOT / "data" / "keys.log").open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except OSError:
        pass


def token() -> str:
    try:
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("JARVIS_API_TOKEN="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


class Conn:
    """One kept-open connection to the backend, used by one thread only, with its own timeout."""

    def __init__(self, timeout: float):
        self.timeout = timeout
        self.headers = {"x-jarvis-token": token(), "Content-Type": "application/json", "Host": f"127.0.0.1:{PORT}"}
        self._conn: http.client.HTTPConnection | None = None
        self.status = 0                               # the last HTTP status (0: no answer)

    def request(self, method: str, path: str, body: dict | None = None):
        for attempt in (1, 2):
            sent = False
            try:
                if self._conn is None:
                    self._conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=self.timeout)
                self._conn.request(method, path, body=json.dumps(body or {}) if method == "POST" else None,
                                   headers=self.headers)
                sent = True
                r = self._conn.getresponse()
                data = r.read()
                self.status = r.status
                return json.loads(data) if r.status == 200 and data else None
            except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError, ConnectionAbortedError) as exc:
                self._conn, self.status = None, 0
                # a kept-open connection the server had closed: the request never arrived, so it is sent once more.
                # Anything else (a timeout after sending) is not repeated: a press must never count twice.
                if attempt == 2 or (sent and not isinstance(exc, http.client.RemoteDisconnected)):
                    return None
            except (OSError, http.client.HTTPException, ValueError):
                self._conn, self.status = None, 0
                return None


class Link:
    """Presses go out in order on their own thread, so the keyboard hook never waits."""

    def __init__(self):
        self.out: "queue.Queue" = queue.Queue()
        self.sender = Conn(timeout=20)
        threading.Thread(target=self._send_loop, daemon=True, name="keys-send").start()

    def press(self, action: str, body: dict | None = None) -> None:
        self.out.put((action, body))                 # never blocks the hook

    def _send_loop(self) -> None:
        while True:
            action, body = self.out.get()
            self.sender.request("POST", f"/api/keys/{action}", body)


def main() -> None:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if k32.CreateMutexW(None, False, "SpideyKeys") and ctypes.get_last_error() == 183:
        return                                       # already running
    link = Link()
    poll = Conn(timeout=2)
    state = {"call": False}
    keys: list = []

    def start_keys(s: dict) -> None:
        listen = [c for c in [s.get("listen_hotkey"), "ctrl+alt+space", "ctrl+alt+j", "ctrl+shift+space"] if c]
        hk = GlobalHotkey(list(dict.fromkeys(listen)), lambda: link.press("listen")).start()
        kill = KillSwitch(s.get("kill_hotkey") or KillSwitch.DEFAULT, lambda: link.press("kill")).start()
        keys.extend([hk, kill])
        report = {"hotkey": {"combo": hk.active, "error": hk.error},
                  "kill_hotkey": {"combo": kill.active, "error": kill.error, "fallback": kill.fallback_used}}
        if s.get("call_keys"):
            ck = CallKeys(lambda down: link.press("talk_down" if down else "talk_up"), lambda: link.press("toggle"),
                          lambda: state["call"]).start()
            keys.append(ck)
            report["call_keys"] = {"active": ck.active, "error": ck.error}
        link.press("report", report)

    def stop_keys() -> None:
        for k in keys:
            k.stop()
        keys.clear()

    started = last_seen = time.monotonic()
    seen = False
    while True:
        s = poll.request("GET", "/api/keys/state")
        now = time.monotonic()
        if s is not None:
            seen, last_seen = True, now
            state["call"] = bool(s.get("call"))
            try:
                if s.get("external") and not keys:
                    start_keys(s)
                elif not s.get("external") and keys:
                    stop_keys()                      # this backend holds its own keys: never both at once
            except Exception as exc:                 # noqa: BLE001 — logged, and tried again on the next round
                log(f"keys could not start: {type(exc).__name__}: {exc}")
                stop_keys()
        else:
            state["call"] = False                    # no answer: never hold back Ctrl+Q for a call we can't see
            if poll.status in (401, 403, 503):
                log(f"the backend refused the helper ({poll.status}): check JARVIS_API_TOKEN in .env")
            if (seen and now - last_seen > GONE_S) or (not seen and now - started > WAIT_S):
                break                                # Spidey has stopped (or never came up): so does its keyboard
        time.sleep(0.15 if keys else 0.3)            # the call keys need to know quickly when a call starts
    stop_keys()


if __name__ == "__main__":
    main()
