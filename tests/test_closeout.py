"""Covers, ignition and throttle body, measured from the finished shapes and the exported GLB."""

import build123d as b
import numpy as np
import pytest

from conftest import INCH, rotate, times
from ls6 import collide, parts

CYLINDERS = "12345678"


def world(model, part, points, cylinder="1", crank=0):
    return model.placed(part, crank, np.atleast_2d(points), cylinder)


def round_edges(shape, size, axis):
    """Middles of the full circles of one diameter whose axis runs along X, Y or Z."""
    found = [e for e in shape.edges().filter_by(b.GeomType.CIRCLE) if abs(e.radius - size / 2) < 1e-4 and abs(getattr(e.normal(), axis)) > 0.999]
    return np.array([tuple(e.arc_center) for e in found])


# ------------------------------------------------------------------------- plugs


def test_plug_has_the_listed_gap(mech):
    """Straight up from the ground strap to the center electrode."""
    s, plug = mech.spec, parts.make(mech, "plug")
    y = np.arange(-1.2, -0.6, 0.0005)
    metal = np.array([plug.is_inside(b.Vector(0, v, 0)) for v in y])
    edges = y[np.flatnonzero(np.diff(metal))]
    strap_low, strap_high, tip = edges[:3]
    assert tip - strap_high == pytest.approx(0.040, abs=0.001)
    assert strap_high - strap_low == pytest.approx(s["plug.strap"], abs=0.001)


def test_plug_threads_end_flush_with_the_chamber(mech):
    """Its shell stops at the chamber wall, so no thread sticks out and none is left bare."""
    s, head = mech.spec, parts.make(mech, "head")
    at = lambda along, off: mech.plug_seat + along * mech.plug_way + off * np.array([-mech.plug_way[1], mech.plug_way[0]])  # noqa: E731
    inside = lambda along, off: head.is_inside(b.Vector(*at(along, off), s["head.plug_z"]))  # noqa: E731
    r = s["head.plug_thread"] / 2 + 0.02
    for off in (r, -r):
        assert inside(-0.05, off) and inside(-s["head.plug_reach"] / 2, off)
    assert not any(inside(-s["head.plug_reach"] - 0.12, off) for off in (0, 0.1, -0.1))  # open air at the tip


def test_plug_clears_the_piston_and_valves(mech):
    near = [*range(690, 720), *range(0, 30), *range(330, 390)]
    for other in ("piston.1", "valve_intake.1", "valve_exhaust.1"):
        assert collide.smallest_gap(mech, "plug.1", other, near).inches > 0.04, other


# ----------------------------------------------------------------- coils and wires


def test_coil_bolts_are_as_far_apart_as_the_bracket_kit_says(mech):
    spots = round_edges(parts.make(mech, "coil"), mech.spec["fastener.m6_flange"], "Y")
    assert np.ptp(spots[:, 2]) == pytest.approx(65.2 / 25.4, abs=1e-4)


def test_each_wire_joins_its_own_plug_and_coil(model, mech):
    """The end of every plug's terminal and every coil's tower sits inside a boot of its own cylinder's wire, and no other's."""
    s = mech.spec
    tips = {
        "plug": [0, s["plug.height"], 0],
        "coil": [s["coil.width"] / 2 + s["coil.tower_length"], s["coil.tower_height"], 0],
    }
    wires = {c: world(model, "wire", model.points("wire", c), c) for c in CYLINDERS}
    for part, tip in tips.items():
        for c in CYLINDERS:
            spot = world(model, part, tip, c)[0]
            near = {k: np.linalg.norm(w - spot, axis=1).min() for k, w in wires.items()}
            assert near[c] < s["wire.boot"], (part, c)
            assert min(v for k, v in near.items() if k != c) > 1, (part, c)


def test_every_plug_points_out_of_its_own_head(model):
    """Down and outboard on both banks, seven inches or more from the crank."""
    for c in CYLINDERS:
        _, q = model.pose("plug", 0, c)
        way, spot = rotate(q, [0, 1, 0])[0], world(model, "plug", [0, 0, 0], c)[0]
        side = 1 if int(c) % 2 else -1
        assert side * way[0] > 0.9 and side * spot[0] > 7, c


# ------------------------------------------------------------------------- flash


