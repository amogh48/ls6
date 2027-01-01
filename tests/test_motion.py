"""Displacement, firing order, timing and joints of all eight cylinders, measured from the exported GLB."""

import math

import numpy as np
import pytest
from conftest import rotate

ORDER = "18726543"  # as Motor Magazine and Summit print it
CYLINDERS = "12345678"
VALVES = ("intake", "exhaust")
CYCLE = slice(None)
SPACING, BANK_OFFSET = 4.400, 0.9488


def side(cylinder):
    """Odd cylinders are on the driver side, which is +X."""
    return 1 if int(cylinder) % 2 else -1


def leaning(cylinder, degrees):
    """Unit vector tipped out toward the cylinder's own side."""
    return np.array([side(cylinder) * math.sin(math.radians(degrees)), math.cos(math.radians(degrees)), 0.0])


def bore_axis(cylinder):
    return leaning(cylinder, 45)


def stem_axis(cylinder):
    return leaning(cylinder, 30)


def bore_z(cylinder):
    """Rows of two run rearward from the front, with the driver side half an offset ahead."""
    return side(cylinder) * BANK_OFFSET / 2 - SPACING * ((int(cylinder) - 1) // 2)


def piston_height(model, cylinder):
    return model.pose("piston", CYCLE, cylinder)[0] @ bore_axis(cylinder)


def lift(model, valve, cylinder):
    height = model.pose(f"valve_{valve}", CYCLE, cylinder)[0] @ stem_axis(cylinder)
    return height.max() - height


def test_displacement_from_eight_measured_strokes(model, mech):
    strokes = [np.ptp(piston_height(model, c)) for c in CYLINDERS]
    assert strokes == pytest.approx([3.622] * 8, abs=1e-4)
    total = math.pi / 4 * mech.spec["block.bore"] ** 2 * sum(strokes)
    assert total == pytest.approx(345.8, abs=0.05)
    assert round(total) == 346


def test_firing_order(model):
    """Each cylinder reaches top center once per cycle with both valves shut."""
    fires = {}
    for c in CYLINDERS:
        height = piston_height(model, c)[:720]
        tops = np.flatnonzero(height > height.max() - 1e-5)
        assert len(tops) == 2 and tops[1] - tops[0] == 360, c
        shut = [t for t in tops if max(lift(model, v, c)[t] for v in VALVES) < 1e-4]
        assert len(shut) == 1, c
        fires[c] = int(shut[0])
    order = sorted(fires, key=fires.get)
    assert "".join(order) == ORDER
    assert [fires[c] for c in order] == list(range(0, 720, 90))


def test_every_cylinder_is_in_its_place(model):
    for c in CYLINDERS:
        t = model.pose("piston", CYCLE, c)[0]
        assert np.allclose(t[:, 2], bore_z(c), atol=1e-5), c
        off_axis = t[:, :2] - (t[:, :2] @ bore_axis(c)[:2])[:, None] * bore_axis(c)[:2]
        assert np.abs(off_axis).max() < 1e-5, c


def test_intake_valves_sit_as_the_layout_says(model):
    """Intake in front on the driver side, exhaust in front on the passenger side."""
    for c in CYLINDERS:
        z = {v: model.pose(f"valve_{v}", 0, c)[0][2] - bore_z(c) for v in VALVES}
        assert side(c) * z["intake"] > 0.5 and side(c) * z["exhaust"] < -0.5, c


@pytest.mark.parametrize("crank", [0, 360, 720])
def test_piston_above_deck_at_top_center(model, crank):
    crown = model.placed("piston", crank, model.points("piston")) @ bore_axis("1")
    assert crown.max() - 9.240 == pytest.approx(0.008, abs=5e-4)


def test_compression_height_against_independent_figure(mech):
    assert mech.spec["piston.compression_height"] == pytest.approx(1.338, abs=1.0001e-3)


def test_crank_and_cam_turn_clockwise_from_the_front(model):
    # From the front, +X is right and +Y is up. After top center the pin moves to +X, down.
    before, after = (model.pose("rod", c)[0] for c in (0, 10))
    assert np.cross(before, after)[2] < 0
    assert np.linalg.norm(before[:2]) == pytest.approx(1.811, abs=1e-5)
    for part, rate in (("crank", 1), ("cam", 0.5)):
        up = (model.placed(part, CYCLE, [[0, 1, 0]]) - model.pose(part, CYCLE)[0][:, None])[:, 0]
        angle = np.unwrap(np.arctan2(up[:, 0], up[:, 1]))
        assert np.allclose(np.degrees(np.diff(angle)), rate, atol=1e-3), part


def test_rings_move_with_the_piston(model):
    for c in CYLINDERS:
        for ring, piston in zip(model.pose("rings", CYCLE, c), model.pose("piston", CYCLE, c)):
            assert np.allclose(ring, piston, atol=1e-9)


@pytest.mark.parametrize("c", CYLINDERS)
def test_rod_and_pin_joints_stay_closed(model, c):
    """Every rod stays on its journal, two rods to a journal, and on its own wrist pin."""
    big, small = np.moveaxis(model.placed("rod", CYCLE, [[0, 0, 0], [0, 6.098, 0]], c), 1, 0)
    throws = [(q, t) for _, q, t in model.pieces("crank") if abs(t[2] / SPACING - round(t[2] / SPACING)) < 1e-6]
    assert len(throws) == 4
    q, t = min(throws, key=lambda piece: abs(piece[1][2] - bore_z(c)))
    journal = model.placed("crank", CYCLE, rotate(q, [[0, 1.811, 0]]) + t)[:, 0]
    assert np.linalg.norm((journal - big)[:, :2], axis=1).max() < 2e-4
    assert np.allclose(big[:, 2], bore_z(c), atol=1e-5)
    for part in ("piston", "pin"):
        assert np.linalg.norm(small - model.pose(part, CYCLE, c)[0], axis=1).max() < 2e-4


@pytest.mark.parametrize("v", VALVES)
@pytest.mark.parametrize("c", CYLINDERS)
def test_valvetrain_joints_stay_closed(model, mech, c, v):
    """Each touching pair is checked from GLB poses: no gap, no overlap, at every degree."""
    s = mech.spec
    ball = np.array([-(s["rocker.ball_inboard"] - s["rocker.pivot_inboard"]), -s["rocker.ball_below_pivot"], 0])
    pad = np.array([s["rocker.pivot_inboard"] - s["rocker.pad_inboard"], s["rocker.pad_above_deck"] - s["rocker.pivot_above_deck"], 0])
    low, high = np.moveaxis(model.placed(f"pushrod_{v}", CYCLE, [[0, 0, 0], [0, s["pushrod.center_distance"], 0]], c), 1, 0)
    assert np.linalg.norm(low - model.pose(f"lifter_{v}", CYCLE, c)[0], axis=1).max() < 5e-4
    cup, center = np.moveaxis(model.placed(f"rocker_{v}", CYCLE, [ball, pad], c), 1, 0)
    assert np.linalg.norm(high - cup, axis=1).max() < 5e-4
    tip = model.placed(f"valve_{v}", CYCLE, [[0, s[f"valve.{v}_length"], 0]], c)[:, 0]
    along = (center - tip) @ stem_axis(c)
    assert along == pytest.approx(np.full(721, s["rocker.pad_radius"]), abs=5e-4)
    across = np.linalg.norm((center - tip) - along[:, None] * stem_axis(c), axis=1)
    assert across.max() < s["valve.stem"] / 2  # the pad never runs off the stem tip
    assert np.linalg.norm(model.pose(f"retainer_{v}", CYCLE, c)[0] - tip, axis=1).max() < 1e-4


def test_cycle_closes_and_samples_are_even(model):
    assert len(model.times) == 721
    assert np.allclose(np.diff(model.times), model.times[-1] / 720, atol=1e-6)
    for part, c in model.nodes:
        (t0, q0), (t1, q1) = model.pose(part, 0, c), model.pose(part, 720, c)
        assert np.allclose(t0, t1, atol=1e-5)
        if part in ("pump_ring", "water_impeller", "water_pulley"):  # they end elsewhere but look the same. test_oiling.py and test_cooling.py check that
            continue
        assert abs(abs(q0 @ q1) - 1) < 1e-6, part


def test_halfway_between_samples_is_accurate(mech):
    whole = mech.poses(np.arange(721))
    half = mech.poses(np.arange(720) + 0.5)
    for part, pose in half.items():
        p = whole[part].position
        assert np.abs((p[1:] + p[:-1]) / 2 - pose.position).max() < 1e-4, part


@pytest.mark.parametrize("v", VALVES)
def test_springs_follow_their_valves(model, v):
    """One spring shape serves both valves, so the smaller lift must stop short of the full squeeze."""
    for c in CYLINDERS:
        node = model.node(f"spring_{v}", c)
        weight = model.tracks[node, "weights"].ravel()
        move = model.mesh_points(node, target=0)
        rest = model.points(f"spring_{v}", c)
        assert np.ptp(rest[:, 1]) == pytest.approx(1.800, abs=0.01)
        full = 1.800 - np.ptp((rest + move)[:, 1])
        assert np.abs(weight * full - lift(model, v, c)).max() < 0.01, c


@pytest.mark.parametrize("c", CYLINDERS)
def test_the_block_and_heads_line_up_with_the_piston(model, mech, c):
    """Placement is easy to lose in export. The bore, deck and gasket hole are found on the exported meshes."""
    s, axis = mech.spec, bore_axis(c)
    center = np.array([0, 0, bore_z(c)])
    side = "driver" if int(c) % 2 else "passenger"

    def seen(part):
        p = model.placed(part, 0, model.points(part)) - center
        along = p @ axis
        return along, np.linalg.norm(p - along[:, None] * axis, axis=1)

    along, away = seen("block")
    end = 9.240 - s["block.bore_length"]
    # Below the sleeve the same cut clips the webs beside it, so there the wall is only looked for above its end.
    wall = (np.abs(away - 3.898 / 2) < 1e-3) & (along > end - 1e-3)
    assert along[wall].max() == pytest.approx(9.240, abs=1e-3)
    assert along[wall].min() == pytest.approx(end, abs=1e-3)
    assert (np.abs(along[wall] - end) < 1e-3).sum() > 10  # a ring of points, not a stray one
    inside = (away < 3.898 / 2 - 1e-3) & (along > end)
    assert not inside.any()
    along, away = seen(f"gasket_{side}")
    assert (along.min(), along.max()) == pytest.approx((9.240, 9.240 + s["gasket.thickness"]), abs=1e-3)
    assert away.min() == pytest.approx(s["gasket.bore"] / 2, abs=1e-3)
    along, away = seen(f"head_{side}")
    assert along.min() == pytest.approx(9.240 + s["gasket.thickness"], abs=1e-3)
    head, up = model.placed(f"head_{side}", 0, model.points(f"head_{side}")), stem_axis(c)
    for v in VALVES:
        path = model.pose(f"valve_{v}", CYCLE, c)[0]
        from_valve = head - path[np.argmax(path @ up)]  # where it sits when closed
        height = from_valve @ up
        out = np.linalg.norm(from_valve - height[:, None] * up, axis=1)
        edge = s[f"valve.{v}_diameter"] / 2
        rim = edge - s["head.seat_inset"]
        ring = (np.abs(out - rim) < 1e-3) & (np.abs(height - (s["valve.margin"] + edge - rim)) < 1e-3)
        assert ring.sum() > 10, v  # the outer edge of this valve's own seat
    for part in ("piston", "rings"):
        solid = model.placed(part, slice(0, 721, 30), model.points(part, c), c) - center
        across = solid - (solid @ axis)[..., None] * axis
        assert np.linalg.norm(across, axis=-1).max() < 3.898 / 2  # stays inside the bore
