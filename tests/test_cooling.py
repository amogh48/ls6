"""The water pump, measured from the finished shapes and the exported GLB."""

import math

import build123d as b
import numpy as np
import pytest

from ls6 import cooling, parts

PARTS = ("water_pump", "water_impeller", "water_pulley", "water_gaskets", "water_bolts", "thermostat_housing")


@pytest.fixture(scope="module")
def at(model):
    """Every vertex of a part, with the height above the crank and the distance ahead of the block's face."""
    face = model.placed("block", 0, model.points("block"))[:, 2].max()

    def find(part, piece=None, crank=0):
        points = model.points(part) if piece is None else model.mesh_points(model.pieces(part)[piece][0]) + model.pieces(part)[piece][2]
        return model.placed(part, crank, points) - [0, 0, face]

    return find


@pytest.fixture(scope="module")
def solid(mech):
    """Each shape where it sits, in the pump's own frame."""
    return {n: parts.make(mech, n) for n in cooling.MAKERS}


# ------------------------------------------------------------------ published sizes


def test_the_pulley_is_where_the_drawing_puts_it(at, mech):
    """All from the drawing labeled LS1 Corvette."""
    p = at("water_pulley") - [0, mech.spec["water_pump.height"], 0]
    r = np.hypot(p[:, 0], p[:, 1])
    belt = p[r > 2.92 - 1e-3]
    assert 2 * r.max() == pytest.approx(5.84, abs=2e-3)
    assert belt[:, 2].min() == p[:, 2].min() == pytest.approx(2.96, abs=2e-3)
    assert np.ptp(belt[:, 2]) == pytest.approx(1.96, abs=2e-3)


def test_the_pump_is_as_deep_as_the_drawing_says(at):
    assert at("water_impeller")[:, 2].max() == pytest.approx(7.10, abs=2e-3)
    assert at("water_pump", piece=1)[:, 2].min() == pytest.approx(0.54, abs=2e-3)  # the back plate


def test_the_housing_has_the_published_ears_outlet_and_bolts(solid, mech):
    s, shape = mech.spec, solid["water_housing"]
    ring = lambda q, r: [e for e in q.edges().filter_by(b.GeomType.CIRCLE) if abs(e.radius - r) < 1e-4]  # noqa: E731
    ears = [e.arc_center.Z for e in ring(shape, s["water_pump.ear_hole"] / 2)]
    assert len({round(e.arc_center.X) for e in ring(shape, s["water_pump.ear_hole"] / 2)}) == 2
    assert max(ears) == pytest.approx(1.51, abs=1e-4)
    assert ring(shape, 1.375 / 2)  # upper hose
    assert ring(solid["thermostat_housing"], 1.5 / 2)  # lower hose
    one, two = (np.array(p) for p in cooling.thermostat_spots(mech))
    assert np.linalg.norm(one - two) == pytest.approx(2.99, abs=1e-6)


# --------------------------------------------------------------------------- motion


def test_the_pulley_turns_opposite_to_the_crank(model):
    """The back of the belt drives it. Impeller and pulley are one on the shaft."""
    turn = {}
    for part in ("crank", "water_impeller", "water_pulley"):
        t, q = model.motion(part)
        assert np.ptp(t, axis=0).max() < 1e-6, part
        turn[part] = np.unwrap(2 * np.arctan2(q[:, 2], q[:, 3]))
        turn[part] -= turn[part][0]
    for part in ("water_impeller", "water_pulley"):
        assert np.allclose(turn[part], turn["crank"] * -1.25, atol=1e-5), part


def test_the_cycle_restarts_where_it_ended(solid):
    """A cycle is two and a half turns of the pump, so it must look the same half a turn on."""
    for name in ("water_impeller", "water_pulley"):
        shape = solid[name]
        assert (shape & b.Rot(0, 0, 180) * shape).volume == pytest.approx(shape.volume, rel=1e-4), name


# --------------------------------------------------------------------------- holes


def test_every_mounting_bolt_ends_in_solid_block(mech):
    """Each hole stays clear of the head bolt holes that cross near it, and metal closes its end."""
    s, block, place = mech.spec, parts.make(mech, "block"), np.array(cooling.place(mech))
    leaning = lambda f: abs(abs(f.axis_of_rotation.direction.Y) - math.sqrt(0.5)) < 1e-4  # noqa: E731
    holes = [f for f in block.faces().filter_by(b.GeomType.CYLINDER) if f.radius < 0.3 and leaning(f)]
    end = s["water_pump.bolt_seat"] - 80 / 25.4
    assert -1 < end < -0.5
    radius = s["water_pump.bolt_size"] / 25.4 / 2
    for spot in cooling.bolt_spots(mech):
        deep = place + [*spot, end - 0.3]
        assert block.is_inside(b.Vector(*deep)), spot
        bolt = b.Pos(*place) * b.Pos(*spot, end / 2) * b.Cylinder(radius, abs(end))
        assert 0.05 < min(f.distance_to(bolt) for f in holes) < 1, spot


