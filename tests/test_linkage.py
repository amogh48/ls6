"""Rebuilds the closed-valve linkage from the numbers printed in the rocker report."""

import math
import tomllib

import numpy as np
import pytest

from ls6 import kinematics, report, spec

ROOT = spec.ROOT
BALL_RADIUS = 0.3125 / 2


def table(text):
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 4 and "->" in cells[1] or len(cells) == 4 and "above" in cells[1] or len(cells) == 4 and "below" in cells[1] or len(cells) == 4 and "measured" in cells[1]:
            try:
                rows[cells[0]] = [float(x) for x in cells[2].split("/")]
            except ValueError:
                continue
    return rows


def rebuild(t):
    """Ball center distance, listed length and both arms, from printed numbers only."""
    c45 = math.sqrt(0.5)
    cam = t["Cam to crank"][0] * c45
    deck = t["Deck height"][0]
    pivot_up, pivot_in = t["Pivot"]
    below, ball_in = t["Upper ball center"]
    low = (cam + t["Base circle radius"][0] + t["Lifter seat height"][0], cam, 0.0)
    high = (deck + pivot_up - below, ball_in, t["Fore-aft offset"][0])
    centers = math.dist(low, high)
    pad_up, pad_in = t["Pad center"]
    return {
        "centers": centers,
        "length": centers + 2 * t["Length measuring point"][0],
        "pushrod arm": math.hypot(below, ball_in - pivot_in),
        "valve arm": math.hypot(pivot_up - pad_up, pivot_in - pad_in),
    }


COMMITTED = (ROOT / "reports" / "rocker.md").read_text(encoding="utf-8")


def report_text(convention):
    if convention == spec.load().options["pushrod_length"]:
        return COMMITTED
    options = {"pushrod_length": convention}
    return report.rocker_report(kinematics.Mechanism(spec.load(options=options)))


@pytest.mark.parametrize("convention, centers", [("gauge", 7.1056), ("overall", 7.0725)])
def test_report_closes(convention, centers):
    t = table(report_text(convention))
    got = rebuild(t)
    assert got["centers"] == pytest.approx(centers, abs=0.002)
    assert got["centers"] == pytest.approx(t["Pushrod ball centers"][0], abs=0.002)
    assert got["length"] == pytest.approx(7.385, abs=0.002)
    assert got["pushrod arm"] == pytest.approx(t["Pushrod-side arm"][0], abs=0.002)
    assert got["valve arm"] == pytest.approx(t["Valve-side arm"][0], abs=0.002)


@pytest.mark.parametrize("valve", ["Intake", "Exhaust"])
def test_valve_side_closes(valve):
    t = table(report_text("gauge"))
    up, inboard = t[f"{valve} valve face"]
    reach = t[f"{valve} valve length"][0] + t["Pad radius"][0]
    tilt = math.radians(15)
    assert up + reach * math.cos(tilt) == pytest.approx(t["Pad center"][0], abs=0.002)
    assert inboard + reach * math.sin(tilt) == pytest.approx(t["Pad center"][1], abs=0.002)


@pytest.mark.parametrize("row, column", [("Lifter seat height", 0), ("Upper ball center", 0)])
def test_mixing_ball_center_and_tip_is_caught(row, column):
    """The mistake in the first draft of this table: one end off by a ball radius."""
    t = table(report_text("gauge"))
    t[row][column] -= BALL_RADIUS
    assert abs(rebuild(t)["length"] - 7.385) > 0.1


def test_committed_report_is_current(mech):
    assert COMMITTED == report.rocker_report(mech)


def test_ratio_through_the_lift(mech):
    x = np.linspace(0.001, mech.spec["cam.intake_lobe_lift"], 200)
    assert np.abs(mech.ratio(x) - 1.700).max() < 0.005


@pytest.mark.parametrize("name", ["summit", "sdparts", "chevrolet"])
def test_one_rocker_serves_every_lift_set(name):
    m = kinematics.Mechanism(spec.load(options={"lift_set": name}))
    for v in ("intake", "exhaust"):
        got = m.valve_lift(m.spec[f"cam.{v}_lobe_lift"])[0]
        assert got == pytest.approx(m.spec[f"cam.{v}_valve_lift"], abs=0.002)


def test_pushrod_arm_is_the_solved_value():
    raw = tomllib.loads(spec.DATA_FILE.read_text(encoding="utf-8"))
    assert kinematics.solve_pushrod_arm(raw) == pytest.approx(
        raw["dims"]["rocker"]["pushrod_arm"]["value"], abs=1e-4
    )
