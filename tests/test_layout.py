"""The crank's shape follows from the firing order, and a layout that cannot work is refused."""

import copy
import tomllib

import numpy as np
import pytest

from ls6 import kinematics, layout, spec

RAW = tomllib.loads(spec.DATA_FILE.read_text(encoding="utf-8"))


def engine(**values):
    raw = copy.deepcopy(RAW)
    for key, value in values.items():
        raw["dims"]["layout"][key]["value"] = value
    return layout.Engine(kinematics.Mechanism(spec.resolve(raw, check=False)))


def test_throws_from_the_firing_order():
    """A cross-plane crank with its throws at 0, 90, 270 and 180 degrees, clockwise from the front."""
    throws = np.array(engine().throws)
    assert ((throws - throws[0]) % 360).tolist() == [0, 90, 270, 180]


def test_the_older_firing_order_fits_the_same_crank():
    """It swaps cylinders that fire 360 degrees apart, so only the cam differs. The crank cannot tell them apart."""
    assert engine(firing_order="1-8-4-3-6-5-7-2").throws == engine().throws


@pytest.mark.parametrize(
    "values",
    [
        {"rotation": "counterclockwise"},
        {"firing_order": "1-2-3-4-5-6-7-8"},
        {"driver_side": "1-3-7-5"},
    ],
    ids=["rotation", "in-turn", "numbering"],
)
def test_rods_that_cannot_share_a_journal_are_refused(values):
    with pytest.raises(spec.SpecError, match="share a rod journal"):
        engine(**values)


@pytest.mark.parametrize(
    "values, message",
    [
        ({"firing_order": "1-8-7-2-6-5-4-4"}, "every cylinder once"),
        ({"passenger_side": "2-4-6"}, "every cylinder once"),
        ({"firing_order": "8-7-2-6-5-4-3-1"}, "about to fire"),
        ({"passenger_valves": "intake-exhaust"}, "reverse"),
    ],
    ids=["repeat", "short-side", "start", "valves"],
)
def test_other_mistakes_are_refused(values, message):
    with pytest.raises(spec.SpecError, match=message):
        engine(**values)


def test_only_the_rod_and_pin_depend_on_the_direction(mech):
    """The far bank sees the crank turn backward. Reversed or not, everything else moves the same."""
    crank = np.arange(720)
    e = layout.Engine(mech)
    far = next(c for c in e.cylinders if c.far)
    own = (crank - far.fires) % 720
    turned = mech.poses(-own % 720)
    symmetric = {"piston", "rings"}
    for part in ("rod", "pin"):
        assert np.abs(turned[part].rotation - mech.poses(own)[part].rotation).max() > 0.05
        assert e.reversed(part, far) and not e.reversed(part, e.cylinders[0])
    for part in symmetric:
        assert np.allclose(turned[part].position, mech.poses(own)[part].position, atol=1e-12)