# ------------------------------------------------------------------------- coolant


def test_hot_and_cool_water_never_mix(mech):
    """One way in through the impeller to the two lower ports, and one way out from the two upper ports."""
    wet = (b.Part() + cooling._passages(mech, 0) + [x for side in cooling.SIDES for x in cooling._ports(mech, side, 0, mech.spec["water_pump.port_reach"])]).solids()
    assert len(wet) == 2
    s = mech.spec
    spots = {
        "inlet": (-s["water_pump.inlet_x"], s["water_pump.inlet_y"], s["water_pump.inlet_face"] - 0.05),
        "impeller": (1.5, 0, 1), "outlet": (-s["water_pump.outlet_x"], s["water_pump.outlet_y"], 5),
        **{f"low {k}": (k * s["water_pump.port_low_x"], s["water_pump.port_low_y"], 0.1) for k in cooling.SIDES},
        **{f"high {k}": (k * s["water_pump.port_high_x"], s["water_pump.port_high_y"], 0.1) for k in cooling.SIDES},
    }
    side = {name: [w.is_inside(b.Vector(*p)) for w in wet].index(True) for name, p in spots.items()}
    assert {k for k, v in side.items() if v == side["inlet"]} == {"inlet", "impeller", "low 1", "low -1"}


def test_the_housing_holds_water(solid, mech):
    """Just outside the coolant there is metal everywhere except at the seven openings and along the shaft."""
    s = mech.spec
    metal = [x for n in ("water_housing", "water_back") for x in solid[n].solids()]
    wet = b.Part() + cooling._passages(mech, 0) + [x for side in cooling.SIDES for x in cooling._ports(mech, side, s["water_pump.gasket"], s["water_pump.port_reach"])]
    inside = wet.solids()
    checked, open_ = 0, []
    for face in wet.faces():
        for u in (0.13, 0.37, 0.61, 0.87):
            for v in (0.17, 0.43, 0.71):
                spot = face.position_at(u, v)
                if not face.is_inside(spot, 1e-4):
                    continue
                q = spot + face.normal_at(spot) * 0.03
                checked += 1
                if not any(x.is_inside(q) for x in [*metal, *inside]):
                    open_.append(tuple(q))
    assert checked > 200
    at_block = lambda p: p[2] < s["water_pump.gasket"]  # noqa: E731
    at_inlet = lambda p: p[2] > s["water_pump.inlet_face"] and p[0] < -6  # noqa: E731
    at_outlet = lambda p: p[2] > s["water_pump.outlet_front"]  # noqa: E731
    at_shaft = lambda p: math.hypot(p[0], p[1]) < s["water_pump.shaft"] / 2 + 0.01  # noqa: E731
    assert [p for p in open_ if not (at_block(p) or at_inlet(p) or at_outlet(p) or at_shaft(p))] == []


def test_ports_line_up_from_the_housing_to_the_block(solid, mech):
    """A straight rod the size of each port passes the housing's pad and both gaskets, and ends in the block."""
    s, block = mech.spec, parts.make(mech, "block")
    thick = s["water_pump.gasket"]
    for side in cooling.SIDES:
        for plug in cooling._ports(mech, side, -s["water_pump.port_depth"] + 0.01, 0.2):
            gasket = b.Pos(0, 0, thick / 2) * (solid["water_gasket"] if side > 0 else b.Rot(0, 180, 0) * solid["water_gasket"])
            for other in (solid["water_housing"], gasket, b.Pos(*(-v for v in cooling.place(mech))) * block):
                hit = plug & other
                assert (hit.volume if hit else 0) < 1e-5


def test_the_impeller_fills_its_chamber_without_touching(solid, mech):
    s = mech.spec
    box = solid["water_impeller"].bounding_box()
    assert box.size.X == pytest.approx(s["water_pump.impeller"], abs=1e-3)
    assert s["water_pump.chamber"] - s["water_pump.impeller"] > 0.1
    assert s["water_pump.back"] + s["water_pump.cover"] < box.min.Z
    assert s["water_pump.impeller_back"] + s["water_pump.impeller_depth"] < s["water_pump.chamber_front"]


def test_six_vanes(solid, mech):
    """Counted around a circle partway out, just above the disc."""
    s, shape = mech.spec, solid["water_impeller"]
    z = s["water_pump.impeller_back"] + s["water_pump.impeller_depth"] * 0.7
    turn = np.radians(np.arange(0, 360, 0.5))
    inside = np.array([shape.is_inside(b.Vector(1.4 * math.cos(a), 1.4 * math.sin(a), z)) for a in turn])
    assert np.count_nonzero(inside & ~np.roll(inside, 1)) == 6


def test_every_part_is_in_the_cooling_group(model):
    found = {p["id"]: p["group"] for p in model.info["parts"]}
    assert {k for k, v in found.items() if v == "Cooling"} == set(PARTS)
