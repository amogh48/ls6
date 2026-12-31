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
RAW = {name: tomllib.loads((LESSONS["LESSONS"] / f"{name}.toml").read_text(encoding="utf-8")) for name in ("four-stroke", "fires-next")}
INFO = LESSONS["explorer_info"](GLB)
SHUT = 0.0005  # inches a stored position can wander


def lesson(name):
    return next(x for x in PACKED["lessons"] if x["id"] == name)


def step(name, of="fires-next"):
    return next(s for s in lesson(of)["steps"] if s["id"] == name)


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


def test_the_lessons_come_in_order():
    assert [x["id"] for x in PACKED["lessons"]] == list(RAW)


# ------------------------------------------------- how a four-stroke works

UPRIGHT = np.array([1, 1, 0]) / np.sqrt(2)  # the way cylinder 1's bore runs


def four(name):
    return step(name, "four-stroke")


def test_the_engine_is_tipped_the_way_the_first_piston_travels(model):
    at = model.motion("piston", "1")[0]
    assert np.abs(at - np.outer(at @ UPRIGHT, UPRIGHT) - at[0] + (at[0] @ UPRIGHT) * UPRIGHT).max() < 1e-4  # it never leaves that line
    views = [s["view"] for s in lesson("four-stroke")["steps"][1:]] + [four("open")["layers"][-1]["view"], four("check")["ask"]["after"]["view"]]
    assert {tuple(v["up"]) for v in views} == {(1, 1, 0)} == {tuple(lesson("four-stroke")["column"]["along"])}


def test_the_piston_is_highest_and_lowest_where_it_says(model):
    up = height(model, "1")
    top, bottom = (p["at"] for p in four("up-and-down")["places"]["items"])
    assert [a for a in range(720) if up[a] > up.max() - 1e-5] == top and [a for a in range(720) if up[a] < up.min() + 1e-5] == bottom
    stroke = INFO["dims"]["crank.stroke"]["value"]
    assert up.max() - up.min() == pytest.approx(stroke, abs=0.001) and f"{stroke} in" in four("up-and-down")["places"]["then"]
    gone = (up.max() - up[90]) / (up.max() - up.min())
    assert f"{gone:.0%}" in four("up-and-down")["deeper"]


def test_one_turn_returns_the_piston_and_two_return_the_valves(model):
    repeat = four("repeat")
    at, turn = repeat["at"], repeat["turn"]
    assert turn["by"] * turn["times"] == 720 and [c["say"] for c in repeat["ask"]["choices"] if c.get("right")] == ["Two turns"]
    up = height(model, "1")
    assert 0.45 < (up.max() - up[at]) / (up.max() - up.min()) < 0.55 and up[at + 1] < up[at]  # halfway, going down
    assert up[at + 360] == pytest.approx(up[at], abs=1e-5)
    assert sealed(model, "1", at)
    assert lift(model, "intake", "1")[at + 360] > 0.4 and lift(model, "exhaust", "1")[at + 360] < SHUT  # only the blue one


def test_each_stroke_is_one_trip_with_the_right_valve_open(model):
    """In the order the lesson tells them, each starting where the last one ended."""
    up = height(model, "1")
    trips = {"intake": (360, -1, ["intake"]), "compression": (540, 1, []), "power": (0, -1, []), "exhaust": (180, 1, ["exhaust"])}
    for name, (start, way, valves) in trips.items():
        assert (np.diff(up[start : start + 181]) * way > 0).all(), name
        during = {"compression": 640, "power": 80}.get(name, start + 90)  # after the intake valve has shut, before the exhaust opens
        assert [v for v in ("intake", "exhaust") if lift(model, v, "1")[during] > SHUT] == valves, name
        s = four(name)
        assert s["at"] == (300 if name == "exhaust" else start)
        assert "turn" not in s or s["turn"]["by"] == 179  # all of it, but for the degree where the next one takes over
        phase = next(p["label"] for p in INFO["cycle"]["phases"] if p["from"] <= s["at"] < p["to"])
        assert phase.lower() == name
    # The two trips up, at one height: shut the first time, exhaust open the second.
    second, first = four("exhaust")["flip"]
    assert up[first] == pytest.approx(up[second], abs=1e-5) and sealed(model, "1", first)
    assert lift(model, "exhaust", "1")[second] > 0.4 and lift(model, "intake", "1")[second] < SHUT
    check = four("check")["at"]
    assert up[check + 1] > up[check] and sealed(model, "1", check)


