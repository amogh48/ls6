"""Balancer, crank ends, sensor wheel, flywheel and starter, measured from the exported GLB."""

import build123d as b
import numpy as np
import pytest

from ls6 import ends, layout, parts

IRON, STEEL = 7.1 / 453.59 * 2.54**3, 7.85 / 453.59 * 2.54**3  # pounds per cubic inch, from grams per cc


def across(points):
    return 2 * np.hypot(points[:, 0], points[:, 1])


def bunches(values, gap):
    """The middle of each group of values that lie closer together than `gap`."""
    values = np.sort(values)
    return np.array([(v.min() + v.max()) / 2 for v in np.split(values, np.flatnonzero(np.diff(values) > gap) + 1)])


@pytest.fixture(scope="module")
def block_front(model):
    """The flat face around the timing chain."""
    p = model.points("block")
    face = p[(np.abs(p[:, 0]) < 3) & (p[:, 1] < 2.5)]
    return face[:, 2].max()


@pytest.fixture(scope="module")
def ring(model, mech):
    """The outer ring alone."""
    p = model.points("balancer")
    return p[across(p) > mech.spec["balancer.ring"] - 1e-3]


def test_balancer_is_the_corvette_one(model, mech, ring, block_front):
    """ICT Billet's figures for the Corvette. Its Camaro and truck balancers sit further forward."""
    d = across(ring)
    deep = 2 * mech.spec["balancer.groove_depth"]
    six, four = (bunches(ring[np.abs(d - (outside - deep)) < 2e-3][:, 2], 0.05) for outside in (7.33, 7.07))
    assert d.max() == pytest.approx(7.33, abs=1e-3)
    assert d[ring[:, 2] < four[-1]].max() == pytest.approx(7.07, abs=1e-3)
    assert (len(six), len(four)) == (6, 4)
    for spots in (six, four):
        assert np.allclose(np.diff(spots), 3.56 / 25.4, atol=1e-3)
    assert six[0] - block_front == pytest.approx(3.27, abs=2e-3)
    assert four[0] - block_front == pytest.approx(1.93, abs=2e-3)
    seat = model.pieces("crank_bolt")[0][2][2] if len(model.pieces("crank_bolt")) > 1 else model.motion("crank_bolt")[0][0][2]
    assert ring[:, 2].max() - bolt_seat(model) == pytest.approx(1.40, abs=2e-3), seat


def bolt_seat(model):
    """Under the crank bolt's head: the rear of everything wider than its threads."""
    p = model.points("crank_bolt")
    return p[across(p) > 1.8][:, 2].min()


def test_crank_snout_and_everything_clamped_on_it(model, mech):
    p = model.points("crank")
    snout = p[p[:, 2] > 4.2]
    assert across(snout).max() == pytest.approx(1.480, abs=1e-3)
    assert 0.094 < bolt_seat(model) - p[:, 2].max() < 0.176  # as the balancer's maker says
    shoulder = p[np.abs(across(p) - 2.559) < 1e-3][:, 2].max()
    sprocket, balancer = model.points("crank_sprocket"), model.points("balancer")
    hub = balancer[across(balancer) < 2.31]
    assert sprocket[:, 2].min() == pytest.approx(shoulder, abs=1e-3)
    assert hub[:, 2].min() == pytest.approx(sprocket[:, 2].max(), abs=1e-3)
    assert hub[:, 2].max() == pytest.approx(bolt_seat(model), abs=1e-3)
    for part in (sprocket, hub):
        assert across(part).min() == pytest.approx(1.480, abs=1e-3)  # a hole the size of the snout
    bolt = model.points("crank_bolt")
    assert bolt_seat(model) - bolt[:, 2].min() == pytest.approx(105 / 25.4, abs=1e-3)


def test_cam_sprocket_sits_on_the_cam(model):
    cam, sprocket = model.points("cam"), model.points("cam_sprocket")
    assert sprocket[:, 2].min() == pytest.approx(cam[:, 2].max(), abs=1e-3)


def test_sprocket_teeth_are_in_line(model, mech):
    """Both sprockets and the chain share one plane."""
    s, middles = mech.spec, []
    for which, count in (("crank", 22), ("cam", 44)):
        p = model.points(f"{which}_sprocket")
        teeth = p[across(p) > s["chain.pitch"] / np.sin(np.pi / count)]
        middles.append((teeth[:, 2].min() + teeth[:, 2].max()) / 2)
    chain = model.points("chain")[:, 2]
    assert middles == pytest.approx([(chain.min() + chain.max()) / 2] * 2, abs=1e-3)


def test_crank_flange(model, mech):
    p, block = model.points("crank"), model.points("block")
    rear = p[p[:, 2] < -16.2]
    face = rear[across(rear) > 3][:, 2].min()
    assert across(rear).max() == pytest.approx(98 / 25.4, abs=1e-3)
    assert block[:, 2].min() - face == pytest.approx(0.28125, abs=1e-3)
    wheel = model.points("flywheel")
    assert wheel[:, 2].max() == pytest.approx(face, abs=1e-3)
    assert across(wheel).min() == pytest.approx(mech.spec["crank.pilot_boss"] + mech.spec["flywheel.center_gap"], abs=2e-3)
    bolts = np.array([t for _, _, t in model.pieces("flywheel_bolts")])
    assert len(bolts) == 6 and np.allclose(across(bolts), 3.110)


