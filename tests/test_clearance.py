"""Parts that must never touch, by mesh distance at every degree. Includes negative controls."""

import copy
import tomllib
from dataclasses import replace

import numpy as np
import pytest

from ls6 import collide, kinematics, layout, parts, spec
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
# Crank, cam, block and its fittings, heads, intake and covers, cylinders.
PIECES = 6 + 17 + 1 + 5 + 20 + 10 + 10 + 5 + 2 * 17 + 7 + 8 * 18
# Chain, sprockets and bolts, sensor wheel, balancer and bolt, flywheel and bolts, starter and bolts.
PIECES += 60 + 2 + 3 + 1 + 3 + 1 + 2 + 6 + 2 + 2
# Pump body, gears and bolts, pickup, tray and nuts, pan and bolts, filter.
PIECES += 2 + 2 + 4 + 1 + 1 + 10 + 1 + 12 + 1
# With their bolts: cam plate, chain damper, front and rear covers with a seal each, valley cover, lifter trays, valve covers with one filler.
PIECES += (1 + 4) + (1 + 2) + (2 + 8) + (2 + 8) + (1 + 10) + (4 + 4) + (2 + 1 + 8)
# Coil brackets and bolts, throttle body with its blade and bolts, and a plug, coil and wire for each cylinder.
PIECES += (2 + 10) + (2 + 3) + 3 * 8
# Water pump housing and back plate, impeller, pulley, two gaskets, thermostat housing, and bolts for both housings.
PIECES += 2 + 1 + 1 + 2 + 1 + (6 + 2)
PAIRS = PIECES * (PIECES - 1) // 2 - 6 * 5 // 2 - 17 * 16 // 2 - 2  # the crank, the cam and each cover are single parts


@pytest.fixture(scope="session")
def checker(mech):
    """Building the shapes takes several seconds, so each worker does it once."""
    return collide.Checker(mech)


@pytest.fixture(scope="session")
def apart(mech):
    return collide.Checker(mech, exploded=True)


def pairs_of(checker):
    """Every pair the checker covers, by name, with its kind and the pair that is tested for it."""
    name = lambda i: checker.bodies[i].name  # noqa: E731
    out = [(frozenset((name(p), name(q))), g.kind, g) for g in checker.groups for p, q in [(g.a, g.b), *g.also]]
    return out + [(frozenset(p), "never", None) for p in checker.never]


def test_every_pair_is_covered_once(checker, mech):
    names = [x.name for x in checker.bodies]
    assert {x.part for x in checker.bodies} == set(mech.spec.raw["parts"])
    assert len(set(names)) == len(names) == PIECES
    whole = {x.name: x.part for x in checker.bodies if x.part in ("crank", "cam", "cover_driver", "cover_passenger")}
    every = {frozenset((p, q)) for i, p in enumerate(names) for q in names[i + 1 :]}
    every -= {p for p in every if p <= set(whole) and len({whole[n] for n in p}) == 1}  # pieces of one solid part
    covered = [p for p, _, _ in pairs_of(checker)]
    assert len(covered) == len(set(covered)) == len(every) == PAIRS == 119163
    assert set(covered) == every


def test_every_joint_is_treated_as_one(checker):
    """A contact or running fit in any cylinder must not slip through as an ordinary gap, or the reverse."""
    kinds = [kind for _, kind, _ in pairs_of(checker)]
    # Head bolts, gaskets on both faces, main caps, their bolts from below and from the sides, intake, rails, covers.
    # Bolt heads on the cam sprocket, balancer, flywheel and starter, and the starter against the block.
    before = 8 * 14 + 30 + 4 + 5 + 20 + 10 + 2 + 2 + 2 + (3 + 1 + 6 + 2 + 1)
    # Pump on the block and its bolts, tray on ten studs under ten nuts, pan and its bolts, filter.
    oil = (1 + 4) + (10 + 10) + (1 + 12) + 1
    # What is bolted to the block, on its face and under its bolts, and the pan against the front and rear covers.
    covers = (1 + 4) + (1 + 2) + (1 + 8) + (1 + 8) + (1 + 10) + (4 + 4) + 2
    # Valve covers and brackets with their bolts. Each coil on a bracket, plug in a head, and wire on both. The throttle body.
    top = (2 + 8) + (2 + 10) + 8 * 4 + (1 + 3)
    # Both faces of each water pump gasket, the heads of the pump's bolts, and the thermostat housing with its own.
    water = 2 * 2 + 6 + 1 + 2
    assert kinds.count("contact") == before + oil + covers + top + water
    assert kinds.count("seat") == 16
    # Each main bearing's halves in the block and cap and against each other, and the cam bearings.
    # What is pressed or clamped together: three on the snout, the balancer's rubber, both sprockets, sensor wheel, flywheel, pinion.
    # The oil pump's back plate, two seals, the oil filler, the throttle blade, and the water pump's back plate and pulley.
    assert kinds.count("fixed") == 8 * 4 + 10 + 10 + 5 + 5 + (3 + 2 + 1 + 1 + 2 + 1) + (1 + 2 + 1 + 1) + (1 + 1)
    # Two rods side by side on each journal, the crank and cam in their bearings, bolts through holes.
    # Each link on the next, every link on both sprockets, and bolts in the cam, crank flange, snout, first web and block.
    before = 8 * 9 + 4 + (4 * 10 + 4) + 5 + 30 + 30 + 20 + 10 + (60 + 120) + (3 + 6 + 1 + 1 + 2)
    # Pump gears on each other, on the crank sprocket and in the body and plate, the pickup, and the pump's bolts.
    oil = 1 + 1 + 4 + 1 + 4
    # Two studs and two nuts at each main bearing. Pan bolts in the block, and in the covers at each end.
    oil += 5 * 2 * 2 + 12 + (4 + 2)
    # The cam's nose in its plate, both seals, bolts in the block, and sixteen lifters in their trays.
    covers = 1 + 2 + (4 + 2 + 8 + 8 + 10 + 4) + 16
    # Bolts from the valve covers into the heads, from the brackets into the covers, and in the manifold.
    # The water pump's shaft in its housing, its bolts in the block and against both gaskets, and two in the housing.
    water = 1 + 6 + 2 * 6 + 2
    assert kinds.count("fit") == before + oil + covers + (8 + 10 + 3) + water


