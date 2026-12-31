"""Solids are sound, and published sizes survive into the exported mesh."""

import ast
from pathlib import Path

import numpy as np
import pytest

from ls6 import parts


@pytest.fixture(scope="module")
def shapes(mech):
    return parts.build(mech)


def test_every_shape_is_sound(shapes, mech):
    assert set(shapes) == set(mech.spec.raw["parts"])
    for name, shape in shapes.items():
        assert shape.is_valid, name
        if name in ("bore", "deck"):
            continue
        assert len(shape.solids()) == (4 if name == "piston" else 1), name  # three loose rings
        assert shape.volume > 0.05, name


def test_shapes_hold_no_numbers_of_their_own():
    """A proportion typed into the shape code would be an estimate that nobody can see."""
    tree = ast.parse(Path(parts.__file__).read_text(encoding="utf-8"))
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float) and not n.value.is_integer()}
    # The middle of an arc, comparison tolerances, and how far a drill runs past the surface.
    assert typed == {0.5, 1e-6, 1e-7, 0.05, 0.1}


def around(points, x=0.0, y=0.0):
    return np.hypot(points[:, 0] - x, points[:, 1] - y)


def test_crank_journals(model):
    p = model.points("crank")
    ends = p[np.abs(p[:, 2]) > p[:, 2].max() - 1e-4]
    assert 2 * around(ends).max() == pytest.approx(2.559, abs=1e-3)
    pin = p[np.abs(p[:, 2]) < 0.951 - 0.06 + 1e-4]  # between the fillets
    assert 2 * around(pin, y=1.811).max() == pytest.approx(2.100, abs=1e-3)


@pytest.mark.parametrize("v, head, length", [("intake", 2.000, 4.874), ("exhaust", 1.550, 4.923)])
def test_valves(model, v, head, length):
    p = model.points(f"valve_{v}")
    assert 2 * np.hypot(p[:, 0], p[:, 2]).max() == pytest.approx(head, abs=1e-3)
    assert np.ptp(p[:, 1]) == pytest.approx(length, abs=1e-4)


def test_wrist_pin_lifter_and_pushrod(model):
    assert 2 * around(model.points("pin")).max() == pytest.approx(0.945, abs=1e-3)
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
