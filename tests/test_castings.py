"""The heads and block, measured from the finished shapes rather than from the numbers that made them."""

import math

import build123d as b
import numpy as np
import pytest

from ls6 import block, castings, collide, layout, parts
from ls6.kinematics import VALVES
from ls6.solids import box, rod_y

CC = 16.387064  # per cubic inch
DECK, BORE = 9.240, 3.898


@pytest.fixture(scope="module")
def solids(mech):
    return {name: parts.make(mech, name) for name in ("head", "gasket", "block", "main_cap")}


@pytest.fixture(scope="module")
def hollows(mech, solids):
    """The air in one cylinder's part of the head, with both valves shut and a plug in the plug hole."""
    s = mech.spec
    low = DECK + s["gasket.thickness"]
    lump = box(-s["head.intake_face"], s["head.exhaust_face"], low, DECK + s["head.height"], 4.4) - solids["head"]
    for v in VALVES:
        shut = castings.valve_frame(mech, v, 0) * b.Pos(0, collide.TOUCH, 0)  # pressed onto its seat
        guide = rod_y((s["valve.stem"] + s["head.guide_clearance"]) / 2 + collide.TOUCH, s[f"head.{v}_guide_start"], 6)
        lump -= [castings.on_deck(mech, shut * x) for x in (parts.make(mech, f"valve_{v}"), guide)]
    turn = math.radians(s["head.plug_angle"])
    seat = b.Plane(origin=(s["head.plug_x"], DECK + s["head.plug_height"], s["head.plug_z"]), x_dir=(0, 0, 1), z_dir=(math.cos(turn), math.sin(turn), 0))
    lump -= seat * b.Pos(0, 0, 2) * b.Cylinder(s["head.plug_thread"] / 2 + collide.TOUCH, 4)
    return lump.solids()


def cc_at(hollows, point):
    found = [h for h in hollows if h.is_inside(b.Vector(*point))]
    assert len(found) == 1, point
    return found[0].volume * CC


def runner(mech, v):
    """Just inside the middle of a port's opening."""
    s = mech.spec
    x = -s["head.intake_face"] + 0.05 if v == "intake" else s["head.exhaust_face"] - 0.05
    return x, DECK + s[f"head.{v}_port_height"], s[f"head.{v}_port_z"]


def test_chamber_volume_and_compression_ratio(mech, hollows):
    s = mech.spec
    chamber = cc_at(hollows, (0, DECK + s["gasket.thickness"] + 0.05, 0))
    assert chamber == pytest.approx(s["head.chamber_volume"], rel=0.01)
    area = lambda d: math.pi / 4 * d * d * CC  # noqa: E731
    swept = area(BORE) * 3.622
    left = chamber + area(s["gasket.bore"]) * s["gasket.thickness"] - area(s["piston.diameter"]) * s["piston.tdc_protrusion"]
    ratio = (swept + left) / left
    print(f"chamber {chamber:.2f} cc, compression {ratio:.3f}")
    assert round(ratio, 1) in (10.5, 10.6), ratio  # published: 10.5


@pytest.mark.parametrize("v", VALVES)
def test_runner_volume(mech, hollows, v):
    volume = cc_at(hollows, runner(mech, v))
    print(f"{v} runner {volume:.1f} cc")
    assert volume == pytest.approx(mech.spec[f"head.{v}_runner"], rel=0.01)


def solid_around(shape, center, axis, radius):
    """Whether metal surrounds a point on a hole's axis, on every side."""
    axis = np.asarray(axis, float)
    side = np.cross(axis, (0, 0, 1) if abs(axis[2]) < 0.9 else (1, 0, 0))
    side /= np.linalg.norm(side)
    across = np.cross(axis, side)
    spots = [np.asarray(center) + radius * (math.cos(a) * side + math.sin(a) * across) for a in np.radians(range(0, 360, 45))]
    return all(shape.is_inside(b.Vector(*p)) for p in spots)


# Every bolt here is a length the fastener table gives, in millimeters.
COVER_BOLTS = {"cam_plate_bolts": 25, "chain_damper_bolts": 35, "front_cover_bolts": 30, "rear_cover_bolts": 25, "valley_cover_bolts": 30,
               "lifter_tray_bolts_driver": 20, "lifter_tray_bolts_passenger": 20}


