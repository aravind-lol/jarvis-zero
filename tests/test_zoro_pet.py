"""Zoro's atlas and event-driven desktop actions."""
import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageChops

from scripts.bot_overlay import Bot, PetFrames, voice_frame


ROOT = Path(__file__).resolve().parents[1]


def test_action_atlas_has_isolated_poses_and_valid_timings():
    index = json.loads((ROOT / "assets/pet/frames/index.json").read_text(encoding="utf-8"))
    with Image.open(ROOT / "assets/pet/frames" / index["atlas"]) as atlas:
        width, height = index["clip"][2:]
        assert atlas.size == (width * 10, height * 11)
        assert len(index["poses"]) == 103
        for pose in index["poses"].values():
            x, y = pose["column"] * width, pose["row"] * height
            frame = atlas.crop((x, y, x + width, y + height))
            box = frame.getbbox()
            assert box and 0 < box[0] < box[2] < width and 0 < box[1] < box[3] < height
            assert sum(a > 128 for a in frame.getchannel("A").getdata()) > 8000
        for name, action in index["strips"].items():
            assert action["frames"] == len(action["poses"]) and action["fps"] > 0, name
            assert all(str(n) in index["poses"] for n in action["poses"]), name
        assert {n for action in index["strips"].values() for n in action["poses"]} == set(range(1, 104))
        assert index["strips"]["talk"]["poses"] == [101, 102, 103, 102]
        assert index["strips"]["headset"]["poses"] == [101, 102, 103, 102]
        speech = [atlas.crop((i * width, 10 * height, (i + 1) * width, 11 * height))
                  for i in range(3)]
        assert len({frame.getbbox() for frame in speech}) == 1
        for frame in (speech[0], speech[2]):
            difference = ImageChops.difference(speech[1], frame).getbbox()
            assert difference and 75 <= difference[0] < difference[2] <= 105
            assert 70 <= difference[1] < difference[3] <= 95


def test_task_state_preempts_gesture():
    bot = Bot.__new__(Bot)
    bot.t0 = 0
    bot.drag = bot.fling = None
    bot.sleepy = False
    bot.action = {"name": "sword", "start": 0}
    bot.status = SimpleNamespace(live=False)
    assert bot._pet_strip("listening", "", 1)[0] == "listen"
    assert bot._pet_strip("thinking", "", 1)[0] == "think"
    assert bot._pet_strip("speaking", "", 1)[0] == "talk"
    assert bot._pet_strip("alert", "", 1)[0] == "cheer"
    bot.status = SimpleNamespace(live=False, task={"on": True})
    assert bot._pet_strip("thinking", "", 1)[0] == "computer"
    bot.status = SimpleNamespace(live=False, research={"on": True})
    assert bot._pet_strip("thinking", "", 1)[0] == "read"


def test_sleep_can_be_interrupted_and_speech_owns_the_pose(monkeypatch):
    bot = Bot.__new__(Bot)
    bot.t0, bot.s = 0, 1
    bot.drag = bot.fling = bot.sleepy = False
    bot.status = SimpleNamespace(live=True)
    bot.hovered, bot.hover_since = True, 1
    monkeypatch.setattr("scripts.bot_overlay.time.monotonic", lambda: 35)
    bot.action = {"name": "yawn", "doze": True, "start": 0, "dur": 2}
    bot.poke()
    assert bot.action is None and not bot.sleepy
    assert bot._pet_strip("idle", "happy", 1)[0] == "look_up"
    bot.hovered = False
    bot.action = {"name": "yawn", "doze": True, "start": 0, "dur": 2}
    bot._performance(2)
    assert bot._pet_strip("idle", "", 1)[0] == "deep_sleep"
    assert bot._pet_strip("speaking", "", 1)[0] == "headset"


def test_exploration_turns_at_edge_rests_and_returns_home():
    bot = Bot.__new__(Bot)
    bot.s, bot.w, bot.h, bot.cx = 1, 80, 110, 40
    bot.home = (600, 700)
    bot.x, bot.y = 995, 700
    bot.ptr, bot.perch, bot.exertion = (200, 500), None, 2
    bot._bounds = lambda: (0, 0, 1000, 700)
    bot._try_perch = lambda t: False
    trips = []
    bot.pet = PetFrames(0.5)
    bot.surveyed = False
    bot.action = None
    bot.travel = lambda x, y, style, then=None: trips.append((x, y, style))
    bot.react = lambda name, dur, autonomous: trips.append(name)
    bot._explore(2, 1)
    assert trips.pop() == "survey"
    bot._explore(20, 1)
    assert trips == [(765, 700, "walk")]
    bot._explore(40, 2)
    assert trips[-1] == "tea_break"
    bot._explore(80, 40)
    assert trips[-1] == (600, 700, "leap")


def test_voice_frames_keep_body_fixed():
    pet = PetFrames(1)
    for name in ("talk", "listen"):
        frames = [voice_frame(pet.frames(name), name == "listen", i) for i in range(10)]
        assert len({f.tobytes() for f in frames}) == 10
        assert len({f.crop((0, 96, 176, 222)).tobytes() for f in frames}) == 1


def test_drop_reaches_floor_and_stops(monkeypatch):
    bot = Bot.__new__(Bot)
    bot.x, bot.y, bot.s = 90, 20, 1
    bot._bounds = lambda: (0, 0, 100, 500)
    positions = []
    bot._goto = lambda x, y: positions.append((x, y))
    bot._set_home = lambda: None
    bot.react = lambda name: None
    clock = iter(i / 60 for i in range(200))
    monkeypatch.setattr("scripts.bot_overlay.time.monotonic", lambda: next(clock))
    bot._fall(700, -300)
    for _ in range(180):
        if not bot.fling:
            break
        bot._fling_step()
    assert bot.fling is None and positions[-1][1] == 500
    assert all(0 <= x <= 100 and 0 <= y <= 500 for x, y in positions)
