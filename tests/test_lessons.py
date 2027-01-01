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
RAW = {name: tomllib.loads((LESSONS["LESSONS"] / f"{name}.toml").read_text(encoding="utf-8")) for name in ("four-stroke", "fires-next", "camshaft", "oil-pump")}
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


# ------------------------------------------------- how the camshaft opens a valve

CENTER = np.array([0, INFO["dims"]["cam.cam_to_crank"]["value"], 0])  # the camshaft turns about this line


def cam(name):
    return step(name, "camshaft")


def rise(model, part="lifter_intake", cylinder="1"):
    """How far a part is from where it rests, at every degree. Lifters and pushrods rest at 0."""
    at = model.motion(part, cylinder)[0]
    return np.linalg.norm(at - at[0], axis=1)


def test_the_readouts_are_what_the_lifter_and_valves_do(model):
    """At every degree, for the values the lesson shows and the curves it draws."""
    values = {c["id"]: np.array(c["values"]) for c in INFO["channels"]}
    for channel, moves in {"intake_rise": rise(model), "intake_lift": lift(model, "intake", "1"), "exhaust_lift": lift(model, "exhaust", "1")}.items():
        assert len(moves) == len(values[channel]) == 721
        assert np.abs(moves - values[channel]).max() < 2e-4, channel  # an inch in five thousand


def test_the_valve_goes_as_much_further_as_the_published_ratio_says(model):
    s = cam("rocker")
    end = s["at"] + s["turn"]["by"]
    up, down = rise(model), lift(model, "intake", "1")
    assert down[s["at"]] < SHUT and end == 480
    assert up.argmax() == down.argmax() == end
    ratio = INFO["dims"]["rocker.ratio"]
    assert ratio["confidence"] == "published" and down[end] / up[end] == pytest.approx(ratio["value"], abs=0.005)
    assert f"{up[end]:.3f} in" in s["text"]
    for said in [c["reply"] for c in s["ask"]["choices"]] + [s["ask"]["found"]]:
        assert f"{down[end]:.3f} in" in said and f"{ratio['value']} times" in said
    assert [c["say"] for c in s["ask"]["choices"] if c.get("right")] == ["Further than that"]
    # The end over the valve is the further one from the pivot, and the pushed end is on the left.
    pivot, across = model.motion("rocker_intake", "1")[0][0], np.array([1, -1, 0]) / np.sqrt(2)
    valve_end = (model.placed("valve_intake", 0, model.points("valve_intake")) - pivot) @ across
    pushed_end = (model.placed("pushrod_intake", 0, model.points("pushrod_intake")) - pivot) @ across
    assert pushed_end.min() < 0 < valve_end.max()


def test_each_link_moves_only_when_the_one_before_it_does(model):
    """The trail the lesson follows, from the lobe to the valve."""
    chain = [rise(model, "lifter_intake"), rise(model, "pushrod_intake"), lift(model, "intake", "1")]
    moving = [m > 0.002 for m in chain]
    for a, b in zip(moving, moving[1:]):
        assert (a ^ b).sum() <= 6  # degrees of the cycle where one shows and the other doesn't yet
    turned = model.motion("rocker_intake", "1")[1]
    tipped = 2 * np.arccos(np.clip(np.abs(turned @ turned[0]), 0, 1))
    assert tipped.argmax() == pytest.approx(480, abs=1) and tipped[:300].max() < 1e-3