@pytest.fixture(scope="module")
def lights(model):
    found = {p["id"]: p["lights"] for p in model.info["parts"] if "lights" in p}
    assert set(found) == {"plug"}
    return found["plug"]


def test_plugs_flash_in_firing_order(model, lights):
    """Each only in the first 30 degrees of its own power stroke, so one at a time."""
    assert (lights["from"], lights["to"]) == (0, 30)
    period, shifts = model.info["cycle"]["period"], {c["id"]: c["shift"] for c in model.info["sets"]["items"]}
    lit = [[c for c, shift in shifts.items() if lights["from"] <= (k - shift) % period < lights["to"]] for k in range(period)]
    assert max(map(len, lit)) == 1
    order = [c for k, now in enumerate(lit) for c in now if c not in lit[k - 1]]
    assert "".join(order) == "18726543"
    assert model.info["cycle"]["phases"][0] | {"label": "Power"} == model.info["cycle"]["phases"][0]


def test_the_piston_is_at_the_top_when_its_plug_flashes(model):
    for c in model.info["sets"]["items"]:
        t, _ = model.motion("piston", c["id"])
        assert np.linalg.norm(t[:-1, :2], axis=1).argmax() in (c["shift"], (c["shift"] + 360) % 720)
        lift = model.motion("valve_exhaust", c["id"])[0]
        still = np.linalg.norm(lift[c["shift"]] - lift[(c["shift"] - 60) % 720])
        assert still < 1e-4  # compression, not overlap: the valves have been shut a while


def test_the_flash_is_in_the_gap(model, lights):
    """Between the two electrodes of the exported plug."""
    spot, p = np.array(lights["at"]) / INCH, model.points("plug")
    near = p[np.hypot(p[:, 0], p[:, 2]) < 0.08][:, 1]  # the center electrode, and the strap across it
    above, below = near[near > spot[1]].min(), near[near < spot[1]].max()
    assert above - below == pytest.approx(0.040, abs=0.002)
    assert spot[1] == pytest.approx((above + below) / 2, abs=0.001)


# ------------------------------------------------------------------------ covers


def test_the_timing_set_sits_in_a_pocket_in_the_block(model, mech):
    """The front cover is about half an inch deep, as a seller lists the stock one, and still clears what turns behind it."""
    block, cover = model.points("block"), model.points("front_cover")
    face, wall = block[:, 2].max(), mech.spec["front_cover.wall"]
    inside = mech.spec["front_cover.round"]
    upper = lambda p: p[p[:, 1] > 4.914]  # noqa: E731
    away = lambda p: np.hypot(p[:, 0], p[:, 1] - 4.914)  # noqa: E731
    assert cover[:, 2].min() == pytest.approx(face, abs=1e-3)  # bolted flat to the block
    over = upper(cover)
    sheet = over[away(over) < inside + wall + 1e-3][:, 2].max()
    assert sheet - face == pytest.approx(0.5, abs=0.02)
    behind = over[away(over) < inside + 1e-3][:, 2].max()
    turning = np.vstack([model.points(p) for p in ("chain", "cam_sprocket", "cam_sprocket_bolts")])
    assert away(upper(turning)).max() < inside - 0.02
    assert upper(turning)[:, 2].max() < behind - 0.04
    floor = upper(block)[away(upper(block)) < inside - 0.1][:, 2].max()
    assert floor == pytest.approx(face - mech.spec["block.timing_pocket"], abs=1e-3)


def test_the_timing_set_and_oil_pump_stay_where_the_crank_needs_them(model):
    """Measured from the front main journal, so moving the block's front face can't carry them along."""
    crank = model.points("crank")
    main = crank[np.abs(2 * np.hypot(crank[:, 0], crank[:, 1]) - 2.559) < 1e-3][:, 2].max()
    middle = lambda part: np.array([model.points(part)[:, 2].min(), model.points(part)[:, 2].max()]).mean() - main  # noqa: E731
    assert middle("chain") == pytest.approx(0.7775, abs=1e-3)
    assert middle("pump_inner") == middle("pump_ring") == pytest.approx(1.4196, abs=1e-3)
    assert model.points("cam")[:, 2].max() - main == pytest.approx(0.3275, abs=1e-3)


