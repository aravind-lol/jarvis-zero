"""Live calls after MausBot's: the call controller (requests read from the heard words, the brain's answer spoken in short
pieces, hang-up only on a whole request) and the server's call routes. No network, no microphone."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from conftest import EnergyVAD, FakeBrain, FakeSTT, FakeTTS
from jarvis import livecall, server
from jarvis.conversation import route_all
from jarvis.testing import ScriptedMic, SilentSpeaker


@pytest.mark.parametrize("text, hang", [("hang up", True), ("Okay, thanks, please end the call now.", True),
                                        ("bye, hang up, spidey", True), ("don't hang up", False),
                                        ("how do I end the call?", False), ("hang up the poster", False)])
def test_hang_up_only_on_a_whole_request(text, hang):
    assert livecall.spoken_hang_up(text) is hang


def test_the_voice_gets_only_the_delegate_tool_and_the_policy(monkeypatch):
    monkeypatch.setattr(livecall, "FRIEND", False)           # the friend layer adds one more tool, `remember` (test_friend.py)
    setup = livecall.live_setup()
    assert [f["name"] for f in setup["tools"][0]["functionDeclarations"]] == ["delegate"]
    rules = setup["systemInstruction"]["parts"][0]["text"]
    assert "Delegate to the backend when:" in rules and "[Zoro]" in rules and "Do not end the call yourself" in rules
    assert livecall.field_mask(setup).startswith("model,generationConfig.responseModalities")


def test_long_replies_are_cut_to_three_short_pieces():
    chunks = livecall.spoken_chunks(" ".join(f"Sentence {i} is about the plan for today." for i in range(80)))
    assert len(chunks) == 3 and chunks[-1].endswith(livecall.MORE_TO_SAY) and all(len(c.encode()) <= 560 for c in chunks)
    assert livecall.spoken_chunks("**Done**, sir.") == ["Done, sir."]


def run_call(script, handle_reply="It is sunny.", slow=0.0):
    """Runs a call: script(call) feeds it events; returns (commands, requests the brain got, ended)."""
    asked, ended = [], []

    async def handle(text):
        asked.append(text)
        await asyncio.sleep(slow)
        return handle_reply

    async def go():
        call = livecall.LiveCall(handle, lambda: ended.append(True))
        await script(call)
        commands = (await call.poll(False))["commands"]
        call.close()
        return commands
    return asyncio.run(go()), asked, ended


def test_a_request_is_read_from_the_heard_words_and_answered_in_turn(monkeypatch):
    monkeypatch.setattr(livecall, "DELEGATION_SETTLE_S", 0.01)

    async def script(call):
        call.receive([{"type": "connected"}, {"type": "heard", "text": "what's the weather", "startMs": 100, "endMs": 900},
                      {"type": "delegate", "id": "c1", "atMs": 950},
                      {"type": "heard", "text": "and open notepad", "startMs": 9000, "endMs": 9800}], 0)
        call.receive([{"type": "heard", "text": "what's the weather"}, {"type": "delegate", "id": "c1"}], 1)  # a retry
        await asyncio.sleep(0.2)
    commands, asked, _ = run_call(script)
    assert asked == ["what's the weather"]                        # only its own words, and only once
    assert [(c["kind"], c["delegationId"]) for c in commands] == [("thinking", "c1"), ("commentary", "c1")]
    assert commands[1]["content"] == "It is sunny."


def test_no_words_asks_again_and_a_hang_up_says_goodbye_then_ends(monkeypatch):
    monkeypatch.setattr(livecall, "DELEGATION_SETTLE_S", 0.01)
    monkeypatch.setattr(livecall, "GOODBYE_S", 0.05)

    async def script(call):
        call.receive([{"type": "delegate", "id": "c1", "atMs": 10}], 0)
        await asyncio.sleep(0.1)
        call.receive([{"type": "spoke", "startMs": 2000, "endMs": 4000}, {"type": "heard", "text": "hang up", "startMs": 2500,
                      "endMs": 3000}, {"type": "delegate", "id": "c2", "atMs": 3100}], 1)       # its own echo: not a hang-up
        await asyncio.sleep(0.1)
        call.receive([{"type": "heard", "text": "Okay, hang up now.", "startMs": 8000, "endMs": 8600},
                      {"type": "delegate", "id": "c3", "atMs": 8700}], 4)
        await asyncio.sleep(0.2)
    commands, asked, ended = run_call(script)
    said = [c["content"] for c in commands]
    assert said[0] == livecall.LIVE_COPY["notHeard"] and livecall.LIVE_COPY["goodbye"] in said
    assert asked == ["hang up"] and ended == [True]               # the echo went to the brain as words; the real one ended it


def test_long_work_gets_quiet_status_notes(monkeypatch):
    monkeypatch.setattr(livecall, "DELEGATION_SETTLE_S", 0.01)
    monkeypatch.setattr(livecall, "STATUS_EVERY_S", 0.5)

    async def script(call):
        call.receive([{"type": "heard", "text": "research laptops", "startMs": 1, "endMs": 2},
                      {"type": "delegate", "id": "c1", "atMs": 3}], 0)
        await asyncio.sleep(2.6)
    commands, _, _ = run_call(script, slow=2.2)
    kinds = [(c["kind"], c["content"][:11]) for c in commands]
    assert kinds[0] == ("thinking", "You are wor") and ("thinking", "Status note") in kinds and kinds[-1][0] == "commentary"


# ---------------------------------------------------------------- starting and ending, and the routes
@pytest.mark.parametrize("text, on", [("start a call", True), ("Spidey, start a live call", True), ("call me", True),
                                      ("end the call", False), ("hang up", False)])
def test_call_phrases(settings, text, on):
    assert route_all(text, settings) == [("live_call", {"on": on})]


@pytest.mark.parametrize("text", ["don't hang up", "call mom", "what's a live call"])
def test_not_call_phrases(settings, text):
    assert (route_all(text, settings) or [("", {})])[0][0] != "live_call"


@pytest.fixture
def client(settings, monkeypatch):
    ScriptedMic.script = []
    server.S.no_hotkey = True
    monkeypatch.setattr(server, "_open_call_window", lambda: None)
    monkeypatch.setattr(server, "_close_call_window", lambda after=0.0: None)
    server.build(settings, mic_factory=ScriptedMic, speaker_factory=SilentSpeaker, brain=FakeBrain(), stt=FakeSTT(),
                 tts=FakeTTS(), vad_factory=EnergyVAD)
    with TestClient(server.app) as c:
        yield c
    server.S.engine = None


def test_no_key_no_call(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/api/live/start").json()
    assert r["on"] is False and "Gemini key" in r["say"]
    assert client.post("/api/live/token").status_code == 409


def test_a_call_starts_relays_and_ends(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    minted = []

    async def fake_token(key, **kw):
        minted.append(key)
        return {"token": f"auth_tokens/t{len(minted)}", "model": "models/m", "ws_url": "wss://x"}
    monkeypatch.setattr(server, "live_token", fake_token)
    assert client.post("/api/live/start").json()["on"] is True
    assert client.get("/api/overlay").json()["live"] is True
    session = server.S.live.id
    assert client.post("/api/live/relay", json={"session": "nope"}).json() == {"commands": [{"type": "close"}], "closed": True}
    assert client.post("/api/live/relay", json={"session": session}).json()["closed"] is False
    assert client.get("/call").status_code == 200 and "Hang up" in client.get("/call").text
    first = client.post("/api/live/token").json()                    # minted at call start, so already there
    assert first["token"] == "auth_tokens/t1" and first["session"] == session and len(minted) == 1
    assert client.post("/api/live/token").json()["token"] == "auth_tokens/t2"   # a fresh session needs a fresh token
    client.post("/api/live/end")
    assert server.S.live is None and client.get("/api/overlay").json()["live"] is False


def test_a_stalled_token_request_is_tried_again():
    import httpx
    tries = []

    def handler(request):
        tries.append(1)
        if len(tries) == 1:
            raise httpx.ConnectTimeout("slow", request=request)
        return httpx.Response(200, json={"name": "auth_tokens/abc"})
    token = asyncio.run(livecall.live_token("k", httpx.AsyncClient(transport=httpx.MockTransport(handler)), stagger=0.01))
    assert token["token"] == "auth_tokens/abc" and len(tries) >= 2


def test_a_backup_token_request_wins_over_a_stalled_first_one():
    import httpx

    async def go():
        calls = []

        async def handler(request):
            calls.append(1)
            if len(calls) == 1:
                await asyncio.sleep(30)                       # the first connection stalls
            return httpx.Response(200, json={"name": f"auth_tokens/try{len(calls)}"})
        return await livecall.live_token("k", httpx.AsyncClient(transport=httpx.MockTransport(handler)), stagger=0.05), calls
    token, calls = asyncio.run(go())
    assert token["token"] == "auth_tokens/try2" and len(calls) == 2


def test_a_bad_key_fails_at_once_without_backups():
    import httpx
    tries = []

    def handler(request):
        tries.append(1)
        return httpx.Response(400, json={"error": "API key not valid"})
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(livecall.live_token("bad", httpx.AsyncClient(transport=httpx.MockTransport(handler)), stagger=0.05))
    assert len(tries) == 1


def test_a_second_delegation_with_no_new_words_gets_the_answer_again(monkeypatch):
    """Gemini sometimes takes the answer it was just given for a new question and delegates it: the voice is handed the
    answer again to say, not told to ask the user to repeat themselves."""
    monkeypatch.setattr(livecall, "DELEGATION_SETTLE_S", 0.01)

    async def script(call):
        call.receive([{"type": "heard", "text": "capital of japan", "startMs": 1, "endMs": 2},
                      {"type": "delegate", "id": "c1", "atMs": 3}], 0)
        await asyncio.sleep(0.15)
        call.receive([{"type": "delegate", "id": "c2", "atMs": 5000}], 2)           # nothing new was said
        await asyncio.sleep(0.15)
    commands, asked, _ = run_call(script, handle_reply="The capital of Japan is Tokyo.")
    said = [c["content"] for c in commands]
    assert asked == ["capital of japan"]
    assert said[-1].startswith(livecall.LIVE_COPY["sayResult"]) and "Tokyo" in said[-1] and livecall.LIVE_COPY["notHeard"] not in said


def test_a_remembered_thread_is_used_only_while_it_is_recent(tmp_path, monkeypatch):
    import json, time
    monkeypatch.setattr(server, "THREAD_FILE", tmp_path / "thread.json")
    server._save_thread("abc-123")
    assert server._load_thread() == "abc-123"
    (tmp_path / "thread.json").write_text(json.dumps({"thread": "abc-123", "at": time.time() - 3 * 3600}))
    assert server._load_thread() is None                       # idle for hours: MausBot would take far too long to wake it
    (tmp_path / "thread.json").write_text(json.dumps({"thread": "../../x", "at": time.time()}))
    assert server._load_thread() is None


def test_hold_call_keys_dashboard_and_kill_switch_act_separately(client, monkeypatch):
    """Hold-to-talk call: the talk key, Ctrl+Windows, the dashboard's mute and the kill switch each do their own thing,
    and a 'mute' always means nothing is listening (no open mic left streaming)."""
    from jarvis import livecall
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(livecall, "TALK_HOLD", True)

    async def fake_token(key, **kw):
        return {"token": "auth_tokens/t", "model": "models/m", "ws_url": "wss://x", "hold": kw.get("hold")}
    monkeypatch.setattr(server, "live_token", fake_token)
    assert client.post("/api/live/start").json()["on"] is True
    call = server.S.live
    assert call.hold and call.muted and not call.open
    run = lambda action: client.portal.call(server._call_mute, action)   # on the app's own event loop
    run("press")
    assert not call.muted and not call.open                      # Ctrl+Q down
    run("release")
    assert call.muted                                            # Ctrl+Q up
    run("mutetoggle")
    assert call.open                                             # Ctrl+Windows: continuous listening
    run("press"); run("release")
    assert call.open and call.muted                              # the talk key leaves continuous listening alone
    assert client.post("/api/live/mute", json={"action": "mute"}).json()["muted"] is True
    assert call.muted and not call.open                          # the dashboard's mute: nothing listens any more
    client.post("/api/live/mute", json={"action": "unmute"})
    assert call.open                                             # its unmute: continuous listening, never a stuck turn
    monkeypatch.setattr(livecall, "TALK_HOLD", False)            # the setting changing mid-call doesn't change this call
    run("mutetoggle")
    assert not call.open and call.hold
    run("silence")                                               # the kill switch ends the call
    assert server.S.live is None


def test_a_talk_key_whose_release_went_missing_is_let_go(monkeypatch):
    import asyncio, time as _t
    from jarvis import livecall
    monkeypatch.setattr(livecall, "TALK_HOLD", True)
    monkeypatch.setattr(livecall, "HOLD_MAX_S", 0.5)

    async def go():
        call = livecall.LiveCall(lambda t: asyncio.sleep(0, result=""), lambda: None)
        call.set_muted(False)
        await asyncio.sleep(1.8)                                 # the watchdog checks once a second
        assert call.muted and call.queue[-1] == {"type": "mute", "on": True}
        call.close()
    asyncio.run(go())


def test_the_token_carries_this_calls_hold_setting():
    from jarvis import livecall
    assert livecall.live_setup(hold=True)["realtimeInputConfig"]["automaticActivityDetection"] == {"disabled": True}
    assert livecall.live_setup(hold=False)["realtimeInputConfig"]["automaticActivityDetection"] == {"silenceDurationMs": 600, "prefixPaddingMs": 200}


def test_the_start_up_call_connects_shut_and_is_never_idle_hung_up(client, monkeypatch):
    from jarvis import config, livecall
    assert config.SHIPPED_DEFAULTS["call_autostart"] is True
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(livecall, "TALK_HOLD", False)                 # even an open-mic call starts with the mic shut

    async def fake_token(key, **kw):
        return {"token": "auth_tokens/t", "model": "models/m", "ws_url": "wss://x"}
    monkeypatch.setattr(server, "live_token", fake_token)
    client.portal.call(server._live_switch, True, True)
    call = server.S.live
    assert call.standby and call.muted
    token = client.post("/api/live/token").json()
    assert token["muted"] is True                                    # the page opens shut: no audio until a key
    monkeypatch.setattr(livecall, "IDLE_MINUTES", 0)
    client.portal.call(asyncio.sleep, 1.3)
    assert server.S.live is call                                     # idle, yet still connected
    server._live_end()


def test_work_asked_on_a_call_finishes_and_reports_after_hang_up():
    """Like a Dot call: hanging up doesn't drop a job; its answer arrives afterwards, outside the call."""
    import asyncio as _a
    from jarvis import livecall

    async def go():
        after, asked = [], []

        async def handle(text):
            asked.append(text)
            await _a.sleep(0.3)
            return "The report is ready."
        call = livecall.LiveCall(handle, lambda: None)
        call.on_after = after.append
        call._spawn(call._work("check the logs", "d1"))
        call._spawn(call._work("and the disk", "d2"))         # queued behind the first
        await _a.sleep(0.05)
        call.close()                                          # hung up mid-job
        await _a.sleep(0.9)
        return asked, after
    asked, after = _a.run(go())
    assert asked == ["check the logs", "and the disk"]        # the queued one still runs
    assert after == ["The report is ready.", "The report is ready."]