def test_the_slice_is_the_one_lobe_under_that_lifter(model):
    cut = cam("lobe")["slice"]
    assert cut["wide"] == INFO["dims"]["cam.lobe_width"]["value"] and cut["along"] == [0, 0, 1]
    middle, half = model.motion("lifter_intake", "1")[0][0][2], cut["wide"] / 2
    points = model.placed("cam", 480, model.points("cam")) - CENTER
    away = np.abs(points[:, 2] - middle)
    # Every other lifter rides somewhere else along the shaft.
    for valve in ("intake", "exhaust"):
        for cylinder in "12345678":
            if (valve, cylinder) != ("intake", "1"):
                assert abs(model.motion(f"lifter_{valve}", cylinder)[0][0][2] - middle) > cut["wide"], (valve, cylinder)
    lobe = points[np.isclose(away, half, atol=0.003)]  # its two flat faces are where the cuts go
    assert len(lobe) > 500 and not ((away > half + 0.003) & (away < half * 1.02)).any()
    reach = np.hypot(lobe[:, 0], lobe[:, 1])
    tip = lobe[reach.argmax()]
    to_lifter = (model.motion("lifter_intake", "1")[0][480] - CENTER) * (1, 1, 0)
    lean = np.degrees(np.arccos((tip * (1, 1, 0)) @ to_lifter / np.linalg.norm(tip[:2]) / np.linalg.norm(to_lifter)))
    assert lean < 3  # wide open, the tip of the lobe points at the lifter
    assert reach.max() - np.sort(reach[reach > 0.7])[0] == pytest.approx(rise(model)[480], abs=0.01)  # and stands out by what it lifts


def test_the_valve_opens_peaks_and_shuts_where_the_lobe_step_says(model):
    said = {p["say"]: p["at"] for p in cam("lobe")["places"]["items"]}
    opened = lift(model, "intake", "1")[:720]
    moving = np.flatnonzero(np.round(opened, 3) > 0)
    assert np.abs(moving[[0, -1]] + [0, 1] - [said["Starts to open"][0], said["Shut again"][0]]).max() <= 1  # a stored position can be a hair off
    assert (np.diff(moving) == 1).all() and [opened.argmax()] == said["Wide open"]
    shut = cam("shut")
    assert shut["at"] == 480 and shut["at"] + shut["turn"]["by"] == said["Shut again"][0]


def test_half_a_turn_is_the_camshafts_and_two_turns_open_each_valve_once(model):
    drive = cam("drive")
    assert drive["at"] == 0 and drive["turn"]["by"] * drive["turn"]["times"] == 720
    assert [c["say"] for c in drive["ask"]["choices"] if c.get("right")] == ["Half a turn"]
    way = lambda part, at: (model.placed(part, at, np.array([[0.0, 1, 0]])) - model.placed(part, at, np.zeros((1, 3))))[0]  # noqa: E731
    for part, once in {"crank": 1, "crank_sprocket": 1, "cam": -1, "cam_sprocket": -1}.items():
        assert way(part, 0) @ way(part, 360) == pytest.approx(once, abs=1e-4), part
        assert way(part, 0) @ way(part, 720) == pytest.approx(1, abs=1e-4), part
    teeth = [INFO["dims"][f"chain.{s}_teeth"]["value"] for s in ("crank", "cam")]
    assert teeth[1] == 2 * teeth[0] and "{} and {} teeth".format(*teeth) in drive["deeper"]
    for cylinder in "12345678":
        for valve in ("intake", "exhaust"):
            opened = lift(model, valve, cylinder)[:720] > 0.01
            assert (opened & ~np.roll(opened, 1)).sum() == 1, (valve, cylinder)


def test_opening_the_valve_squeezes_the_spring(model):
    squeezed = model.tracks[model.pieces("spring_intake")[0][0], "weights"].reshape(721, -1)[:, 0]
    assert np.abs(squeezed / squeezed.max() - lift(model, "intake", "1") / lift(model, "intake", "1").max()).max() < 0.02
    [right] = [c for c in cam("shut")["ask"]["choices"] if c.get("right")]
    assert right["parts"] == ["spring_intake", "retainer_intake"]


def test_the_two_lobes_peak_where_it_says_and_the_published_angle_apart(model):
    s = cam("two-lobes")
    peaks = {p["say"].split()[0].lower(): p for p in s["places"]["items"]}
    for valve, place in peaks.items():
        assert [lift(model, valve, "1")[:720].argmax()] == place["at"] and place["then"].startswith(f"{place['at'][0]}°")
    lsa = INFO["dims"]["cam.lsa"]
    assert lsa["confidence"] == "published" and peaks["intake"]["at"][0] - peaks["exhaust"]["at"][0] == 2 * lsa["value"]
    assert f"{lsa['value']}°" in s["deeper"]
    assert lift(model, "intake", "1")[245] < SHUT  # as its reply says