@pytest.mark.long
@pytest.mark.parametrize("share", range(SHARES))
def test_nothing_intersects_through_720(checker, share):
    """All pairs at every degree. Split up only so the parts run side by side."""
    results = checker.run_share(share, SHARES)
    assert sum(r.count for r in results) + len(checker.never) == PAIRS
    assert [r for r in results if not r.ok] == []
    assert min(r.inches for r in results) > 0.04


@pytest.mark.long
@pytest.mark.parametrize("share", range(SHARES))
def test_nothing_intersects_fully_exploded(apart, share):
    results = apart.run_share(share, SHARES)
    assert sum(r.count for r in results) + len(apart.never) == PAIRS
    assert [r for r in results if r.hits] == []


def test_a_collision_while_exploded_is_caught():
    """A mistimed valve given the same offset as the piston still hits it."""
    raw = copy.deepcopy(RAW)
    raw["parts"]["valve_intake"]["explode"] = raw["parts"]["piston"]["explode"]
    raw["dims"]["cam"]["intake_centerline"]["value"] = 60  # mistimed, as in the test below
    raw["dims"]["cam"]["intake_centerline"].pop("expr", None)
    m = kinematics.Mechanism(spec.resolve(raw, check=False))
    assert collide.Checker(m, [("valve_intake.1", "piston.1")], exploded=True).run(range(720))[0].hits > 0


VALVES_AND_PISTONS = [(f"valve_intake.{c}", f"piston.{c}") for c in range(1, 9)]


def test_one_mistimed_cylinder_gets_its_own_test(mech):
    """Results are only reused for pairs that move alike, so one bad cylinder cannot hide behind seven good ones."""
    bodies = layout.Engine(mech).bodies(np.arange(720))
    good = collide.Checker(mech, VALVES_AND_PISTONS, bodies=bodies)
    assert [1 + len(g.also) for g in good.groups] == [8]
    assert good.run(range(720))[0].ok
    late = [layout.rolled(x, -60) if x.name == "valve_intake.5" else x for x in bodies]
    bad = collide.Checker(mech, VALVES_AND_PISTONS, bodies=late)
    results = bad.run(range(720))
    assert sorted(r.count for r in results) == [1, 7]
    own = next(r for r in results if r.count == 1)
    assert {own.a, own.b} == {"valve_intake.5", "piston.5"} and own.hits > 0
    assert next(r for r in results if r.count == 7).ok


def test_a_slightly_mistimed_cylinder_is_not_grouped(mech):
    bodies = [layout.rolled(x, 1) if x.name == "valve_intake.5" else x for x in layout.Engine(mech).bodies(np.arange(720))]
    assert len(collide.Checker(mech, VALVES_AND_PISTONS, bodies=bodies).groups) == 2


@pytest.mark.parametrize("a, b", [("valve_exhaust", "piston"), ("piston", "rod"), ("retainer_intake", "rocker_intake")])
def test_reused_results_hold_when_tested_directly(mech, a, b):
    """Cylinder 6, on the other bank and at another time, gives the gap that cylinder 1 gave."""
    fires = {c.number: c.fires for c in layout.Engine(mech).cylinders}
    first, other = (collide.Checker(mech, [(f"{a}.{c}", f"{b}.{c}")]) for c in (1, 6))
    for own in (0, 120, 245, 363, 480, 600):
        gaps = [k.run([(own + fires[c]) % 720])[0].inches for k, c in ((first, 1), (other, 6))]
        assert gaps[0] == pytest.approx(gaps[1], abs=1e-6), own