def bolts_in_the_block(mech):
    """Every bolt that ends in the block: name, where its head sits, which way it points, diameter, length."""
    engine, s = layout.Engine(mech), mech.spec
    for part in ("head_bolts_driver", "head_bolts_passenger", "cap_bolts", *COVER_BOLTS):
        for piece in engine.pieces(part):
            down = -layout.matrices(piece.rotation)[0][:, 1]
            if part in COVER_BOLTS:
                size, length = (s[f"{piece.shape.removesuffix('_bolt')}.bolt_{k}"] / 25.4 for k in ("size", "length"))
            else:
                size, length = (block._cap_bolt if part == "cap_bolts" else block._bolt)(mech, piece.shape)
            yield f"{part} {piece.where} ({piece.shape})", piece.position, down, size, length


def test_bolts_reach_thread_without_hitting_bottom(mech, solids):
    """At the published lengths, each has at least its own diameter of thread and empty hole past its end."""
    seen = 0
    for name, head, down, size, length in bolts_in_the_block(mech):
        end = head + down * length
        assert not solids["block"].is_inside(b.Vector(*(end + 0.05 * down))), f"{name} bottoms out"
        held = [solid_around(solids["block"], end - down * back, down, size / 2 + 0.03) for back in np.linspace(0.02, size, 6)]
        assert all(held), f"{name} {held}"
        seen += 1
    assert seen == 2 * 15 + 20 + (4 + 2 + 8 + 8 + 10 + 4)


def test_cover_bolts_are_the_listed_lengths(mech):
    for part, long in COVER_BOLTS.items():
        shape = layout.Engine(mech).pieces(part)[0].shape
        assert parts.make(mech, shape).bounding_box().min.Y * -25.4 == pytest.approx(long, abs=1e-3), part


def test_published_bolt_counts_and_lengths(mech):
    """Eight long, two short and five small per head. Lengths are the maker's, in millimeters."""
    engine = layout.Engine(mech)
    shapes = [p.shape for p in engine.pieces("head_bolts_driver")]
    assert [shapes.count(f"head_bolt_{k}") for k in ("long", "short", "edge")] == [8, 2, 5]
    lengths = {k: parts.make(mech, f"head_bolt_{k}").bounding_box().min.Y * -25.4 for k in ("long", "short", "edge")}
    assert lengths == pytest.approx({"long": 155, "short": 100, "edge": 45}, abs=1e-3)
    caps = [p.shape for p in engine.pieces("cap_bolts")]
    assert (caps.count("cap_bolt_inner"), caps.count("cap_bolt_outer")) == (10, 10)
    assert len(engine.pieces("side_bolts_driver") + engine.pieces("side_bolts_passenger")) == 10


def test_crank_has_six_counterweights(mech):
    """None beside the center main: the rear web of throw 2 and the front web of throw 3."""
    heavy = []
    for row in range(4):
        throw = parts.make(mech, f"throw_{row + 1}")
        for way in (1, -1):  # the front web, then the rear
            web = throw & box(-9, 9, -9, 9, 1, way * (1 + mech.spec["crank.rod_journal_width"]) / 2)
            heavy.append(web.bounding_box().min.Y < -3)  # hangs opposite the journal, which points up
    assert heavy == [True, True, True, False, False, True, True, True]


def test_main_drilling_runs_from_the_rear_and_stops_before_the_front_main(mech):
    """24.5 mm through every main except the first, where the crank bolt's own hole comes in from the front."""
    engine = layout.Engine(mech)
    pieces = [(p, parts.make(mech, p.shape)) for p in engine.pieces("crank")]

    def solid_at(radius, z):
        spot = np.array([radius, 0, z])
        return any(s.is_inside(b.Vector(*(layout.matrices(p.rotation)[0].T @ (spot - p.position)))) for p, s in pieces)

    bolt = 16 / 25.4 / 2
    for k, z in enumerate(block.mains(mech)):
        for off in (-0.3, 0.3):
            assert solid_at(bolt + 0.02, z + off) == (k == 0), k
            assert not solid_at(bolt - 0.01, z + off)
            assert solid_at(24.5 / 25.4 / 2 + 0.01, z + off)
            assert solid_at(24.5 / 25.4 / 2 - 0.01, z + off) == (k == 0)
    assert any(solid_at(0.01, z) for z in np.linspace(0.5, 1.7, 61))  # and it ends inside the first web
