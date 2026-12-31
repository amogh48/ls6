"""The engine block, cylinder heads and what clamps them together.

A head runs rearward from its bank's first bore, in the bank frame, and serves either bank: the
passenger side is the same casting turned half round. Heights in here count from the block's deck.

Working surfaces are exact: valve seats, guides, spring seats, rocker stands, bores and bearing
housings. Outside shapes are drawn from photos and marked estimated in the data.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np

from .kinematics import VALVES, Mechanism
from .solids import ball_y, box, hex_y, prism, rod_y, rod_z, turned

MM = 25.4
LONG = 9  # further than any cut needs to reach


def rows(m: Mechanism) -> list[float]:
    """Position of each bore of a bank along the crank, from its first."""
    return [-k * m.spec["block.bore_spacing"] for k in range(round(m.spec["block.cylinders"]) // 2)]


def between(m: Mechanism) -> list[float]:
    """Midway between bores, and as far past the first and last."""
    step = m.spec["block.bore_spacing"]
    return [step / 2, *(z - step / 2 for z in rows(m))]


def on_deck(m: Mechanism, shape):
    return b.Pos(0, m.spec["block.deck_height"], 0) * shape


def valve_frame(m: Mechanism, valve: str, z: float) -> b.Plane:
    """Origin at the closed valve's face, stem along +Y."""
    x, y = m.valve_face[valve]
    across = (float(m.stem[1]), -float(m.stem[0]), 0)
    return b.Plane(origin=(x, y - m.spec["block.deck_height"], z + m.valve_z[valve] - m.bore_z), x_dir=across, z_dir=(0, 0, 1))


def pivot_frame(m: Mechanism, valve: str, z: float) -> b.Plane:
    """Origin at the rocker's pivot, its bolt along +Y."""
    x, y = m.pivot
    across = (float(m.stem[1]), -float(m.stem[0]), 0)
    return b.Plane(origin=(x, y - m.spec["block.deck_height"], z + m.valve_z[valve] - m.bore_z), x_dir=across, z_dir=(0, 0, 1))


# -------------------------------------------------------------------- ports


def port(start, end, wall=0) -> b.Part:
    """A runner between two openings, each (x, height, slope, width, tall, z, arch, corner).

    The centerline leaves each opening square to it. `arch` and `corner` round the top and bottom.
    """
    p, q = np.array([*start[:2], start[5]], dtype=float), np.array([*end[:2], end[5]], dtype=float)
    reach = float(np.linalg.norm(q - p))
    ways = [np.array([math.cos(math.radians(o[2])), math.sin(math.radians(o[2])), 0]) for o in (start, end)]
    sections = []
    for t in np.linspace(0, 1, 5):
        ease = t * t * (3 - 2 * t)
        spot = p + ease * (q - p) + reach * (t * (1 - t) ** 2 * ways[0] - t * t * (1 - t) * ways[1])
        slope = 6 * t * (1 - t) * (q - p) + reach * ((1 - t) * (1 - 3 * t) * ways[0] + t * (3 * t - 2) * ways[1])
        width, tall, arch, corner = (one + ease * (two - one) for one, two in zip((*start[3:5], *start[6:]), (*end[3:5], *end[6:])))
        outline = b.Rectangle(width + 2 * wall, tall + 2 * wall)
        outline = b.fillet(outline.vertices().group_by(b.Axis.Y)[-1], arch + wall)
        outline = b.fillet(outline.vertices().group_by(b.Axis.Y)[0], corner + wall)
        plane = b.Plane(origin=tuple(map(float, spot)), x_dir=(0, 0, -1), z_dir=tuple(map(float, slope)))
        sections.append(plane * outline)
    return b.loft(sections)


def _runner(m: Mechanism, valve: str, z: float, wall=0) -> b.Part:
    """From the port's opening in the head to the bowl above its valve."""
    s = m.spec
    at = lambda name: s[f"head.{valve}_{name}"]  # noqa: E731
    x, y = m.valve_face[valve] + at("bowl_height") * m.stem
    end = (x, y - s["block.deck_height"], -at("port_slope") if valve == "intake" else at("port_slope"), at("bowl_width"),
           at("bowl_tall"), z + m.valve_z[valve] - m.bore_z, at("bowl_corner"), at("bowl_corner"))
    face = -s["head.intake_face"] if valve == "intake" else s["head.exhaust_face"]
    mouth = (face, at("port_height"), 0, at("port_width"), at("port_tall"), z + at("port_z"), at("port_arch"), at("port_corner"))
    return port(mouth, end, wall) if valve == "intake" else port(end, mouth, wall)


