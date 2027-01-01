"""Solids are sound, and published sizes survive into the exported mesh."""

import ast
from pathlib import Path

import build123d as b
import numpy as np
import pytest

from ls6 import block, castings, closeout, cooling, covers, ends, oiling, parts, solids, timing
from ls6.export import shapes_of
from ls6.layout import Engine


@pytest.fixture(scope="module")
def shapes(mech):
    return {name: parts.make(mech, name) for name in parts.MAKERS}


def test_every_shape_is_sound(shapes, mech):
    engine = Engine(mech)
    used = {shape for part in mech.spec.raw["parts"] for shape in shapes_of(engine, part)}
    assert set(shapes) == used
    for name, shape in shapes.items():
        assert shape.is_valid, name
        assert len(shape.solids()) == {"rings": 3, "cover_lettering": len("CORVETTE")}.get(name, 1), name
        assert shape.volume > (0.03 if name.startswith(("link_", "tray_nut")) else 0.05), name  # a chain link weighs 4 grams, and so does the smallest nut


def test_rings_are_loose_in_their_grooves(shapes, mech):
    """Three rings, each with the side clearance above and below, and clear of the bore."""
    s = mech.spec
    solids = sorted(shapes["rings"].solids(), key=lambda r: -r.bounding_box().max.Y)
    heights = [r.bounding_box().size.Y for r in solids]
    want = [s["piston.compression_ring"], s["piston.compression_ring"], s["piston.oil_ring"]]
    assert heights == pytest.approx(want, abs=1e-6)
    for ring in solids:
        assert ring.bounding_box().size.X == pytest.approx(s["piston.ring_diameter"], abs=1e-5)
        assert s["piston.ring_diameter"] < s["block.bore"]
        slack = s["piston.ring_side_clearance"]
        inside = ring.bounding_box()
        for move, touches in ((0.5 * slack, False), (1.5 * slack, True)):
            for way in (1, -1):
                shared = shapes["piston"].intersect(ring.moved(b.Location((0, way * move, 0))))
                pieces = [] if shared is None else shared if isinstance(shared, (list, tuple)) else [shared]
                volume = sum(x.volume for piece in pieces for x in piece.solids())
                assert (volume > 1e-6) == touches, (inside.max.Y, way * move)


def test_the_block_has_eight_open_bores(shapes, mech):
    """The driver side's are further forward."""
    s = mech.spec
    for k in range(8):
        side, z = 1 - 2 * (k % 2), (1 - 2 * (k % 2)) * 0.9488 / 2 - 4.4 * (k // 2)
        up, out = np.array([side, 1, 0]) * np.sqrt(0.5), np.array([side, -1, 0]) * np.sqrt(0.5)
        for turn in range(0, 360, 30):
            round_ = np.cos(np.radians(turn)) * out + [0, 0, np.sin(np.radians(turn))]
            at = lambda r: b.Vector(*(8.24 * up + [0, 0, z] + r * round_))  # noqa: B023, E731
            assert not shapes["block"].is_inside(at(s["block.bore"] / 2 - 0.001))
            assert shapes["block"].is_inside(at(s["block.bore"] / 2 + 0.001))


@pytest.mark.parametrize("module", [parts, castings, block, closeout, cooling, covers, ends, oiling, timing, solids], ids=lambda m: m.__name__)
def test_shapes_hold_no_numbers_of_their_own(module):
    """A proportion typed into the shape code would be an estimate that nobody can see."""
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float) and not n.value.is_integer()}
    # The middle of an arc, comparison tolerances, and how far a drill runs past the surface.
    assert typed <= {0.5, 1e-6, 1e-7, 0.05, 0.1} | ({castings.MM} if module is castings else set())


def around(points, x=0.0, y=0.0):
    return np.hypot(points[:, 0] - x, points[:, 1] - y)


def test_crank_journals(model):
    """Five main journals on the axis, and four rod journals at the angles the firing order needs."""
    p = model.placed("crank", 0, model.points("crank"))
    for k in range(5):
        away = np.abs(p[:, 2] - (2.2 - 4.4 * k))
        main = p[(away < 0.905 / 2 + 1e-4) & (np.abs(2 * around(p) - 2.559) < 1e-3)]
        assert np.ptp(main[:, 2]) == pytest.approx(0.905, abs=1e-3)
        turn = np.sort(np.degrees(np.arctan2(main[:, 1], main[:, 0])))
        assert np.diff(np.r_[turn, turn[0] + 360]).max() < 30  # round all the way
        assert (2 * around(p[away < 0.905 / 2 - 1e-3]) < 2.560).all()  # nothing wider between the webs
    for k, clockwise in enumerate((0, 90, 270, 180)):
        angle = np.radians(45 + clockwise)
        pin = p[np.abs(p[:, 2] + 4.4 * k) < 0.951 - 0.06 + 1e-4]  # between the fillets
        assert 2 * around(pin, 1.811 * np.sin(angle), 1.811 * np.cos(angle)).max() == pytest.approx(2.100, abs=1e-3)


def test_cam_journals(model, mech):
    p = model.points("cam")
    for k in range(5):
        journal = p[np.abs(p[:, 2] - (2.2 - 4.4 * k)) < mech.spec["cam.journal_width"] / 2 + 1e-4]
        assert 2 * around(journal).max() == pytest.approx(mech.spec["cam.journal"], abs=1e-3)


@pytest.mark.parametrize("v, head, length", [("intake", 2.000, 4.874), ("exhaust", 1.550, 4.923)])
def test_valves(model, v, head, length):
    p = model.points(f"valve_{v}")
    assert 2 * np.hypot(p[:, 0], p[:, 2]).max() == pytest.approx(head, abs=1e-3)
    assert np.ptp(p[:, 1]) == pytest.approx(length, abs=1e-4)


def test_wrist_pin_lifter_and_pushrod(model):
    assert 2 * around(model.points("pin")).max() == pytest.approx(0.9449, abs=5e-4)
    p = model.points("lifter_intake")
    assert 2 * np.hypot(p[:, 0], p[:, 2]).max() == pytest.approx(0.842, abs=1e-3)
    p = model.points("pushrod_intake")
    low = p[p[:, 1] < 0.05]
    assert 2 * np.linalg.norm(low[np.hypot(low[:, 0], low[:, 2]) > 0.051], axis=1).max() == pytest.approx(0.3125, abs=1e-3)


def test_rocker_socket_and_pad(model, mech):
    """The rocker's contact surfaces, found on its mesh without the code that placed them."""
    s = mech.spec
    p = model.points("rocker_intake")
    ball = [-(s["rocker.ball_inboard"] - s["rocker.pivot_inboard"]), -s["rocker.ball_below_pivot"], 0]
    assert np.linalg.norm(p - ball, axis=1).min() == pytest.approx(0.3125 / 2, abs=1e-3)
    pad = (s["rocker.pivot_inboard"] - s["rocker.pad_inboard"], s["rocker.pad_above_deck"] - s["rocker.pivot_above_deck"])
    tip = p[(p[:, 0] > pad[0] - 0.1) & (p[:, 1] < pad[1] - 0.3)]
    assert around(tip, *pad).max() == pytest.approx(0.350, abs=1e-3)