def test_no_question_about_a_part_names_it():
    for s in lesson("four-stroke")["steps"]:
        for choice in s.get("ask", {}).get("choices", []):
            if "parts" in choice:
                assert choice["say"].split()[0].lower() not in f"{s['title']} {s['text']} {s['ask'].get('hint', '')}".lower(), s["id"]


def test_the_gas_fills_the_published_space_up_to_the_shut_valves(model):
    column, dims = lesson("four-stroke")["column"], INFO["dims"]
    assert all(dims[k]["confidence"] == "published" for k in ("block.bore", "crank.stroke", "head.compression_ratio"))
    values = next(c["values"] for c in INFO["channels"] if c["id"] == column["reads"])
    tall = [column["rest"] + column["most"] - v for v in (min(values), max(values))]
    assert tall[0] / tall[1] == pytest.approx(dims["head.compression_ratio"]["value"], abs=0.01)
    assert tall[0] - tall[1] == pytest.approx(dims["crank.stroke"]["value"], abs=0.001)
    assert column["wide"] == dims["block.bore"]["value"]
    # Its top is flat and the valves lean, so when they are shut only their lower edges reach into it.
    crown = (model.placed("piston", 0, model.points("piston")) @ UPRIGHT).max()
    for valve in ("valve_intake", "valve_exhaust"):
        lowest = (model.placed(valve, 0, model.points(valve)) @ UPRIGHT).min()
        assert crown < lowest < crown + column["rest"] < lowest + 0.25, valve
    assert "illustration" in column["label"].lower() and "not a simulation" in column["note"]


def test_the_valves_move_where_the_last_step_stops(model):
    """Counted from the first whole degree whose readout, to a thousandth of an inch, is not zero."""
    stops = {p["say"]: p["at"] for p in four("early-and-late")["places"]["items"]}
    for valve in ("intake", "exhaust"):
        shown = np.round(lift(model, valve, "1")[:720], 3) > 0
        opens = [a for a in range(720) if shown[a] and not shown[a - 1]]
        shuts = [a for a in range(720) if not shown[a] and shown[a - 1]]
        for found, said in (opens, stops[f"{valve.title()} opens"]), (shuts, stops[f"{valve.title()} shuts"]):
            assert len(found) == 1 and abs(found[0] - said[0]) <= 1, (valve, found, said)  # a stored position can be a hair off
    both = range(stops["Intake opens"][0] + 1, stops["Exhaust shuts"][0] - 1)
    assert not any(sealed(model, "1", a) for a in both) and all(lift(model, v, "1")[360] > 0.02 for v in ("intake", "exhaust"))


def test_the_cam_has_no_overlap_where_builders_measure_it():
    """What "Go deeper" says, from the published durations at 0.050 in of lifter rise and the published lobe separation."""
    duration = [INFO["dims"][f"cam.{v}_duration_050"] for v in ("intake", "exhaust")]
    lsa = INFO["dims"]["cam.lsa"]
    assert {d["confidence"] for d in (*duration, lsa)} == {"published"}
    assert sum(d["value"] for d in duration) / 2 - 2 * lsa["value"] == -24
    assert "no overlap" in four("early-and-late")["deeper"]


def test_numbers_in_the_first_lesson_are_published_ones():
    said = set(re.findall(r"\d+\.\d+", " ".join(v for s in lesson("four-stroke")["steps"] for v in strings({k: s[k] for k in s if k not in ("view", "source")}))))
    assert said == {str(INFO["dims"][k]["value"]) for k in ("crank.stroke", "head.compression_ratio")}


def strings(value):
    if isinstance(value, dict | list):
        return [s for v in (value.values() if isinstance(value, dict) else value) for s in strings(v)]
    return [value] if isinstance(value, str) else []


# -------------------------------------------------------- which one fires next

def test_the_two_pistons_always_move_together(model):
    one, six = height(model, "1"), height(model, "6")
    assert np.abs(one - six).max() < 1e-5
    for name in ("together", "predict", "watch", "turn", "two-tops"):
        at = step(name)["at"]
        assert one[at + 1] - one[at] > 0.01, f"{name} says they are rising"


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