def test_seals_fit_what_turns_in_them(model, mech):
    """54.1 mm on the balancer's hub, and 98 mm on the crank's flange."""
    for part, inside, outside, where in (("front_cover", 54.1, 71.7, mech.spec["front_seal.forward"]), ("rear_cover", 98, 115, None)):
        p = np.vstack([model.mesh_points(node) for node, _, _ in model.pieces(part)[1:]])
        r = 2 * np.hypot(p[:, 0], p[:, 1]) * 25.4
        assert r.min() == pytest.approx(inside, abs=0.15), where
        assert r.max() == pytest.approx(outside, abs=0.05)


def test_valve_cover_inside_height(mech):
    """From the head's surface up to the inside of the top, away from any boss."""
    s, cover = mech.spec, parts.make(mech, "valve_cover")
    face = s["block.deck_height"] + s["gasket.thickness"] + s["head.height"]
    y = np.arange(face, face + 1.5, 0.001)
    open_ = [not cover.is_inside(b.Vector(0.2, v, -0.9)) for v in y]
    assert y[open_.index(False)] - face == pytest.approx(1.085, abs=0.002)


def test_filler_cap_is_under_the_red_covers_hole(model, mech):
    """The cap shows through the round hole on the passenger side, clear of its edge all the way round."""
    pieces = model.pieces("valve_cover_passenger")
    assert len(pieces) == 2 and len(model.pieces("valve_cover_driver")) == 1
    node, q, t = pieces[1]
    p = rotate(q, model.mesh_points(node)) + t
    cap = p[p[:, 1] > p[:, 1].max() - 0.05]
    middle = (cap.min(axis=0) + cap.max(axis=0)) / 2
    reach = 2 * np.hypot(*(p[p[:, 1] > cap[:, 1].min() - 0.3] - middle)[:, [0, 2]].T).max()
    assert reach == pytest.approx(mech.spec["oil_filler.cap"], abs=0.01)
    off = (model.points("cover_passenger") - middle)[:, [0, 2]]
    edge = off[np.hypot(*off.T) < mech.spec["cover.filler_hole"] / 2 + 0.03]
    assert np.hypot(*edge.T).min() == pytest.approx(mech.spec["cover.filler_hole"] / 2, abs=0.01)
    assert np.hypot(*edge.T).min() > reach / 2 + 0.04
    assert set(np.degrees(np.arctan2(*edge.T)) // 45) == set(range(-4, 4))  # the rim is there on every side


def test_throttle_body_bore_and_bolts(mech, model):
    """78 mm, on three bolts that all reach the manifold's own holes."""
    body = parts.make(mech, "throttle_body")
    spots = round_edges(body, 78 / 25.4, "Z")
    assert len(spots) >= 2 and np.allclose(spots[:, :2], [0, mech.spec["intake.throttle_y"]], atol=1e-6)
    bolts = model.pieces("throttle_bolts")
    assert len(bolts) == 3 == mech.spec["throttle.bolts"]
    intake = parts.make(mech, "intake")
    length, size = (mech.spec[f"throttle.bolt_{k}"] / 25.4 for k in ("length", "size"))
    face = mech.spec["intake.neck_front"]
    for _, q, t in bolts:
        way = -rotate(q, [0, 1, 0])[0]
        end = t + way * length
        assert not intake.is_inside(b.Vector(*end))
        r = size / 2 + 0.03
        for z in np.linspace(face - size, face - 0.02, 4):  # at least its own diameter of thread
            assert all(intake.is_inside(b.Vector(t[0] + r * np.cos(a), t[1] + r * np.sin(a), z)) for a in np.linspace(0, 6, 8)), z


def test_covers_turn_round_to_fit_the_other_bank(model):
    """One stored shape serves both banks for everything on top of the heads."""
    for part in ("valve_cover", "coil_bracket", "lifter_trays"):
        one, two = (model.pieces(f"{part}_{side}") for side in ("driver", "passenger"))
        stored = [model.doc["meshes"][model.mesh_of(p[0][0])]["primitives"][0]["attributes"] for p in (one, two)]
        assert stored[0] == stored[1], part  # the same points, in each side's own color
        q = [times(model.motion(f"{part}_{side}")[1][0], p[0][1]) for side, p in (("driver", one), ("passenger", two))]
        assert abs(np.dot(rotate(q[0], [0, 0, 1])[0], rotate(q[1], [0, 0, 1])[0]) + 1) < 1e-6, part  # faces the other way