def _seat(m: Mechanism, valve: str) -> b.Part:
    """What a three-angle valve job cuts away, from the chamber up into the throat. Valve frame.

    The middle cut lies on the closed valve's own 45 degree face.
    """
    s = m.spec
    r, margin = s[f"valve.{valve}_diameter"] / 2, s["valve.margin"]
    outer = r - s["head.seat_inset"]
    inner = outer - s[f"head.{valve}_seat_width"] / math.sqrt(2)
    rim, throat = r + s["head.seat_relief"], s[f"head.{valve}_throat"] * r
    on_face = lambda q: margin + r - q  # noqa: E731
    top = on_face(outer) - (rim - outer) * math.tan(math.radians(s["head.seat_top_angle"]))
    low = on_face(inner) + (inner - throat) * math.tan(math.radians(s["head.seat_throat_angle"]))
    deep = s[f"head.{valve}_bowl_height"]
    return turned([(0, -1), (rim, -1), (rim, top), (outer, on_face(outer)), (inner, on_face(inner)), (throat, low), (throat, deep), (0, deep)])


def _air(m: Mechanism, valve: str, z: float) -> b.Part:
    """Everything between the port's opening and the chamber: runner, bowl and seat."""
    s = m.spec
    r = s[f"head.{valve}_throat"] * s[f"valve.{valve}_diameter"] / 2
    bowl = b.Pos(0, s[f"head.{valve}_bowl_height"], 0) * ball_y(r)
    return _runner(m, valve, z) + valve_frame(m, valve, z) * (_seat(m, valve) + bowl)


def _chamber(m: Mechanism, z: float) -> b.Part:
    """A pocket around both valves and the plug, its roof square to the valve stems. Open at the bottom.

    The valves don't sit at quite the same height, so the roof has a small step between them.
    """
    s = m.spec
    gap, high = s["head.chamber_valve_gap"], 3
    round_ = []
    for v in VALVES:
        x, y = m.valve_face[v]
        over, r = m.valve_z[v] - m.bore_z, s[f"valve.{v}_diameter"] / 2 + gap
        drop = (y - s["block.deck_height"]) * math.tan(math.radians(s["valve.angle"]))  # sideways, by the time it reaches the deck
        round_ += [b.Pos(x, over) * b.Edge.make_circle(r), b.Pos(x + drop, over) * b.Edge.make_circle(r)]
    corner = s["head.chamber_plug_corner"]
    round_.append(b.Pos(s["head.chamber_outboard"] - corner, s["head.plug_z"]) * b.Edge.make_circle(corner))
    outline = b.make_hull(round_) & b.Circle(s["gasket.bore"] / 2 - s["head.chamber_edge"])
    walls = b.extrude(b.Plane.XZ * outline, -high) + b.extrude(b.Plane.XZ * outline, 1)
    # Halfway between the two seats, where neither one's relief reaches.
    edge = {v: m.valve_z[v] - m.bore_z - way * s[f"valve.{v}_diameter"] / 2 for v, way in _toward(m).items()}
    step = sum(edge.values()) / 2
    under = b.Part() + [
        valve_frame(m, v, 0) * box(-LONG, LONG, -LONG, s["head.chamber_recess"], LONG, step - m.valve_z[v] + m.bore_z + way * LONG / 2)
        for v, way in _toward(m).items()
    ]
    return b.Pos(0, 0, z) * (walls & under)


def _toward(m: Mechanism) -> dict[str, int]:
    """Which way along the crank each valve lies from the other."""
    return {v: 1 if m.valve_z[v] == max(m.valve_z.values()) else -1 for v in VALVES}


# --------------------------------------------------------------------- head


def pushrod_hole(m: Mechanism, valve: str, z: float) -> b.Part:
    """Clearance around one pushrod, along its line with the valve closed."""
    s = m.spec
    low, high = m.lower_ball(0)[0], m.upper_ball(0)[0]
    a = np.array([*low, m.lifter_z[valve] - m.bore_z + z]) - [0, s["block.deck_height"], 0]
    way = np.array([*high, m.valve_z[valve] - m.bore_z + z]) - [0, s["block.deck_height"], 0] - a
    plane = b.Plane(origin=tuple(map(float, a)), z_dir=tuple(map(float, way)))
    return plane * b.Pos(0, 0, LONG) * b.Cylinder(s["head.pushrod_hole"] / 2, 2 * LONG)