def test_running_it_forward_lights_one_more_link_each_time():
    s = cam("forward")
    lit = [set(s["lit"])] + [set(layer["lit"]) for layer in s["layers"]]
    assert all(a < b for a, b in zip(lit, lit[1:]))
    added = [b - a for a, b in zip(lit, lit[1:])]
    order = ["chain", "cam", "lifter_intake", "pushrod_intake", "rocker_intake", "valve_intake"]
    assert [next(i for i, new in enumerate(added) if part in new) for part in order] == list(range(6))
    assert len(s["layers"][-1]["sets"]) * 2 == 16 and {"valve_intake", "valve_exhaust"} <= set(s["layers"][-1]["parts"])


def test_numbers_in_the_camshaft_lesson_are_published_or_read_from_the_model():
    words = " ".join(v for s in lesson("camshaft")["steps"] for v in strings({k: s[k] for k in s if k not in ("view", "source")}))
    dims, values = INFO["dims"], {c["id"]: c["values"] for c in INFO["channels"]}
    published = ("rocker.ratio", "pushrod.length", "cam.intake_valve_lift", "cam.exhaust_valve_lift", "cam.lsa")
    assert {dims[k]["confidence"] for k in published} == {"published"}
    assert set(re.findall(r"\d+\.\d+", words)) == {f"{dims[k]['value']:g}" for k in published} | {f"{values[c][480]:.3f}" for c in ("intake_rise", "intake_lift")}


# ---------------------------------------------------- how the oil pump works

TEETH = INFO["dims"]["oil_pump.outer_teeth"]["value"]  # on the ring
LOOK = np.arange(0, 360, 0.25)  # degrees counterclockwise, as seen from the front


def oil(name):
    return step(name, "oil-pump")


def bearing(x, y):
    return np.degrees(np.arctan2(y, x)) % 360


class Gears:
    """Both outlines at one crank angle, as distances from the ring's center in every direction of `LOOK`."""

    def __init__(self, model, crank):
        ring, _ = model.pose("pump_ring", crank)
        axis, _ = model.pose("pump_inner", crank)
        self.away = (axis - ring)[:2]
        outlines = []
        for part, center, facing in (("pump_ring", ring, lambda far: far < far.max() - 0.05), ("pump_inner", axis, lambda far: far > far.min() + 0.2)):
            at = model.placed(part, crank, model.points(part))[:, :2]
            far = np.hypot(*(at - center[:2]).T)
            x, y = (at[facing(far)] - ring[:2]).T  # the side with the teeth the other one meets
            order = np.argsort(bearing(x, y))
            outlines.append(np.interp(LOOK, bearing(x, y)[order], np.hypot(x, y)[order], period=360))
        self.ring, self.gear = outlines
        self.turned = bearing(*(model.placed("pump_ring", crank, np.array([[1.0, 0, 0]])) - ring)[0][:2])  # the tooth that starts at +X in its own frame

    def spaces(self):
        """(direction of its middle, area) of each space, from the one after that tooth on round."""
        slice_ = (self.ring**2 - self.gear**2) / 2 * np.radians(0.25)
        own = (LOOK - self.turned) % 360
        return [((self.turned + (k + 0.5) * 360 / TEETH) % 360, slice_[(own >= k * 360 / TEETH) & (own < (k + 1) * 360 / TEETH)].sum()) for k in range(TEETH)]

    def touching(self):
        """How near the gear comes to each of the ring's teeth."""
        own = (LOOK - self.turned) % (360 / TEETH)
        near = (own < 15) | (own > 360 / TEETH - 15)
        tooth = np.round(((LOOK - self.turned) % 360) / (360 / TEETH)) % TEETH
        return [(self.ring - self.gear)[near & (tooth == k)].min() for k in range(TEETH)]


@pytest.fixture(scope="module")
def gears(model):
    return [Gears(model, crank) for crank in range(405)]  # until every space is back where it was