def test_the_call_is_the_default_keys_bring_it_back_and_the_wake_word_opens_the_mic(client, monkeypatch):
    from jarvis import livecall
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(livecall, "TALK_HOLD", True)
    server.S.call_paused = False

    async def fake_token(key, **kw):
        return {"token": "auth_tokens/t", "model": "models/m", "ws_url": "wss://x"}
    monkeypatch.setattr(server, "live_token", fake_token)
    assert server._call_wanted() and server._call_keys_active()            # keys act even with no call up
    # a key press with no call starts one (and the press lands on it)
    assert server.S.live is None
    client.portal.call(server._call_mute, "press")
    call = server.S.live
    assert call is not None and not call.muted
    client.portal.call(server._call_mute, "release")
    assert call.muted
    # wake word: off by default -> no gate; on -> gate follows the call's mic
    assert server._wake_gate() is None
    server.S.settings.update({"call_wake": True})
    assert server._wake_gate() is True                                     # shut and quiet: listening for the name
    call.voice_speaking = True
    assert server._wake_gate() is False                                    # the voice is talking: never its own echo
    call.voice_speaking = False
    server._on_wake("")                                                    # "Zoro" alone: mic opens, a short acknowledgement
    assert call.open and call.wake_opened and call.queue[-1]["kind"] == "instructions"
    assert server._wake_gate() is False                                    # open: the call owns the voice
    call.last_activity -= livecall.WAKE_IDLE_S + 1                         # quiet for a while: shut again by itself
    client.portal.call(asyncio.sleep, 1.3)
    assert not call.open and not call.wake_opened
    # a hang-up you asked for pauses the call: no restart until a key press
    client.post("/api/live/end")
    assert server.S.live is None and server.S.call_paused and not server._call_wanted()
    client.portal.call(server._call_mute, "mutetoggle")
    assert server.S.live is not None and not server.S.call_paused and server.S.live.open
    server.S.settings.update({"call_wake": False})
    server._live_end()