@pytest.mark.parametrize("a, b", [("valve_exhaust.1", "piston.1"), ("head.1.3.5.7", "piston.1"), ("spring_intake.1", "valve_intake.1")])
def test_skipping_what_cannot_be_closer_changes_nothing(mech, a, b):
    """The check leaves out degrees where the parts haven't moved far enough to matter."""
    checker = collide.Checker(mech, [(a, b)])
    span = range(330, 390)
    together = checker.run(span)[0]
    apart = min((checker.run([k])[0] for k in span), key=lambda r: r.inches)  # a run of one can skip nothing
    assert np.isfinite(together.inches)
    assert (together.inches, together.crank) == (apart.inches, apart.crank)


@pytest.mark.parametrize("move, hits, loose", [(0, 0, 0), (0.002, True, 0), (-0.002, 0, True)])
def test_a_valve_off_its_seat_is_caught(mech, move, hits, loose):
    """Up into the head is an overlap. Hanging open when it should be shut is a leak."""
    bodies = layout.Engine(mech).bodies(np.arange(720))
    bodies = [replace(x, spot=x.spot + move * x.turn[:, :, 1]) if x.role == "valve_exhaust" else x for x in bodies]
    r = collide.Checker(mech, [("head.1.3.5.7", "valve_exhaust.1")], bodies=bodies).run([0])[0]  # shut at top center
    assert (bool(r.hits), bool(r.loose)) == (bool(hits), bool(loose))


def test_main_bearing_parts_only_join_at_their_own_bearing(mech):
    kinds = {frozenset((g, k)): x for g, k, x in (tuple(p) + (kind,) for p, kind, _ in pairs_of(collide.Checker(mech, [
        ("main_cap.1", "cap_bolt.1.1"), ("main_cap.2", "cap_bolt.1.1"), ("main_bearing.1.upper", "main_bearing.1.lower"),
        ("main_bearing.1.upper", "main_bearing.2.lower"), ("crank_end.1", "main_bearing.1.upper"),
        ("crank_end.1", "crank_bolt.1.2.1"), ("crank_end.5", "crank_bolt.1.2.1"),
    ])))}
    assert kinds[frozenset(("main_cap.1", "cap_bolt.1.1"))] == "contact"
    assert kinds[frozenset(("main_cap.2", "cap_bolt.1.1"))] in ("gap", "never")
    assert kinds[frozenset(("main_bearing.1.upper", "main_bearing.1.lower"))] == "fixed"
    assert kinds[frozenset(("main_bearing.1.upper", "main_bearing.2.lower"))] in ("gap", "never")
    assert kinds[frozenset(("crank_end.1", "main_bearing.1.upper"))] == "fit"
    assert kinds[frozenset(("crank_end.1", "crank_bolt.1.2.1"))] == "fit"
    assert kinds[frozenset(("crank_end.5", "crank_bolt.1.2.1"))] in ("gap", "never")


def test_pieces_with_the_same_name_are_refused(mech):
    """Otherwise one is tested twice and the other never, and the report still says clear."""
    bodies = [replace(x, where="") for x in layout.Engine(mech).bodies(np.arange(720)) if x.role in ("crank_end", "cam_core")]
    with pytest.raises(ValueError, match="same name"):
        collide.Checker(mech, bodies=bodies)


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
    assert collide.smallest_gap(mech, f"valve_{v}.1", "block").inches == pytest.approx(by_geometry, abs=0.001)


def test_even_valve_split_is_caught():
    m = changed(valve__intake_forward=0.955, valve__exhaust_rearward=0.955)
    assert rim_to_wall(m, "intake") == pytest.approx(-0.0347, abs=5e-4)
    assert collide.smallest_gap(m, "valve_intake.1", "block").hits > 0


def test_mistimed_cam_is_caught():
    m = changed(cam__intake_centerline=60)
    assert collide.smallest_gap(m, "valve_intake.1", "piston.1").hits > 0


@pytest.mark.parametrize("pair", [("lifter_intake.1", "pushrod_intake.1"), ("rocker_intake.1", "pushrod_intake.1")])
def test_loose_and_tight_ball_sockets_are_caught(pair):
    loose = collide.smallest_gap(changed(pushrod__film=0.002), *pair, SOME)
    tight = collide.smallest_gap(changed(pushrod__film=-0.002), *pair, SOME)
    assert loose.loose == len(SOME) and loose.hits == 0
    assert tight.hits == len(SOME) and tight.loose == 0


def test_tight_bearing_is_caught():
    assert collide.smallest_gap(changed(rod__bearing_clearance=-0.001), "throw.1.2", "rod.1", SOME).hits > 0


def test_cad_overlap_is_caught():
    """Parts that move together have no mesh test, so only the CAD overlap can fail."""
    r = collide.smallest_gap(changed(spring__lock_film=-0.002), "valve_intake.1", "retainer_intake.1", [0])
    assert r.overlap > collide.TINY and not r.ok
