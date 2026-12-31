"""Parts that must never touch, by mesh distance at every degree. Includes negative controls."""

import copy
import tomllib

import numpy as np
import pytest

from ls6 import collide, kinematics, parts, spec
from ls6.export import source_hash

RAW = tomllib.loads(spec.DATA_FILE.read_text(encoding="utf-8"))


def changed(**values):
    raw = copy.deepcopy(RAW)
    for key, value in values.items():
        group, name = key.split("__")
        raw["dims"][group][name]["value"] = value
        raw["dims"][group][name].pop("expr", None)
    return kinematics.Mechanism(spec.resolve(raw, check=False))


SHARES = 6
SOME = np.arange(0, 720, 30)


def test_every_pair_is_listed_once():
    names = {n for p in collide.PAIRS for n in p}
    drawn = {k for k, p in RAW["parts"].items() if not p.get("reference")}
    assert names == drawn | {collide.BLOCK}  # the block stands in for the bore and deck
    assert len({frozenset(p) for p in collide.PAIRS}) == len(collide.PAIRS) == len(names) * (len(names) - 1) // 2


@pytest.fixture(scope="session")
def checker(mech):
    """Building the shapes takes 11 seconds, so each worker does it once."""
    return collide.Checker(mech)


@pytest.mark.long
@pytest.mark.parametrize("share", range(SHARES))
def test_nothing_intersects_through_720(mech, checker, share):
    """All pairs at every degree. Split up only so the parts run side by side."""
    results = checker.run(collide.shares(mech, SHARES)[share])
    assert len(results) == len(collide.PAIRS)
    assert [r for r in results if not r.ok] == []
    assert min(r.inches for r in results) > 0.05


@pytest.mark.long
@pytest.mark.parametrize("share", range(SHARES))
def test_nothing_intersects_fully_exploded(mech, checker, share):
    results = checker.run(collide.shares(mech, SHARES)[share], exploded=True)
    assert len(results) == 19 * 18 // 2
    assert [r for r in results if r.hits] == []


def test_a_collision_while_exploded_is_caught(mech):
    """A mistimed valve given the same offset as the piston still hits it."""
    raw = copy.deepcopy(RAW)
    raw["parts"]["valve_intake"]["explode"] = raw["parts"]["piston"].get("explode", [0, 0, 0])
    raw["dims"]["cam"]["intake_centerline"]["value"] = 60  # mistimed, as in the test below
    raw["dims"]["cam"]["intake_centerline"].pop("expr", None)
    m = kinematics.Mechanism(spec.resolve(raw, check=False))
    r = collide.Checker(m, [("valve_intake", "piston")]).run(np.arange(720), exploded=True)[0]
    assert r.hits > 0


def test_shares_cover_every_degree(mech):
    assert sorted(np.concatenate(collide.shares(mech, SHARES))) == list(range(720))


def test_report_is_current():
    text = collide.REPORT.read_text(encoding="utf-8")
    assert source_hash()[:16] in text, "run `uv run ls6-check`"
    assert "no parts intersect" in text and "FAILED" not in text


def test_springs_never_bind(mech):
    spring = parts.Spring(mech)
    for lift in (0, 0.2775, 0.555):
        turn = np.linspace(0, spring.coils - 1, 2001)
        rise = spring.center(turn + 1, lift) - spring.center(turn, lift)
        step = np.hypot(rise, spring.radius(turn + 1) - spring.radius(turn))
        assert step.min() > spring.wire  # closed end coils rest just apart
        assert spring.coil_gap(lift) > 0.03


def rim_to_wall(m, v):
    """The same valve-to-bore gap by geometry alone, for the rim points below the deck."""
    s = m.spec
    turn = np.linspace(0, 2 * np.pi, 7201)
    r, best = s[f"valve.{v}_diameter"] / 2, np.inf
    across = np.array([-m.stem[1], m.stem[0]])
    offset = m.valve_z[v] - m.bore_z
    for lift in np.linspace(0, s[f"cam.{v}_valve_lift"], 200):
        for edge in (0.0, s["valve.margin"]):
            center = m.valve_face[v] + (edge - lift) * m.stem
            xy = center + r * np.cos(turn)[:, None] * across
            wall = s["block.bore"] / 2 - np.hypot(xy[:, 0], offset + r * np.sin(turn))
            below = xy[:, 1] <= s["block.deck_height"]
            if below.any():
                best = min(best, wall[below].min())
    return best


@pytest.mark.parametrize("v, want", [("intake", 0.0865), ("exhaust", 0.0655)])
def test_valve_to_bore_two_ways(mech, v, want):
    by_geometry = rim_to_wall(mech, v)
    assert by_geometry == pytest.approx(want, abs=5e-4)
    assert collide.smallest_gap(mech, f"valve_{v}", "block").inches == pytest.approx(by_geometry, abs=0.001)


def test_even_valve_split_is_caught():
    m = changed(valve__intake_forward=0.955, valve__exhaust_rearward=0.955)
    assert rim_to_wall(m, "intake") == pytest.approx(-0.0347, abs=5e-4)
    assert collide.smallest_gap(m, "valve_intake", "block").hits > 0


def test_mistimed_cam_is_caught():
    m = changed(cam__intake_centerline=60)
    assert collide.smallest_gap(m, "valve_intake", "piston").hits > 0


@pytest.mark.parametrize("pair", [("lifter_intake", "pushrod_intake"), ("rocker_intake", "pushrod_intake")])
def test_loose_and_tight_ball_sockets_are_caught(pair):
    loose = collide.smallest_gap(changed(pushrod__film=0.002), *pair, SOME)
    tight = collide.smallest_gap(changed(pushrod__film=-0.002), *pair, SOME)
    assert loose.loose == len(SOME) and loose.hits == 0
    assert tight.hits == len(SOME) and tight.loose == 0


def test_tight_bearing_is_caught():
    assert collide.smallest_gap(changed(rod__bearing_clearance=-0.001), "crank", "rod", SOME).hits > 0


def test_cad_overlap_is_caught():
    """Parts that move together have no mesh test, so only the CAD overlap can fail."""
    r = collide.smallest_gap(changed(spring__lock_film=-0.002), "valve_intake", "retainer_intake", [0])
    assert r.overlap > collide.TINY and not r.ok