def test_the_crank_comes_back_after_one_turn_and_the_cam_is_opposite(model):
    memory = step("memory")
    before, after = memory["at"], memory["at"] + memory["turn"]["by"]
    assert memory["flip"] == [before, after] and memory["turn"]["by"] == 360

    def points(part, at):
        turned = model.placed(part, at, np.array([[0.0, 1.0, 0.0]])) - model.placed(part, at, np.zeros((1, 3)))
        return turned[0]

    for part, comes_back in {"crank": 1, "crank_sprocket": 1, "cam": -1, "cam_sprocket": -1}.items():
        assert points(part, before) @ points(part, after) == pytest.approx(comes_back, abs=1e-4), part
    # And each valve is somewhere else in its own cycle, which is what the cam remembers.
    assert sealed(model, "6", before) and not sealed(model, "6", after)


def test_the_eight_reach_the_top_with_their_valves_shut_in_the_published_order(model):
    published = INFO["dims"]["layout.firing_order"]["value"].split("-")
    fires = {}
    for cylinder in published:
        up = height(model, cylinder)
        [top] = [at for at in range(720) if up[at] > up.max() - 1e-5 and sealed(model, cylinder, at)]
        fires[top] = cylinder
    assert [fires[at] for at in range(0, 720, 90)] == published
    assert [s["facts"] for s in RAW["fires-next"]["step"] if s["id"] == "all-eight"] == [[{"order": published, "every": 90}]]
    assert step("all-eight")["at"] == 660  # so the first press lands on the first of them


def test_each_column_is_a_pair_that_moves_together(model):
    published = INFO["dims"]["layout.firing_order"]["value"].split("-")
    pairs = list(zip(published[:4], published[4:]))
    assert pairs == [("1", "6"), ("8", "5"), ("7", "4"), ("2", "3")]
    for one, other in pairs:
        assert np.abs(height(model, one) - height(model, other)).max() < 1e-5
        others = [c for c in published if c not in (one, other)]
        assert min(np.abs(height(model, one) - height(model, c)).max() for c in others) > 1  # and nobody else does
    # The older order in "Go deeper" really is the same four columns with two of them flipped.
    older = step("pattern")["deeper"].split("fire ")[1].split(".")[0].split("-")
    assert {frozenset(p) for p in zip(older[:4], older[4:])} == {frozenset(p) for p in pairs}
    assert [p for p in zip(older[:4], older[4:]) if p not in pairs] == [("4", "7"), ("3", "2")]


def test_numbers_in_the_words_come_from_the_parts(model):
    said = [float(n) for n in re.findall(r"(\d+\.\d+) in", step("two-tops")["deeper"])]
    assert said == pytest.approx([lift(model, "intake", "1")[360], lift(model, "exhaust", "1")[360]], abs=0.001)
    # Nothing else in the lesson quotes one.
    everything = json.dumps([{k: v for k, v in s.items() if k != "deeper"} for s in lesson("fires-next")["steps"]])
    shapes = r'"(seconds|from|to|wide|lens)":\s*(\[[^]]*\]|[\d.]+)'  # how it is shown, not what it says
    assert not re.search(r"\d\.\d", re.sub(shapes, "", everything))


# ------------------------------------------------------------- what is refused

def checked(change, name="fires-next"):
    given = copy.deepcopy(RAW[name])
    change({s["id"]: s for s in given["step"]}, given)
    return LESSONS["Checker"](INFO).lesson(given, name)


@pytest.mark.parametrize("name", RAW)
def test_the_lesson_itself_passes(name):
    assert checked(lambda steps, lesson: None, name) == lesson(name)