def test_the_pump_is_where_the_first_step_says(model):
    """Behind the cover, in front of the chain's lower end, around the crank, and turned by it alone."""
    z = {part: model.placed(part, 0, model.points(part))[:, 2] for part in ("front_cover", "oil_pump", "chain")}
    assert z["chain"].max() < z["oil_pump"].max() < z["front_cover"].max()
    pump, chain = (model.placed(part, 0, model.points(part))[:, 1] for part in ("oil_pump", "chain"))
    assert pump.min() < chain.min() < pump.max() < chain.max()
    shown = [set(oil("where")["parts"])] + [set(layer["parts"]) for layer in oil("where")["layers"]]
    assert all(a > b for a, b in zip(shown, shown[1:]))  # each press takes something off
    assert "front_cover" in shown[1] - shown[2] and "oil_pump" in shown[2] - shown[3]
    spins = lambda part: np.unwrap(2 * np.arctan2(*model.motion(part, None)[1][:, 2:].T))  # noqa: E731
    crank, inner, camshaft = (spins(part) - spins(part)[0] for part in ("crank", "pump_inner", "cam"))
    assert np.allclose(crank, inner, atol=1e-4) and not np.allclose(camshaft, inner, atol=1)
    assert [c["say"] for c in oil("driven")["ask"]["choices"] if c.get("right")] == ["The crank"]


def test_the_ring_falls_one_tooth_behind(model):
    """Followed by the two chalk marks, which start side by side."""
    behind = oil("behind")
    marks = {m["part"]: np.array([m["along"]]) for m in behind["marks"]}

    def way(part, crank):
        return bearing(*(model.placed(part, crank, marks[part]) - model.pose(part, crank)[0])[0][:2])

    start, end = behind["at"], behind["at"] + behind["turn"]["by"]
    assert end - start == 360
    assert abs(way("pump_ring", start) - way("pump_inner", start)) < 1
    assert way("pump_inner", end) == pytest.approx(way("pump_inner", start), abs=0.01)
    assert (way("pump_inner", start) - way("pump_inner", start + 10)) % 360 == pytest.approx(10, abs=0.01)  # clockwise
    assert way("pump_ring", end) - way("pump_ring", start) == pytest.approx(360 / TEETH, abs=0.01)  # so this much short
    assert [c["say"] for c in behind["ask"]["choices"] if c.get("right")] == ["Behind it"]
    inner = INFO["dims"]["oil_pump.inner_teeth"]
    assert TEETH == inner["value"] + 1 and f"The gear here has {inner['value']} teeth and the ring has {TEETH}." in behind["deeper"]
    assert inner["confidence"] == "estimated" and "estimates" in behind["deeper"]


