"""The lessons say what the exported engine does. Measured from the moving parts, not the readouts."""

import copy
import json
import re
import runpy
import tomllib

import numpy as np
import pytest
from conftest import GLB, ROOT

LESSONS = runpy.run_path(str(ROOT / "scripts" / "lessons.py"))
PACKED = json.loads(LESSONS["OUT"].read_text(encoding="utf-8"))
RAW = tomllib.loads((LESSONS["LESSONS"] / "fires-next.toml").read_text(encoding="utf-8"))
INFO = LESSONS["explorer_info"](GLB)
SHUT = 0.0005  # inches a stored position can wander


def step(name):
    return next(s for s in PACKED["lessons"][0]["steps"] if s["id"] == name)


def height(model, cylinder):
    """Of the piston pin above the crank, at every degree."""
    return np.hypot(*model.motion("piston", cylinder)[0][:, :2].T)


def lift(model, valve, cylinder):
    """How far a valve is from where it spends most of its time, at every degree."""
    at = model.motion(f"valve_{valve}", cylinder)[0]
    return np.linalg.norm(at - np.median(at, axis=0), axis=1)


def sealed(model, cylinder, at):
    return all(lift(model, v, cylinder)[at] < SHUT for v in ("intake", "exhaust"))


# ------------------------------------------------------------------- the file

def test_packed_file_is_current():
    assert LESSONS["pack"](INFO) == LESSONS["OUT"].read_text(encoding="utf-8"), "run `uv run scripts/lessons.py`"
    assert PACKED["sourceHash"] == INFO["sourceHash"]


def test_the_viewer_is_told_where_the_lessons_are():
    index = json.loads((GLB.parent / "index.json").read_text(encoding="utf-8"))
    assert [m["lessons"] for m in index["models"] if m["id"] == index["default"]] == [LESSONS["OUT"].name]


# -------------------------------------------------------- which one fires next

def test_the_two_pistons_always_move_together(model):
    one, six = height(model, "1"), height(model, "6")
    assert np.abs(one - six).max() < 1e-5
    for s in PACKED["lessons"][0]["steps"]:
        assert one[s["at"] + 1] - one[s["at"]] > 0.01, f"{s['id']} says they are rising"


def test_the_right_answer_is_the_sealed_cylinder(model):
    predict = step("predict")
    [right] = [c["say"] for c in predict["ask"]["choices"] if c.get("right")]
    assert right == "Cylinder 6"
    assert sealed(model, "6", predict["at"]) and not sealed(model, "1", predict["at"])
    assert lift(model, "exhaust", "1")[predict["at"]] > 0.4 and lift(model, "intake", "1")[predict["at"]] < SHUT


def test_it_fires_where_the_turn_stops(model):
    """At the very top, with its valves shut, while the other piston is there with its valves open."""
    watch = step("watch")
    end = watch["at"] + watch["turn"]["by"]
    assert end == step("predict")["ask"]["settles"]
    for cylinder in "16":
        assert height(model, cylinder)[end] == pytest.approx(height(model, cylinder).max(), abs=1e-5)
    assert sealed(model, "6", end) and not sealed(model, "1", end)
    assert {s["id"]: s["shift"] for s in INFO["sets"]["items"]}["6"] == end


def test_one_turn_swaps_the_two_cylinders(model):
    turn = step("turn")
    before, after = turn["at"], turn["at"] + turn["turn"]["by"]
    assert turn["turn"]["by"] == 360 and step("two-tops")["flip"] == [before, after]
    assert height(model, "1")[after] == pytest.approx(height(model, "1")[before], abs=1e-5)
    for valve in ("intake", "exhaust"):
        assert lift(model, valve, "1")[after] == pytest.approx(lift(model, valve, "6")[before], abs=SHUT)
        assert lift(model, valve, "6")[after] == pytest.approx(lift(model, valve, "1")[before], abs=SHUT)


def test_numbers_in_the_words_come_from_the_parts(model):
    said = [float(n) for n in re.findall(r"(\d+\.\d+) in", step("two-tops")["deeper"])]
    assert said == pytest.approx([lift(model, "intake", "1")[360], lift(model, "exhaust", "1")[360]], abs=0.001)
    # Nothing else in the lesson quotes one.
    everything = json.dumps([{k: v for k, v in s.items() if k != "deeper"} for s in PACKED["lessons"][0]["steps"]])
    assert not re.search(r"\d\.\d", re.sub(r'"seconds":\s*[\d.]+', "", everything))


# ------------------------------------------------------------- what is refused

def checked(change):
    lesson = copy.deepcopy(RAW)
    change({s["id"]: s for s in lesson["step"]}, lesson)
    return LESSONS["Checker"](INFO).lesson(lesson, "fires-next")


def test_the_lesson_itself_passes():
    assert checked(lambda steps, lesson: None) == PACKED["lessons"][0]


@pytest.mark.parametrize("problem, change", [
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"next": "1", "at": 300})),
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"phase": "Power", "set": "1", "at": 300})),
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"shut": "exhaust_lift", "set": "1", "at": 300})),
    ("disagrees", lambda s, _: s["together"]["facts"].append({"same": "piston_from_deck", "sets": ["1", "8"]})),
    ("unknown fact", lambda s, _: s["predict"]["facts"].append({"louder": "6", "at": 300})),
    ("no part called", lambda s, _: s["predict"]["parts"].append("turbo")),
    ("does not show", lambda s, _: s["together"]["lit"].append("cam")),
    ("no cylinder", lambda s, _: s["predict"].update(sets=["1", "9"])),
    ("no readout", lambda s, _: s["predict"]["compare"].append("boost")),
    ("no readout", lambda s, _: s["two-tops"].update(deeper="Lift is {boost 1@360}.")),
    ("nothing to label", lambda s, _: s["predict"]["labels"].append({"part": "piston", "set": "4"})),
    ("three labels", lambda s, _: s["predict"]["labels"].extend([{"part": "piston"}] * 2)),
    ("not a whole angle", lambda s, _: s["watch"].update(at=720)),  # which is 0 again
    ("type a number", lambda s, _: s["predict"].update(text="It is open 0.414 in.")),
    ("over 60", lambda s, _: s["predict"].update(text="word " * 61)),
    ("exactly one right", lambda s, _: s["predict"]["ask"]["choices"][0].update(right=True)),
    ("what settles it", lambda s, _: s["predict"]["ask"].pop("found")),
    ("turns forward", lambda s, _: s["turn"]["turn"].update(by=-360)),
    ("unknown", lambda s, _: s["predict"].update(camera="left")),
    ("missing", lambda s, _: s["predict"].pop("view")),
    ("share an id", lambda s, _: s["watch"].update(id="turn")),
    ("id should be", lambda _, lesson: lesson.update(id="other")),
])
def test_a_wrong_lesson_is_refused(problem, change):
    with pytest.raises(ValueError, match=problem):
        checked(change)


def test_the_file_has_a_size_limit(monkeypatch):
    size = LESSONS["OUT"].stat().st_size
    assert size <= LESSONS["SIZE_LIMIT"] == 120_000
    monkeypatch.setitem(LESSONS["pack"].__globals__, "SIZE_LIMIT", size - 1)
    with pytest.raises(ValueError, match="over the"):
        LESSONS["pack"](INFO)