@pytest.mark.parametrize("problem, change", [
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"next": "1", "at": 300})),
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"phase": "Power", "set": "1", "at": 300})),
    ("disagrees", lambda s, _: s["predict"]["facts"].append({"shut": "exhaust_lift", "set": "1", "at": 300})),
    ("disagrees", lambda s, _: s["together"]["facts"].append({"same": "piston_from_deck", "sets": ["1", "8"]})),
    ("unknown fact", lambda s, _: s["predict"]["facts"].append({"louder": "6", "at": 300})),
    ("no part called", lambda s, _: s["predict"]["parts"].append("turbo")),
    ("does not show", lambda s, _: s["together"]["lit"].append("cam")),
    ("does not show", lambda s, _: s["memory"]["marks"][0].update(part="balancer")),
    ("does not show", lambda s, _: s["pattern"].update(names="cam")),
    ("disagrees", lambda s, _: s["memory"]["facts"].append({"moves": "cam_angle", "from": 300, "to": 660, "by": 360})),
    ("disagrees", lambda s, _: s["all-eight"]["facts"].append({"order": list("18436572"), "every": 90})),
    ("disagrees", lambda s, _: s["pattern"]["facts"].append({"same": "piston_from_deck", "sets": ["1", "2"]})),
    ("no `beside`", lambda s, _: s["turn"].pop("beside")),
    ("nothing to show", lambda s, _: s["predict"].update(sets=["6"], labels=[])),
    ("needs `views`", lambda _, lesson: lesson.pop("views")),
    ("not a whole angle", lambda s, _: s["predict"]["beside"].update(room=[0, 720])),
    ("a mark needs", lambda s, _: s["memory"]["marks"][0].pop("face")),
    ("shares of its part", lambda s, _: s["memory"]["marks"][0].update(to=1.4)),
    ("every cylinder", lambda s, _: s["all-eight"].update(sets=["1", "6"])),
    ("`next` needs", lambda s, _: s["all-eight"]["next"].pop("then")),
    ("no chart", lambda s, _: s["pattern"].update(chart="pie")),
    ("https address", lambda s, _: s["pattern"]["source"].update(url="http://example.com")),
    ("no cylinder", lambda s, _: s["predict"].update(sets=["1", "9"])),
    ("no readout", lambda s, _: s["predict"]["compare"].append("boost")),
    ("no readout", lambda s, _: s["two-tops"].update(deeper="Lift is {boost 1@360}.")),
    ("nothing to label", lambda s, _: s["predict"]["labels"].append({"part": "piston", "set": "4"})),
    ("three labels", lambda s, _: s["predict"]["labels"].extend([{"part": "piston", "set": "1"}] * 2)),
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


@pytest.mark.parametrize("problem, change", [
    ("disagrees", lambda s, _: s["early-and-late"]["facts"].append({"opens": "intake_lift", "set": "1", "at": 360})),
    ("disagrees", lambda s, _: s["early-and-late"]["facts"].append({"shuts": "intake_lift", "set": "1", "at": 329})),
    ("disagrees", lambda s, _: s["up-and-down"]["facts"].append({"gone": "piston_from_deck", "set": "1", "at": 90, "percent": 50})),
    ("disagrees", lambda s, _: s["check"]["facts"].append({"falling": "piston_from_deck", "sets": ["1"], "at": 660})),
    ("is an estimate", lambda s, _: s["compression"].update(deeper="It starts at {cam.intake_centerline}.")),
    ("no dimension", lambda s, _: s["compression"].update(deeper="Turbo pressure is {turbo.boost}.")),
    ("is an estimate", lambda _, lesson: lesson["column"].update(wide="cam.intake_centerline")),
    ("doesn't move by", lambda _, lesson: lesson["column"].update(travel="block.bore")),
    ("`column` needs", lambda _, lesson: lesson["column"].pop("note")),
    ("no `column` to draw", lambda _, lesson: lesson.pop("column")),
    ("needs a `set`", lambda s, _: s["power"]["labels"][0].pop("set")),
    ("left or right", lambda s, _: s["power"]["labels"][0].update(side="top")),
    ("up is a direction", lambda s, _: s["power"]["view"].update(up=[0, 0, 0])),
    ("does not show", lambda s, _: s["open"]["layers"][2].update(lit=["cam"])),
    ("a layer needs", lambda s, _: s["open"]["layers"][0].pop("then")),
    ("does not show", lambda s, _: s["intake"]["ask"]["choices"][0].update(parts=["rocker_intake"])),
    ("needs `found`", lambda s, _: s["repeat"]["ask"].pop("found")),
    ("a `then` for each", lambda s, _: s["repeat"]["turn"]["then"].pop()),
    ("`places` needs", lambda s, _: s["up-and-down"]["places"].pop("say")),
    ("a place needs", lambda s, _: s["up-and-down"]["places"]["items"][0].pop("say")),
    ("there to be found", lambda s, _: s["up-and-down"].update(at=180)),
    ("https address", lambda s, _: s["power"]["source"][1].update(url="http://example.com")),
])
def test_a_wrong_first_lesson_is_refused(problem, change):
    with pytest.raises(ValueError, match=problem):
        checked(change, "four-stroke")


def test_the_file_has_a_size_limit(monkeypatch):
    size = LESSONS["OUT"].stat().st_size
    assert size <= LESSONS["SIZE_LIMIT"] == 120_000
    monkeypatch.setitem(LESSONS["pack"].__globals__, "SIZE_LIMIT", size - 1)
    with pytest.raises(ValueError, match="over the"):
        LESSONS["pack"](INFO)
