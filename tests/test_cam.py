"""Rolls a lifter wheel over every exported lobe. Does not use the lift curve."""

import numpy as np
import pytest

from conftest import rotate
from ls6 import kinematics, parts, spec
from ls6.export import NORMAL
from ls6.glb import METERS, mesh_shape

SETS = {"summit": (0.555, 0.551), "sdparts": (0.551, 0.547), "chevrolet": (0.550, 0.550)}
CRANK = np.arange(0, 720, 0.5)  # from the cylinder's own firing top center
ORDER = "18726543"


def outline(points):
    """The lobe's edge from its flat front face, as a dense closed polygon."""
    ring = points[points[:, 2] > points[:, 2].max() - 1e-4][:, :2]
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


def check(m, points, want, valve):
    """Lift and duration from a lobe turned as it stands at firing top center, its lifter toward +Y."""
    lift = roll(outline(points), m.roller_radius) - m.spec["cam.base_radius"] - m.roller_radius
    assert abs(np.median(lift)) < 2e-4  # base circle runs true
    opens = m.valve_lift(lift)
    assert opens.max() == pytest.approx(want, abs=0.002)
    opened, closed = crossing(CRANK, lift, 0.050, True), crossing(CRANK, lift, 0.050, False)
    assert closed - opened == pytest.approx({"intake": 204, "exhaust": 218}[valve], abs=0.5)
    assert np.abs(opens - m.valve_lift(m.lobe_lift(valve, CRANK))).max() < 0.002
    return (opened + closed) / 2


def check_centers(intake, exhaust):
    assert intake - 360 == pytest.approx(120, abs=0.5)
    assert 360 - exhaust == pytest.approx(115, abs=0.5)
    assert (intake - exhaust) / 2 == pytest.approx(117.5, abs=0.5)


@pytest.mark.parametrize("cylinder", "12345678")
def test_shipped_camshaft(model, mech, cylinder):
    """The lobe drawn over each lifter gives that valve its lift, duration and centerline."""
    fires, peaks = 90 * ORDER.index(cylinder), []
    lifts = SETS[mech.spec.raw["options"]["lift_set"]]
    for valve, want in zip(("intake", "exhaust"), lifts):
        lifter = model.pose(f"lifter_{valve}", fires, cylinder)[0]
        axis = lifter[:2] - model.pose("cam", fires)[0][:2]
        over = [(mesh, q, t) for mesh, q, t in model.pieces("cam") if abs(t[2] - lifter[2]) < 1e-4]
        assert len(over) == 1
        (mesh, q, t), turn = over[0], model.pose("cam", fires)[1]
        points = rotate(turn, rotate(q, model.mesh_points(mesh)) + t)
        x, y = axis / np.linalg.norm(axis)
        points = points @ np.array([[y, x, 0], [-x, y, 0], [0, 0, 1]])  # lifter toward +Y
        peaks.append(check(mech, points, want, valve))
    check_centers(*peaks)


@pytest.mark.parametrize("name", SETS)
def test_every_lift_set(name):
    m = kinematics.Mechanism(spec.load(options={"lift_set": name}))
    peaks = []
    for valve, want in zip(("intake", "exhaust"), SETS[name]):
        a = np.radians(m.peak_at[valve] / 2)
        points = mesh_shape(parts.lobe(m, valve), *NORMAL).points / METERS
        points = points @ np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
        peaks.append(check(m, points, want, valve))
    check_centers(*peaks)


@pytest.mark.parametrize("name", SETS)
def test_lobe_fits_through_cam_bearing(name):
    s = spec.load(options={"lift_set": name})
    tip = s["cam.base_radius"] + max(s["cam.intake_lobe_lift"], s["cam.exhaust_lobe_lift"])
    assert tip < s["cam.journal"] / 2