def bolt_spots(m: Mechanism) -> list[tuple[float, float, bool]]:
    """(x, z, long) of the ten main head bolts."""
    s, ends = m.spec, between(m)
    row = s["head.bolt_row"]
    return [(side * row, z, side < 0 or z not in (ends[0], ends[-1])) for side in (-1, 1) for z in ends]


def bolts(m: Mechanism) -> list[tuple[str, tuple[float, float, float]]]:
    """Every bolt of one head: its shape, and where the underside of its head sits in the bank frame."""
    s = m.spec
    deck = s["block.deck_height"]
    main = [("head_bolt_long" if long else "head_bolt_short", (x, deck + s["head.bolt_seat"], z)) for x, z, long in bolt_spots(m)]
    return main + [("head_bolt_edge", (-s["head.edge_bolt_row"], deck + s["head.ledge"], z)) for z in between(m)]


def rounded(x0: float, x1: float, long: float, middle: float, corner: float, y0: float, y1: float) -> b.Part:
    """A box with its upright edges rounded."""
    outline = b.Pos((x0 + x1) / 2, middle) * b.RectangleRounded(x1 - x0, long, corner)
    return b.Pos(0, y0, 0) * b.extrude(b.Plane.XZ * outline, y0 - y1)


def cover_face(m: Mechanism) -> float:
    """The top of the head, where the valve cover sits, in the bank frame."""
    return m.spec["block.deck_height"] + m.spec["gasket.thickness"] + m.spec["head.height"]


def valve_cover_top(m: Mechanism) -> float:
    return cover_face(m) + m.spec["valve_cover.inside_height"] + m.spec["valve_cover.wall"]


def valve_cover_spots(m: Mechanism) -> list[tuple[float, float, float]]:
    """Under the head of each valve cover bolt: down the middle, between the two rockers of each cylinder."""
    s = m.spec
    return [(-s["valve_cover.bolt_x"], valve_cover_top(m) - s["valve_cover.bolt_well_depth"], z + sum(m.valve_z.values()) / 2 - m.bore_z) for z in rows(m)]


