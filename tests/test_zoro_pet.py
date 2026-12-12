"""Zoro's atlas and event-driven desktop actions."""
import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageChops

from scripts.bot_overlay import Bot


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


def test_free_walk_goes_out_and_back_without_random_action():
    bot = Bot.__new__(Bot)
    bot.s = 1
    bot.home = (100, 100)
    bot.x, bot.y = bot.home
    bot.perch = None
    bot.wander_side = 1
    bot._clamp = lambda x, y: (round(x), round(y))
    trips = []
    bot.travel = lambda x, y, style: trips.append((x, y, style))
    bot._wander(45)
    assert trips == [(180, 100, "walk")]
    bot.x, bot.y = trips[0][:2]
    bot._wander(90)
    assert trips[-1] == (100, 100, "walk")