def test_sensor_wheel_has_two_rows_that_fill_each_others_gaps(mech):
    """Scanned the way a sensor would see it, a quarter of a degree at a time."""
    s, wheel = mech.spec, parts.make(mech, "reluctor")
    r, row = s["reluctor.outside"] / 2 - s["reluctor.tooth"] / 2, s["reluctor.row"] / 2
    turn = np.arange(0.125, 360, 0.25)
    seen = [np.array([wheel.is_inside(b.Vector(r * np.cos(a), r * np.sin(a), z)) for a in np.radians(turn)]) for z in (row, s["reluctor.width"] - row)]
    assert np.array_equal(seen[0], ~seen[1])
    for on in seen:
        rises = np.flatnonzero(on & ~np.roll(on, 1))
        falls = np.flatnonzero(~on & np.roll(on, 1))
        assert len(rises) == len(falls) == 24
        widths = sorted({round(((falls[falls > k].min() if (falls > k).any() else falls.min() + 1440) - k) / 4) for k in rises})
        assert widths == [3, 12]
    one = seen[1]
    falls = np.flatnonzero(~one & np.roll(one, 1)) / 4
    assert np.allclose(np.diff(falls), 15)  # the edge the engine computer counts


def test_sensor_wheel_can_be_fitted(model):
    """It goes on from the rear, over the crank flange."""
    crank, wheel = model.points("crank"), model.points("reluctor")
    assert across(wheel).min() > across(crank[crank[:, 2] < -16.2]).max() + 0.02


def count_teeth(points, tip):
    turn = np.degrees(np.arctan2(points[:, 1], points[:, 0]))[np.abs(across(points) - tip) < 1e-3] % 360
    turn = np.sort(turn)
    return int((np.diff(np.r_[turn, turn[0] + 360]) > 1.05).sum())


def test_flywheel_and_ring_gear(model, mech):
    p = model.points("flywheel")
    d = across(p)
    assert d.max() == pytest.approx(14.125, abs=2e-3)
    turn = np.sort(np.degrees(np.arctan2(p[:, 1], p[:, 0]))[np.abs(d - d.max()) < 1e-3] % 360)
    gaps = np.diff(np.r_[turn, turn[0] + 360])
    assert (gaps > 360 / 168 / 2).sum() == 168
    weight = parts.make(mech, "flywheel").volume * IRON + parts.make(mech, "ring_gear").volume * STEEL
    assert weight == pytest.approx(24.4, abs=0.1)


def test_starter_is_low_on_the_passenger_side_at_the_rear(model, mech):
    p, block = model.points("starter"), model.points("block")
    axis = model.pieces("starter")[1][2]
    assert axis[0] < -mech.spec["block.skirt_half_width"] and axis[1] < 0
    assert np.hypot(axis[0], axis[1]) == pytest.approx((168 + 11) / 24, abs=1e-4)
    assert block[:, 2].min() - 0.5 < p[:, 2].min() < block[:, 2].min() + 0.5
    assert np.ptp(p[:, 2]) == pytest.approx(237 / 25.4, abs=1e-3)


def test_pinion_rests_clear_and_would_mesh(mech):
    """At rest it is ahead of the ring gear. Slid back it rolls through a whole tooth freely, and any closer it would jam."""
    s, engine = mech.spec, layout.Engine(mech)
    (_, piece), gear = engine.pieces("starter"), parts.make(mech, "ring_gear")
    pinion = parts.make(mech, "pinion")
    rest = pinion.bounding_box().min.Z - gear.bounding_box().max.Z
    assert rest == pytest.approx(s["starter.rest_gap"], abs=1e-6)
    x, y = piece.position[:2]
    toward = np.degrees(np.arctan2(y, x)) - 90  # a ring gear tooth points up its own frame
    slot = 360 / 168

    def shared(closer, roll):
        put = b.Pos(x * (1 - closer), y * (1 - closer), -rest - 0.3)
        # Before rolling, a pinion tooth points at the crank, into the gap beside the ring gear's tooth.
        placed = put * b.Rot(0, 0, toward + 180 - roll * 360 / 11) * pinion
        found = placed.intersect(b.Rot(0, 0, toward + slot * (1 / 2 + roll)) * gear)
        return 0.0 if found is None else sum(k.volume for k in (found if isinstance(found, (list, tuple)) else [found]))

    assert max(shared(0, roll) for roll in np.arange(0, 1, 0.125)) < 1e-9
    assert shared(0.1 / np.hypot(x, y), 0) > 1e-4


def test_the_last_side_bolt_is_not_behind_the_starter_pad(model, mech):
    """The pad holds the starter up, but a wrench still has to reach the main cap's side bolt."""
    pad_front = ends.block_rear(mech) + mech.spec["starter.pad_length"]
    bolts = [t for _, _, t in model.pieces("side_bolts_passenger")]
    last = min(t[2] for t in bolts)
    assert last - mech.spec["main_cap.side_flange"] / 2 > pad_front + 0.05