def test_the_marked_space_is_widest_and_tightest_where_it_says(model, gears):
    space = oil("space")
    [mark] = space["marks"]
    at, _ = model.pose("pump_ring", 0)
    k = int((bearing(*(model.placed("pump_ring", 0, np.array([mark["along"]])) - at)[0][:2]) - gears[0].turned) % 360 // (360 / TEETH))
    middle = lambda crank: gears[crank].spaces()[k]  # noqa: E731
    area = np.array([middle(crank)[1] for crank in range(405)])
    widest, tightest = space["places"]["items"]
    for place, found in ((widest, area.argmax()), (tightest, area.argmin())):
        assert abs(found - place["at"][0]) <= 1 and place["at"][1] == place["at"][0] + 405, place["say"]
    assert 90 < middle(widest["at"][0])[0] < 180 and "upper left" in widest["then"]
    assert 270 < middle(tightest["at"][0])[0] < 360 and "lower right" in tightest["then"]
    times = int(re.search(r"about (\d+) times", space["deeper"])[1])
    assert area.max() / area.min() == pytest.approx(times, rel=0.05)
    assert (np.diff(area[tightest["at"][0] + 2 : widest["at"][0] - 2]) > 0).all()  # all the way from one to the other
    assert (np.diff(area[widest["at"][0] + 2 :]) < 0).all()


def test_the_spaces_grow_on_the_side_of_the_pickup(model, gears):
    grows, shrinks = [], []
    for before, after in zip(gears, gears[1:]):
        for (way, a), (_, b) in zip(before.spaces(), after.spaces()):
            if 150 < way < 300:  # around the lower left
                grows.append(b - a)
            elif way < 120 or way > 330:
                shrinks.append(b - a)
    assert min(grows) > 0 > max(shrinks)
    assert [c["say"] for c in oil("inlet")["ask"]["choices"] if c.get("right")] == ["Where the spaces grow"]
    tube, axis = model.points("pickup"), model.pose("crank", 0, None)[0]
    x, y = (tube[tube[:, 2] > tube[:, 2].max() - 0.01][:, :2] - axis[:2]).mean(axis=0)
    assert x < 0 and y < 0
    toward = lesson("oil-pump")["column"]["toward"]
    assert 180 < bearing(*toward[:2]) < 270  # and the color for oil coming in is on it


def test_the_teeth_shut_off_every_space(gears):
    assert max(max(g.touching()) for g in gears) < 0.01
    sealed = oil("sealed")
    volume = INFO["dims"]["oil_pump.volume"]
    assert volume["confidence"] == "published" and f"{volume['value']} " in sealed["turn"]["then"]
    # What the spaces really give up, over one turn: every space that goes by, from widest to tightest.
    thick = INFO["dims"]["oil_pump.gear"]["value"] / 25.4
    area = np.array([g.spaces()[0][1] for g in gears])
    assert (area.max() - area.min()) * (TEETH - 1) * thick == pytest.approx(volume["value"], rel=0.01)


def test_the_oil_shows_only_between_the_gears(model, gears):
    """Its edges stay inside the metal of both, so nothing but the spaces can show it."""
    fill = lesson("oil-pump")["column"]
    far = {}
    for part in (fill["part"], fill["around"]):
        p = model.points(part)[:, :2]
        far[part] = np.hypot(*p.T)
    inside, outside = far["pump_inner"].max() * fill["reach"][0], far["pump_ring"].max() * fill["reach"][1]
    assert far["pump_inner"].min() + 0.02 < inside
    assert max(g.ring.max() for g in gears) + 0.02 < outside < far["pump_ring"].max()
    teeth = far["pump_inner"][far["pump_inner"] > far["pump_inner"].min() + 0.2]
    assert inside < teeth.min() - 0.02
    assert all("(illustration)" in label for label in fill["label"]) and "not a simulation" in fill["note"]
    shown = [s["id"] for s in lesson("oil-pump")["steps"] if s.get("column")]
    assert shown == ["sealed"] and "column" not in oil("inlet") and oil("inlet")["ask"]["after"]["column"]  # never before the question is answered


def test_each_oil_label_points_into_a_space_whenever_the_gears_stop(model):
    """At every angle a step with oil starts or ends on, with room around it for the dot."""
    fill = lesson("oil-pump")["column"]
    stops = {at % 720 for s in lesson("oil-pump")["steps"] if s.get("column") or s.get("ask", {}).get("after", {}).get("column") for at in (s["at"], s["at"] + s["turn"]["by"])}
    assert len(stops) > 2
    spots = np.array(fill["off"])[:, :2] * np.hypot(*model.points(fill["part"])[:, :2].T).max()
    way = np.radians(LOOK)
    for stop in stops:
        g = Gears(model, stop)
        for spot in spots:
            k = np.argmin(np.abs(LOOK - bearing(*spot)))
            assert g.gear[k] < np.hypot(*spot) < g.ring[k], stop
            for edge in (g.gear, g.ring):
                assert np.hypot(edge * np.cos(way) - spot[0], edge * np.sin(way) - spot[1]).min() > 0.12, stop


def test_the_oils_way_to_the_bearings_follows_the_parts():
    """And nothing in the lesson claims the model shows pressure."""
    lit = [layer["lit"] for layer in oil("pressure")["layers"]]
    assert [next(p for p in ("oil_pan", "pickup", "oil_pump", "oil_filter", "upper_bearings") if p in on) for on in lit] == ["oil_pan", "pickup", "oil_pump", "oil_filter", "upper_bearings"]
    assert "aren't modeled" in oil("pressure")["deeper"] and "aren't modeled" in oil("inlet")["deeper"]
    words = " ".join(v for s in lesson("oil-pump")["steps"] for v in strings({k: s[k] for k in s if k not in ("view", "source")}))
    said = set(re.findall(r"\d+\.\d+", words))
    assert said == {str(INFO["dims"]["oil_pump.volume"]["value"])}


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


@pytest.mark.parametrize("problem, change", [
    ("disagrees", lambda s, _: s["valve"]["facts"].append({"peak": "intake_lift", "set": "1", "at": 470})),
    ("disagrees", lambda s, _: s["rocker"]["facts"].append({"ratio": ["intake_rise", "intake_lift"], "is": "rocker.ratio", "set": "1", "at": 480})),
    ("disagrees", lambda s, _: s["drive"]["facts"].append({"moves": "cam_angle", "from": 0, "to": 360, "by": 360})),
    ("is an estimate", lambda s, _: s["rocker"]["facts"].append({"ratio": ["intake_lift", "intake_rise"], "is": "cam.lobe_width", "set": "1", "at": 480})),
    ("lines of the lift chart", lambda s, _: s["valve"].pop("chart")),
    ("lines of the lift chart", lambda s, _: s["valve"].update(lines=["cam_angle"])),
    ("lines of the lift chart", lambda s, _: s["valve"].update(lines=[])),
    ("turn or layers", lambda s, _: s["valve"].update(turn={"by": 90, "say": "Go", "then": "Done."})),
    ("a slice needs", lambda s, _: s["lobe"]["slice"].pop("around")),
    ("a slice needs", lambda s, _: s["lobe"]["slice"].update(part="crank")),
    ("no dimension", lambda s, _: s["lobe"]["slice"].update(wide="cam.length_of_nothing")),
    ("does not show", lambda s, _: s["valve"]["view"]["frame"].append("cam")),  # not in any layer of that step
    ("does not show", lambda s, _: s["forward"]["layers"][0]["lit"].append("piston")),
    ("is an estimate", lambda s, _: s["lobe"].update(deeper="The lobe is {cam.lobe_width} wide.")),
])
def test_a_wrong_camshaft_lesson_is_refused(problem, change):
    with pytest.raises(ValueError, match=problem):
        checked(change, "camshaft")


@pytest.mark.parametrize("problem, change", [
    ("one illustration", lambda _, lesson: lesson.update(column=RAW["four-stroke"]["column"])),
    ("no `fill` to draw", lambda _, lesson: lesson.pop("fill")),
    ("no `column` to draw", lambda s, _: s["sealed"].update(column=True)),
    ("`fill` needs", lambda _, lesson: lesson["fill"].pop("note")),
    ("serve every cylinder", lambda _, lesson: lesson["fill"].update(part="piston")),
    ("two halves", lambda _, lesson: lesson["fill"].update(colors=["#f6dc94"])),
    ("shares of each part", lambda _, lesson: lesson["fill"].update(reach=[0.75, 1.1])),
    ("says it is an illustration", lambda _, lesson: lesson["fill"].update(label=["Oil in", "Oil out"])),
    ("into its own half", lambda _, lesson: lesson["fill"]["off"].reverse()),
    ("shares of the part's reach", lambda s, _: s["behind"]["labels"][0].update(off=[2, 0, 0])),
    ("does not show", lambda s, _: s["inlet"]["ask"]["after"]["lit"].append("crank")),
    ("is an estimate", lambda s, _: s["behind"].update(deeper="It has {oil_pump.inner_teeth} teeth.")),
])
def test_a_wrong_oil_pump_lesson_is_refused(problem, change):
    with pytest.raises(ValueError, match=problem):
        checked(change, "oil-pump")


# ------------------------------------------------------- how each part works

NOTES = tomllib.loads(LESSONS["NOTES"].read_text(encoding="utf-8"))


def note(part):
    """What the card of a part says, by heading."""
    found = next(n for n in PACKED["notes"] if part in n["parts"])
    return {key: dict(found["lines"]).get(heading) for key, heading in NOTES["headings"].items()}


def packed_notes(given):
    return LESSONS["Checker"](INFO).notes(given, PACKED["lessons"])


def test_the_index_says_which_parts_have_a_note():
    index = LESSONS["INDEX"].read_text(encoding="utf-8")
    assert LESSONS["listed"](index, LESSONS["OUT"].read_text(encoding="utf-8")) == index, "run `uv run scripts/lessons.py`"
    assert len(PACKED["notes"]) == 13


def test_every_note_answers_the_same_questions():
    for n in PACKED["notes"]:
        assert [heading for heading, _ in n["lines"]] == list(NOTES["headings"].values()), n["parts"]
        assert n["sources"], n["parts"]


def test_the_crank_note_counts_its_journals(model):
    """Two rods to a journal, one from each bank, on four journals."""
    assert "Two rods share each of its four rod journals" in note("crank")["here"] and "a rod from the other bank" in note("rod")["drives"]
    big_end = {s["id"]: model.motion("rod", s["id"])[0] for s in INFO["sets"]["items"]}
    pairs = [(a, b) for a in big_end for b in big_end if a < b and np.abs(big_end[a] - big_end[b]).max(axis=0) @ [1000, 1000, 1] < 1.1]  # one place around the crank, side by side
    assert len(pairs) == 4 and len({c for pair in pairs for c in pair}) == 8
    lean = {c: np.sign(model.motion("piston", c)[0][:, 0].mean()) for c in big_end}  # which bank it is in
    assert all(lean[a] != lean[b] for a, b in pairs)


def test_the_notes_say_what_turns_what(model):
    """The links between lobe, lifter, pushrod, rocker and valve are measured with the camshaft lesson."""
    assert "Sixteen lifters" in note("cam")["drives"]
    assert sum(1 for s in INFO["sets"]["items"] for v in ("intake", "exhaust") if model.node(f"lifter_{v}", s["id"]) is not None) == 16
    assert "at half the crank's speed" in note("cam")["driven"] and "one turn for every two of the crank" in note("chain")["drives"]
    def turned(part):  # degrees from where it starts, at every degree of the crank
        q = model.motion(part, None)[1]
        return np.degrees(np.unwrap(2 * np.arctan2(q[:, 2], q[:, 3])))[:720]

    for part, share in [("crank_sprocket", 1), ("flywheel", 1), ("pump_inner", 1), ("cam_sprocket", 0.5), ("cam", 0.5)]:
        assert np.abs(turned(part) - turned(part)[0]) == pytest.approx(np.arange(720) * share, abs=0.01), part
    ratio = INFO["dims"]["rocker.ratio"]["value"]
    assert note("rocker_intake")["here"].count(f"{ratio}") == 2


@pytest.mark.parametrize("problem, change", [
    ("a part the model doesn't have", lambda n: n["note"][0].update(parts=["turbo"])),
    ("a part the model doesn't have", lambda n: n["note"][0].update(parts=[])),
    ("two notes", lambda n: n["note"][1].update(parts=["crank"])),
    ("unknown", lambda n: n["note"][0].update(history=["Old.", "summit"])),
    ("where it comes from", lambda n: n["note"][0].update(does=["Turns."])),
    ("no source", lambda n: n["note"][0].update(does=["Turns.", "a friend"])),
    ("https", lambda n: n["sources"]["crankshaft"].update(url="http://example.com")),
    ("type a number", lambda n: n["note"][0].update(here=["Its stroke is 3.622 in.", "summit"])),
    ("an estimate", lambda n: n["note"][0].update(here=["It weighs {flywheel.weight}.", "summit"])),
    ("words, over", lambda n: n["note"][0].update(does=["word " * 33, "model"])),
    ("says nothing", lambda n: n["note"].insert(0, {"parts": ["pin"]})),
    ("no such step", lambda n: n["note"][0]["lesson"].update(step="nowhere")),
    ("no such step", lambda n: n["note"][0]["lesson"].update(id="nothing")),
    ("never shows the part", lambda n: n["note"][0]["lesson"].update(id="camshaft", step="valve")),
])
def test_a_wrong_note_is_refused(problem, change):
    packed_notes(NOTES)
    wrong = copy.deepcopy(NOTES)
    change(wrong)
    with pytest.raises(ValueError, match=problem):
        packed_notes(wrong)


def test_the_file_has_a_size_limit(monkeypatch):
    size = LESSONS["OUT"].stat().st_size
    assert size <= LESSONS["SIZE_LIMIT"] == 120_000
    monkeypatch.setitem(LESSONS["pack"].__globals__, "SIZE_LIMIT", size - 1)
    with pytest.raises(ValueError, match="over the"):
        LESSONS["pack"](INFO)
