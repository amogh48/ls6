"""Oil pump, pan, windage tray, pickup and filter, measured from the finished shapes and the exported GLB."""

import copy
import tomllib

import build123d as b
import numpy as np
import pytest

from ls6 import collide, kinematics, oiling, parts, spec

TURNS = np.arange(0, 720, 45)


@pytest.fixture(scope="module")
def gears(mech):
    """Flat slices through the middle of both finished gears."""
    at = oiling.pump_faces(mech)
    plane = b.Plane.XY.offset((at["plate"] + at["pocket"]) / 2)
    return {n: b.section(parts.make(mech, n), section_by=plane) for n in ("pump_inner", "pump_ring")}


def spaces(mech, gears, crank):
    """The areas of the spaces between the gears at one crank angle."""
    s = mech.spec
    inner = b.Rot(0, 0, float(-crank)) * gears["pump_inner"].face().outer_wire()
    # Grown by the running clearance and a hair more, so the teeth close each space off.
    gear = b.offset(b.make_face(inner), s["oil_pump.tooth_gap"] + 5e-4)
    x, y = mech.pump_center
    hole = b.make_face(gears["pump_ring"].face().inner_wires()[0])
    ring = b.Pos(float(x), float(y)) * b.Rot(0, 0, float(mech.pump_ring_turn(crank))) * hole
    flat = lambda shape: b.Pos(0, 0, -shape.center().Z) * shape  # noqa: E731
    return [f.area for f in (flat(ring) - flat(gear)).faces()]


def test_pump_moves_the_listed_volume(mech, gears):
    """0.95 cubic inches a turn, from how much the spaces between the finished gears open and close."""
    areas = [sorted(spaces(mech, gears, a)) for a in np.arange(0, 45, 7.5)]
    # Nine, except where a tip touches the ring and splits the tightest one in two.
    assert {len(x) for x in areas} == {9, 10}
    widest, tightest = max(map(max, areas)), min(sum(x[: len(x) - 8]) for x in areas)
    thick = gears_thickness(mech)
    assert thick == pytest.approx(10.7 / 25.4, abs=1e-4)
    moved = 8 * (widest - tightest) * thick
    print(f"moves {moved:.4f} cubic inches a turn")
    assert moved == pytest.approx(0.95, rel=0.02)


def gears_thickness(mech):
    size = [parts.make(mech, n).bounding_box().size.Z for n in ("pump_inner", "pump_ring")]
    assert size[0] == pytest.approx(size[1], abs=1e-6)
    return size[0]


def test_gear_centers_are_as_far_apart_as_the_volume_needs(mech):
    assert mech.spec["oil_pump.offset"] == pytest.approx(oiling.solve_offset(mech.spec), abs=1e-5)


def test_ring_turns_eight_ninths_as_fast(model):
    """Both the same way as the crank, the ring about its own center."""
    turn = {}
    for part in ("crank", "pump_inner", "pump_ring"):
        t, q = model.motion(part)
        assert np.ptp(t, axis=0).max() < 1e-6, part
        turn[part] = np.unwrap(2 * np.arctan2(q[:, 2], q[:, 3]))
        turn[part] -= turn[part][0]
    assert np.allclose(turn["pump_inner"], turn["crank"], atol=1e-5)
    assert np.allclose(turn["pump_ring"], turn["crank"] * 8 / 9, atol=1e-5)


def test_the_ring_looks_the_same_when_the_cycle_restarts(model, mech):
    """It turns 640 degrees in a cycle, so it doesn't end where it began. It must end a whole number of teeth on, or it would jump."""
    walls = []
    for crank in (0, 720):
        t, _ = model.pose("pump_ring", crank)
        p = (model.placed("pump_ring", crank, model.points("pump_ring")) - t)[:, :2]
        far = np.hypot(*p.T)
        inner = far < mech.spec["oil_pump.ring"] / 2 - 0.05
        angle = np.degrees(np.arctan2(*p[inner].T[::-1]))
        order = np.argsort(angle)
        walls.append((angle[order], far[inner][order]))
    look = np.arange(0, 360, 0.25) - 180
    first, last = (np.interp(look, a, r, period=360) for a, r in walls)
    assert np.ptp(first) > 0.2  # the teeth are there to be compared
    assert np.abs(first - last).max() < 0.005
    half = np.interp(look + 20, *walls[0], period=360)
    assert np.abs(first - half).max() > 0.2  # half a tooth out would be caught
    apart = np.linalg.norm(model.motion("pump_ring")[0][0][:2] - model.motion("pump_inner")[0][0][:2])
    assert apart == pytest.approx(oiling.solve_offset(spec.load()), abs=1e-4)


def test_gears_never_overlap_and_a_wrong_offset_is_caught(mech):
    assert collide.smallest_gap(mech, "pump_inner.1", "pump_ring.1", TURNS).hits == 0
    raw = copy.deepcopy(tomllib.loads(spec.DATA_FILE.read_text(encoding="utf-8")))
    raw["dims"]["oil_pump"]["tooth_gap"]["value"] = -0.004
    tight = kinematics.Mechanism(spec.resolve(raw, check=False))
    assert collide.smallest_gap(tight, "pump_inner.1", "pump_ring.1", TURNS).hits > 0


def test_pan_measures_as_drawn(model):
    """ICT Billet's lengths forward from the back of the block, and depths below its rail."""
    p, block = model.points("oil_pan"), model.points("block")
    top, rear = block[:, 1].min(), block[:, 2].min()
    assert p[:, 1].max() == pytest.approx(top, abs=1e-3)
    assert p[:, 2].min() == pytest.approx(rear, abs=1e-3)  # flush with the back of the block
    ahead, down = p[:, 2] - rear, top - p[:, 1]
    assert ahead.max() == pytest.approx(21.66, abs=2e-3)
    assert down.max() == pytest.approx(4.89, abs=2e-3)
    body = down > 0.6  # below the rail
    assert ahead[body].max() == pytest.approx(21.03, abs=2e-3)
    assert down[ahead > 21].max() == pytest.approx(1.88, abs=2e-3)
    assert down[ahead < 0.01].max() == pytest.approx(4.65, abs=2e-3)
    middle = (np.abs(p[:, 0]) < 4.2) & (down > 1)
    assert down[middle & (ahead > 13.4) & (ahead < 16)].max() == pytest.approx(2.71, abs=2e-3)
    assert ahead[middle & (down > 2.75)].max() == pytest.approx(13.37, abs=2e-3)
    assert ahead[middle & (np.abs(down - 2.71) < 2e-3)].max() == pytest.approx(15.97, abs=2e-3)


def test_oil_can_reach_the_pump(mech, model):
    """The pickup's screen hangs inside the sump just off its floor, and its other end is inside the pump's inlet."""
    pan, tube, pump = (model.points(p) for p in ("oil_pan", "pickup", "oil_pump"))
    low = tube[tube[:, 1] < tube[:, 1].min() + 0.02]
    x, y, z = low.mean(axis=0)
    wall = mech.spec["oil_pan.wall"]
    assert 0.1 < y - (pan[:, 1].min() + wall) < 0.6
    assert pan[:, 2].min() + wall < low[:, 2].min() and low[:, 2].max() < pan[:, 2].min() + 13.37 - wall
    back = pump[pump[:, 2] > pump[:, 2].min() + 0.1][:, 2].min()
    assert tube[:, 2].max() > back + 0.1
    assert np.hypot(*(oiling.inlet_spot(mech) - tube[tube[:, 2] > tube[:, 2].max() - 1e-3][:, :2].mean(axis=0))) < 0.01
