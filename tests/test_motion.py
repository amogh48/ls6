"""Displacement, top center and joints, measured from the exported GLB."""

import math

import numpy as np
import pytest

BORE_AXIS = np.array([math.sin(math.radians(45)), math.cos(math.radians(45)), 0.0])
STEM = np.array([math.sin(math.radians(30)), math.cos(math.radians(30)), 0.0])
SAMPLES = range(0, 721)


def test_displacement_from_measured_stroke(model, mech):
    height = [model.pose("piston", c)[0] @ BORE_AXIS for c in SAMPLES]
    stroke = max(height) - min(height)
    assert stroke == pytest.approx(3.622, abs=1e-4)
    total = math.pi / 4 * mech.spec["block.bore"] ** 2 * stroke * mech.spec["block.cylinders"]
    assert total == pytest.approx(345.8, abs=0.05)
    assert round(total) == 346


@pytest.mark.parametrize("crank", [0, 360, 720])
def test_piston_above_deck_at_top_center(model, crank):
    crown = model.placed("piston", crank, model.points("piston")) @ BORE_AXIS
    assert crown.max() - 9.240 == pytest.approx(0.008, abs=5e-4)


def test_piston_peaks_at_top_center_only(model):
    height = np.array([model.pose("piston", c)[0] @ BORE_AXIS for c in SAMPLES])
    assert set(np.flatnonzero(height > height.max() - 1e-5)) == {0, 360, 720}


def test_compression_height_against_independent_figure(mech):
    assert mech.spec["piston.compression_height"] == pytest.approx(1.338, abs=1.0001e-3)


def test_crank_turns_clockwise_from_the_front(model):
    # From the front, +X is right and +Y is up. After top center the pin moves to +X, down.
    before, after = (model.pose("rod", c)[0] for c in (0, 10))
    assert np.cross(before, after)[2] < 0
    assert np.linalg.norm(before[:2]) == pytest.approx(1.811, abs=1e-5)


def test_rod_and_pin_joints_stay_closed(model):
    for c in SAMPLES:
        journal = model.placed("crank", c, [[0, 1.811, 0]])[0]
        big_end, small_end = model.placed("rod", c, [[0, 0, 0], [0, 6.098, 0]])
        assert np.linalg.norm((journal - big_end)[:2]) < 2e-4
        assert np.linalg.norm(small_end - model.pose("piston", c)[0]) < 2e-4
        assert np.linalg.norm(small_end - model.pose("pin", c)[0]) < 2e-4


@pytest.mark.parametrize("v", ["intake", "exhaust"])
def test_valvetrain_joints_stay_closed(model, mech, v):
    """Each touching pair is checked from GLB poses: no gap, no overlap, at every degree."""
    s = mech.spec
    ball = np.array([-(s["rocker.ball_inboard"] - s["rocker.pivot_inboard"]), -s["rocker.ball_below_pivot"], 0])
    pad = np.array([s["rocker.pivot_inboard"] - s["rocker.pad_inboard"], s["rocker.pad_above_deck"] - s["rocker.pivot_above_deck"], 0])
    length = s[f"valve.{v}_length"]
    side = []
    for c in SAMPLES:
        low, high = model.placed(f"pushrod_{v}", c, [[0, 0, 0], [0, s["pushrod.center_distance"], 0]])
        assert np.linalg.norm(low - model.pose(f"lifter_{v}", c)[0]) < 5e-4
        cup, center = model.placed(f"rocker_{v}", c, [ball, pad])
        assert np.linalg.norm(high - cup) < 5e-4
        tip = model.placed(f"valve_{v}", c, [[0, length, 0]])[0]
        assert (center - tip) @ STEM == pytest.approx(s["rocker.pad_radius"], abs=5e-4)
        side.append(np.linalg.norm((center - tip) - ((center - tip) @ STEM) * STEM))
    assert max(side) < s["valve.stem"] / 2  # the pad never runs off the stem tip


def test_cycle_closes_and_samples_are_even(model):
    assert len(model.times) == 721
    assert np.allclose(np.diff(model.times), model.times[-1] / 720, atol=1e-6)
    for part in model.nodes:
        (t0, q0), (t1, q1) = model.pose(part, 0), model.pose(part, 720)
        assert np.allclose(t0, t1, atol=1e-5)
        assert abs(abs(q0 @ q1) - 1) < 1e-6


def test_halfway_between_samples_is_accurate(mech):
    whole = mech.poses(np.arange(721))
    half = mech.poses(np.arange(720) + 0.5)
    for part, pose in half.items():
        p = whole[part].position
        assert np.abs((p[1:] + p[:-1]) / 2 - pose.position).max() < 1e-4, part


def test_spring_morph_reaches_both_ends(model, mech):
    for v in ("intake", "exhaust"):
        node = model.nodes[f"spring_{v}"]
        weight = model.tracks[node, "weights"].ravel()
        assert weight.min() == 0 and weight.max() == pytest.approx(1, abs=1e-4)
        prim = model.doc["meshes"][model.doc["nodes"][node]["mesh"]]["primitives"][0]
        move = model.read(prim["targets"][0]["POSITION"]).astype(float) / 0.0254
        rest = model.points(f"spring_{v}")
        lift = mech.spec[f"cam.{v}_valve_lift"]
        assert np.ptp(rest[:, 1]) == pytest.approx(1.800, abs=0.01)
        assert np.ptp((rest + move)[:, 1]) == pytest.approx(1.800 - lift, abs=0.01)


def test_reference_surfaces_line_up_with_the_piston(model, mech):
    """Placement is easy to lose in export, and nothing else touches these two parts."""
    s = mech.spec
    center = np.array([0, 0, s["block.bank_offset"] / 2])
    wall = model.placed("bore", 0, model.points("bore")) - center
    along = wall @ BORE_AXIS
    assert np.allclose(np.linalg.norm(wall - along[:, None] * BORE_AXIS, axis=1), 3.898 / 2, atol=1e-3)
    assert along.max() == pytest.approx(9.240, abs=1e-3)
    assert along.min() == pytest.approx(9.240 - s["block.bore_length"], abs=1e-3)
    plate = model.placed("deck", 0, model.points("deck")) - center
    assert np.allclose(plate @ BORE_AXIS, 9.240, atol=1e-3)
    plate = plate - (plate @ BORE_AXIS)[:, None] * BORE_AXIS
    assert np.linalg.norm(plate, axis=1).min() == pytest.approx(3.898 / 2, abs=1e-3)  # the hole
    for c in range(0, 721, 30):  # the piston stays inside the bore
        skirt = model.placed("piston", c, model.points("piston")) - center
        across = skirt - (skirt @ BORE_AXIS)[:, None] * BORE_AXIS
        assert np.linalg.norm(across, axis=1).max() < 3.898 / 2
