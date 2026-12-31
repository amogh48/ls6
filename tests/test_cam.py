"""Rolls a lifter wheel over the exported lobe mesh. Does not use the lift curve."""

import numpy as np
import pytest

from ls6 import kinematics, parts, spec
from ls6.export import NORMAL
from ls6.glb import METERS, mesh_shape

SETS = {"summit": (0.555, 0.551), "sdparts": (0.551, 0.547), "chevrolet": (0.550, 0.550)}
CRANK = np.arange(0, 720, 0.5)


def outline(points, z):
    """The lobe's edge from its flat end face at height z, as a dense closed polygon."""
    ring = points[np.abs(points[:, 2] - z) < 1e-4][:, :2]
    ring = ring[np.hypot(*ring.T) > 0.70]
    ring = np.unique(np.round(ring, 7), axis=0)
    ring = ring[np.argsort(np.arctan2(ring[:, 1], ring[:, 0]))]
    after = np.roll(ring, -1, axis=0)
    t = np.linspace(0, 1, 12, endpoint=False)[:, None, None]
    return (ring + t * (after - ring)).reshape(-1, 2)


def roll(ring, roller):
    """Roller center height above the cam axis at each crank angle, lobe turning clockwise."""
    height = []
    for a in np.radians(CRANK / 2):
        x = np.cos(a) * ring[:, 0] + np.sin(a) * ring[:, 1]
        y = -np.sin(a) * ring[:, 0] + np.cos(a) * ring[:, 1]
        near = (np.abs(x) < roller) & (y > 0)
        height.append((y[near] + np.sqrt(roller**2 - x[near] ** 2)).max())
    return np.array(height)


def crossing(x, y, level, rising):
    s = np.sign(y - level)
    i = np.flatnonzero((s[:-1] < 0) & (s[1:] >= 0) if rising else (s[:-1] >= 0) & (s[1:] < 0))
    assert len(i) == 1
    i = i[0]
    return x[i] + (level - y[i]) / (y[i + 1] - y[i]) * (x[i + 1] - x[i])


@pytest.mark.parametrize("name", SETS)
def test_lift_duration_and_centerlines(name, request):
    m = kinematics.Mechanism(spec.load(options={"lift_set": name}))
    if name == m.spec.raw["options"]["lift_set"]:
        points = request.getfixturevalue("model").points("cam")  # the shipped file
    else:
        points = mesh_shape(parts.cam(m), *NORMAL).points / METERS
    peak_at = []
    for v, want, duration in zip(("intake", "exhaust"), SETS[name], (204, 218)):
        z = m.lifter_z[v] + m.spec["cam.lobe_width"] / 2
        lift = roll(outline(points, z), m.roller_radius)
        lift -= m.spec["cam.base_radius"] + m.roller_radius
        assert abs(np.median(lift)) < 2e-4  # base circle runs true
        valve = m.valve_lift(lift)
        assert valve.max() == pytest.approx(want, abs=0.002)
        opened, closed = crossing(CRANK, lift, 0.050, True), crossing(CRANK, lift, 0.050, False)
        assert closed - opened == pytest.approx(duration, abs=0.5)
        peak_at.append((opened + closed) / 2)
        assert np.abs(valve - m.valve_lift(m.lobe_lift(v, CRANK))).max() < 0.002
    intake, exhaust = peak_at
    assert intake - 360 == pytest.approx(120, abs=0.5)
    assert 360 - exhaust == pytest.approx(115, abs=0.5)
    assert (intake - exhaust) / 2 == pytest.approx(117.5, abs=0.5)


@pytest.mark.parametrize("name", SETS)
def test_lobe_fits_through_cam_bearing(name):
    s = spec.load(options={"lift_set": name})
    tip = s["cam.base_radius"] + max(s["cam.intake_lobe_lift"], s["cam.exhaust_lobe_lift"])
    assert tip < s["cam.journal"] / 2