def head(m: Mechanism) -> b.Part:
    s = m.spec
    base, spots = s["gasket.thickness"], between(m)
    top, floor, wall = base + s["head.height"], s["head.floor"], s["head.cover_rail"]
    edge, face, ledge = s["head.deck_inboard"], s["head.intake_face"], s["head.ledge"]
    out, rail = s["head.exhaust_face"], s["head.cover_outboard"]
    front, rear = spots[0] + s["head.end_wall"], spots[-1] - s["head.end_wall"]
    long, middle = front - rear, (front + rear) / 2
    shape = prism([
        (-edge, base), (out, base), (out, s["head.exhaust_face_top"]), (rail, s["head.shelf"]), (rail, top),
        (-face, top), (-face, ledge), (-edge, ledge),
    ], long, middle)
    corner = s["head.cover_corner"]
    shape -= box(-face, rail, s["head.exhaust_face_top"] + wall, top + 1, long, middle) - rounded(-face, rail, long, middle, corner, -1, top + 2)
    shape -= rounded(wall - face, rail - wall, long - 2 * wall, middle, corner - wall / 2, floor, top + 1)
    seat, tower = s["head.bolt_seat"], s["head.bolt_boss"] / 2
    for x, z, _ in bolt_spots(m):
        if x > 0:
            shape += b.Pos(x, 0, z) * rod_y(tower, base, seat)
    keep = box(-face, out, base, top, long, middle)
    guide, depth = s["head.guide"] / 2, s["rocker.bolt_reach"] + s["head.rocker_hole_end"]
    stand, tall, hole = s["head.stand_half_width"], s["head.stand_height"], s["rocker.bolt"] / 2 + s["head.thread_gap"]
    cuts = []
    more = []
    for z in rows(m):
        more.append(_runner(m, "intake", z, s["head.port_wall"]) & keep)
        for v in VALVES:
            over = m.spring_seat(v)
            more.append(valve_frame(m, v, z) * rod_y(s["head.spring_pad"] / 2, 2, over))
            saddle = box(-stand, stand, -tall - 1, 0, s["head.stand_width"]) - rod_z(s["rocker.trunnion"] / 2, 1)
            foot = box(-s["head.rail_half_width"], s["head.rail_half_width"], -2, -tall, s["head.rail_length"])
            more.append((pivot_frame(m, v, z) * (saddle + foot)) & box(-face, out, 2, top + 1, long, middle))
            cuts += [_air(m, v, z), pushrod_hole(m, v, z), pivot_frame(m, v, z) * rod_y(hole, -depth, 1)]
        cuts.append(_chamber(m, z))
        way = b.Plane(origin=(s["head.plug_x"], s["head.plug_height"], z + s["head.plug_z"]), x_dir=(0, 0, 1),
                      z_dir=(math.cos(math.radians(s["head.plug_angle"])), math.sin(math.radians(s["head.plug_angle"])), 0))
        cuts.append(way * b.Pos(0, 0, LONG / 2 - 1) * b.Cylinder(s["head.plug_thread"] / 2, LONG))
        cuts.append(way * b.Pos(0, 0, LONG / 2 + s["head.plug_reach"]) * b.Cylinder(s["head.plug_well"] / 2, LONG))
    for x, z, _ in bolt_spots(m):
        cuts.append(b.Pos(x, 0, z) * rod_y(s["head.bolt_hole"] / 2, -1, seat + 1))
        cuts.append(b.Pos(x, 0, z) * rod_y(s["head.bolt_access"] / 2, seat, top + 1))
    for z in spots:
        cuts.append(b.Pos(-s["head.edge_bolt_row"], 0, z) * rod_y(s["head.edge_bolt_hole"] / 2, -1, top))
    # A post for each valve cover bolt.
    size, reach = s["valve_cover.bolt_size"] / MM / 2 + s["head.thread_gap"], s["valve_cover.bolt_length"] / MM + s["block.hole_end"]
    for x, y, z in valve_cover_spots(m):
        y -= s["block.deck_height"]
        more.append(b.Pos(x, 0, z) * rod_y(s["valve_cover.post"] / 2, floor - 0.05, top + s["valve_cover.post_above"]))
        cuts.append(b.Pos(x, 0, z) * rod_y(size, y - reach, y))
    shape = shape + more - cuts
    # Guides stand proud of the spring seat above and reach into the port below.
    for z in rows(m):
        for v in VALVES:
            over = m.spring_seat(v)
            sleeve = rod_y(guide, s[f"head.{v}_guide_start"], over + s["head.guide_above_seat"])
            shape += valve_frame(m, v, z) * sleeve
            shape -= valve_frame(m, v, z) * rod_y((s["valve.stem"] + s["head.guide_clearance"]) / 2, 0, LONG)
    return on_deck(m, shape)


def gasket(m: Mechanism) -> b.Part:
    s, spots = m.spec, between(m)
    thick = s["gasket.thickness"]
    front, rear = spots[0] + s["head.end_wall"], spots[-1] - s["head.end_wall"]
    shape = box(-s["head.deck_inboard"], s["head.exhaust_face"], 0, thick, front - rear, (front + rear) / 2)
    for z in rows(m):
        shape -= b.Pos(0, 0, z) * rod_y(s["gasket.bore"] / 2, -1, 1)
        for v in VALVES:
            shape -= pushrod_hole(m, v, z)
    for x, z, _ in bolt_spots(m):
        shape -= b.Pos(x, 0, z) * rod_y(s["head.bolt_hole"] / 2, -1, 1)
    for z in spots:
        shape -= b.Pos(-s["head.edge_bolt_row"], 0, z) * rod_y(s["head.edge_bolt_hole"] / 2, -1, 1)
    return on_deck(m, shape)


def bolt(m: Mechanism, which: str) -> b.Part:
    """Origin under the bolt's head, which points up +Y. Threads are drawn smooth."""
    s = m.spec
    kind = "edge_" if which == "edge" else ""
    size, length = s[f"head_bolt.{kind}size"] / MM, s["head_bolt.edge_length" if kind else f"head_bolt.{which}"] / MM
    thick, tall = s["head_bolt.flange_thickness"], s[f"head_bolt.{kind}hex_height"]
    shape = rod_y(size / 2, -length, 0) + rod_y(s[f"head_bolt.{kind}flange"] / 2, 0, thick)
    return shape + hex_y(s[f"head_bolt.{kind}hex"], thick, thick + tall)


CAST = ("head", "block")  # drawn and checked with coarser port walls
MAKERS = {"head": head, "gasket": gasket} | {f"head_bolt_{k}": partial(bolt, which=k) for k in ("long", "short", "edge")}
