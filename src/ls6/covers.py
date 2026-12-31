"""The intake manifold, fuel rails and the red covers over them. Engine frame, driver side.

The passenger side's rail and cover are the driver side's turned half round, like the heads. Every
outside shape here was drawn by eye from photos of the real parts, so all of it is marked estimated.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np
from scipy.interpolate import CubicSpline

from . import block, castings
from .castings import port, rows
from .ends import bolt_holes
from .kinematics import Mechanism
from .solids import box, prism, rod_y, rod_z

LONG = 30  # further than any cut needs to reach

# Letters on a grid 20 units high, drawn for this model from photos of the covers. Each is an outline
# of (across, up, corner radius), then any holes. Their real size, slant and depth are in the data.
HIGH, GAP = 20, 5
LETTERS = {
    "C": [[(0, 0, 8), (27, 0, 0), (27, 5, 0), (6, 5, 3), (6, 15, 3), (27, 15, 0), (27, 20, 0), (0, 20, 8)]],
    "O": [[(0, 0, 8), (28, 0, 8), (28, 20, 8), (0, 20, 8)], [(6, 5, 3), (22, 5, 3), (22, 15, 3), (6, 15, 3)]],
    "R": [[(0, 0, 0), (6, 0, 0), (6, 6, 0), (13, 6, 0), (20, 0, 0), (29, 0, 0), (22, 6, 0), (28, 6, 4), (28, 20, 7), (0, 20, 0)],
          [(6, 11, 0), (22, 11, 2), (22, 15, 2), (6, 15, 0)]],
    "V": [[(10, 0, 0), (18, 0, 0), (29, 20, 0), (22, 20, 0), (14, 5, 0), (6, 20, 0), (-1, 20, 0)]],
    "E": [[(0, 0, 0), (27, 0, 0), (27, 5, 0), (6, 5, 0), (6, 8, 0), (25, 8, 0), (25, 12, 0), (6, 12, 0), (6, 15, 0), (27, 15, 0), (27, 20, 0), (0, 20, 0)]],
    "T": [[(11, 0, 0), (17, 0, 0), (17, 15, 0), (28, 15, 0), (28, 20, 0), (0, 20, 0), (0, 15, 0), (11, 15, 0)]],
    "5": [[(0, 0, 0), (22, 0, 6), (22, 12, 5), (6, 12, 0), (6, 15, 0), (21, 15, 0), (21, 20, 0), (0, 20, 0), (0, 8, 0), (16, 8, 1), (16, 5, 1), (0, 5, 0)]],
    ".": [[(0, 0, 0), (5, 0, 0), (5, 5, 0), (0, 5, 0)]],
    "7": [[(3, 0, 0), (10, 0, 0), (22, 16, 0), (22, 20, 0), (0, 20, 0), (0, 15, 0), (14, 15, 0)]],
    "L": [[(0, 0, 0), (20, 0, 0), (20, 5, 0), (6, 5, 0), (6, 20, 0), (0, 20, 0)]],
}
NAME, SIZE = "CORVETTE", "5.7L"


# ----------------------------------------------------------------- lettering


def _loop(points) -> b.Face:
    """A closed outline with some corners rounded."""
    face = b.make_face(b.Polyline(*[(x, y) for x, y, _ in points], close=True))
    for radius in sorted({r for _, _, r in points if r}):
        spots = [(x, y) for x, y, r in points if r == radius]
        corners = [v for v in face.vertices() if any(math.hypot(v.X - x, v.Y - y) < 1e-6 for x, y in spots)]
        face = b.fillet(corners, radius)
    return face


def letters(text: str, slant: float) -> list[tuple[str, b.Sketch, float]]:
    """Each letter, slanted and set in place on the grid, with where it starts."""
    out, x = [], 0
    for char in text:
        outline, *holes = LETTERS[char]
        out.append((char, x, [outline, *holes]))
        x += max(p[0] for p in outline) + GAP
    lean = math.tan(math.radians(slant))
    made = []
    for char, start, loops in out:
        shape = _loop(loops[0])
        for hole in loops[1:]:
            shape = shape - _loop(hole)
        made.append((char, _sheared(shape, lean, start), start))
    return made


def _sheared(shape, lean: float, start: float):
    """Slant a flat outline to the right and slide it into place. Arcs become splines."""
    move = b.Matrix([[1, lean, 0, start], [0, 1, 0, 0], [0, 0, 1, 0]])
    return shape.transform_geometry(move)


def text_width(text: str) -> float:
    return sum(max(p[0] for p in LETTERS[c][0]) + GAP for c in text) - GAP


# -------------------------------------------------------------------- covers


class Panel:
    """The cover's curved section, front view: level at its inboard edge, falling away outboard."""

    def __init__(self, m: Mechanism):
        s = m.spec
        spots = np.array([[s[f"cover.{p}_x"], s[f"cover.{p}_y"]] for p in ("inner", "shoulder", "outer")])
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spots, axis=0), axis=1))]
        ends = [np.array([math.cos(a), math.sin(a)]) for a in (math.radians(-s["cover.inner_fall"]), math.radians(-s["cover.outer_fall"]))]
        self.curve = CubicSpline(along, spots, bc_type=((1, ends[0]), (1, ends[1])))
        self.end = along[-1]
        self.front, self.rear = s["cover.front"], s["cover.front"] - s["cover.length"]
        self.x0, self.x1 = spots[0][0], spots[-1][0]

    def line(self, deep: float) -> b.Edge:
        """The curve, moved this far under the surface."""
        at = np.linspace(0, self.end, 9)
        p, way = self.curve(at), self.curve(at, 1)
        way = way / np.linalg.norm(way, axis=1)[:, None]
        p = p + deep * np.c_[way[:, 1], -way[:, 0]]
        return b.Edge.make_spline([b.Vector(*map(float, q), 0) for q in p])

    def layer(self, top: float, bottom: float) -> b.Part:
        """Everything between two depths under the surface, over the cover's whole length."""
        a, c = self.line(top), self.line(bottom)
        sides = [b.Edge.make_line(a @ 0, c @ 0), b.Edge.make_line(a @ 1, c @ 1)]
        face = b.Face(b.Wire.combine([a, c, *sides])[0])
        return b.Pos(0, 0, self.rear - 1) * b.extrude(face, self.front - self.rear + 2, dir=(0, 0, 1))

    def height(self, x: float) -> float:
        at = np.linspace(0, self.end, 400)
        p = self.curve(at)
        return float(np.interp(x, p[:, 0], p[:, 1]))


def page(x: float, z: float) -> b.Plane:
    """The cover from above, read from its own fender: across runs rearward, up runs inboard."""
    return b.Plane(origin=(x, 0, z), x_dir=(0, 0, -1), z_dir=(0, 1, 0))


def _words(m: Mechanism, text: str, high: float, x: float, z: float) -> b.Part:
    scale = high / HIGH
    flat = [b.scale(sketch, scale) for _, sketch, _ in letters(text, m.spec["cover.slant"])]
    return b.Part() + [b.extrude(page(x, z) * f, LONG) for f in flat]


def _name(m: Mechanism) -> b.Part:
    s = m.spec
    return _words(m, NAME, s["cover.letter_height"], s["cover.letters_x"], s["cover.front"] - s["cover.letters_in"])


def cover(m: Mechanism, far: bool) -> b.Part:
    """The red panel. Its two sides differ only in the hole at the end of the name."""
    s, panel = m.spec, Panel(m)
    middle, long, wide = (panel.front + panel.rear) / 2, s["cover.length"], panel.x1 - panel.x0

    def outline(inset):
        flat = b.RectangleRounded(long - 2 * inset, wide - 2 * inset, s["cover.corner"] - inset)
        notch = b.Pos(-long / 2 + s["cover.notch_in"], -wide / 2) * b.RectangleRounded(s["cover.notch_long"] + 2 * inset, 2 * (s["cover.notch_deep"] + inset), s["cover.notch_corner"])
        return b.extrude(page((panel.x0 + panel.x1) / 2, middle) * (flat - notch), LONG)

    edge = outline(0)
    shape = panel.layer(0, s["cover.thickness"]) & edge
    shape += (panel.layer(0, s["cover.rim"]) & edge) - outline(s["cover.thickness"])
    # Raised ribs either side of the raised engine size.
    ribs, raised = [], panel.layer(-s["cover.relief"], s["cover.thickness"] / 2)
    for k in range(round(s["cover.ribs"])):
        x = s["cover.rib_x"] + k * s["cover.rib_step"]
        for way in (1, -1):
            z = middle + way * (s["cover.rib_gap"] + s["cover.rib_long"]) / 2
            ribs.append(b.extrude(page(x, z) * b.SlotOverall(s["cover.rib_long"], s["cover.rib_wide"]), LONG))
    tall = s["cover.size_height"]
    lean = tall * math.tan(math.radians(s["cover.slant"]))
    ribs.append(_words(m, SIZE, tall, s["cover.size_x"] + tall / 2, middle + (text_width(SIZE) * tall / HIGH + lean) / 2))
    shape += [raised & rib for rib in ribs]
    shape -= panel.layer(-1, s["cover.recess"]) & _name(m)
    x, z = s["cover.hole_x"], panel.rear + s["cover.hole_in"]
    if far:
        shape -= b.Pos(x, 0, z) * rod_y(s["cover.filler_hole"] / 2, 0, LONG)
    else:
        slot = s["cover.slot"] / 2
        shape -= [b.Pos(x, 0, z) * rod_y(s["cover.keyhole"] / 2, 0, LONG), box(0, x, 0, LONG, 2 * slot, z)]
    # Posts that stand on the fuel rail.
    top = s["fuel_rail.y"] + s["fuel_rail.tall"] / 2
    x = s["fuel_rail.x"]
    for z in posts(m):
        shape += b.Pos(x, 0, z) * rod_y(s["cover.post"] / 2, top, panel.height(x) - s["cover.thickness"] / 2)
    return shape


def lettering(m: Mechanism) -> b.Part:
    """The black name, lying in the bottom of its recess."""
    s = m.spec
    return Panel(m).layer(s["cover.recess"] - s["cover.inlay"], s["cover.recess"]) & _name(m)


def posts(m: Mechanism) -> list[float]:
    """Between cylinders, so they miss the injectors."""
    spots = [z + m.bore_z for z in rows(m)]
    return [(spots[0] + spots[1]) / 2, (spots[-2] + spots[-1]) / 2]


# -------------------------------------------------------------------- intake


def port_spots(m: Mechanism) -> list[tuple[int, float]]:
    """Each intake port's side and place along the crank. The passenger side is the driver side turned round."""
    near = [z + m.bore_z + m.spec["head.intake_port_z"] for z in rows(m)]
    return [(1, z) for z in near] + [(-1, rows(m)[-1] - z) for z in near]


def port_center(m: Mechanism) -> np.ndarray:
    """The middle of a driver side intake port, front view, on the face the manifold bolts to."""
    s = m.spec
    return m.to_engine([[-s["head.intake_face"], s["block.deck_height"] + s["head.intake_port_height"]]], 0)[0][:2]


def _intake_runner(m: Mechanism, z: float, wall=0) -> b.Part:
    """Up out of the head and over into the plenum."""
    s = m.spec
    x, y = map(float, port_center(m))
    start = (x, y, 180 - m.bank, s["head.intake_port_width"], s["head.intake_port_tall"], z, s["head.intake_port_corner"], s["head.intake_port_arch"])
    end = (s["intake.runner_x"], s["intake.runner_y"], 180, s["intake.runner_width"], s["intake.runner_tall"], z, s["intake.runner_corner"], s["intake.runner_corner"])
    return port(start, end, wall)


def injector(m: Mechanism) -> tuple[np.ndarray, np.ndarray]:
    """Where an injector's axis starts, in the fuel rail, and which way it points. Front view."""
    s = m.spec
    turn = math.radians(s["fuel_rail.injector_angle"])
    return np.array([s["fuel_rail.x"], s["fuel_rail.y"]]), np.array([-math.sin(turn), -math.cos(turn)])


def _along_injector(m: Mechanism, z: float, radius: float, start: float, end: float) -> b.Part:
    p, way = injector(m)
    plane = b.Plane(origin=(*map(float, p), z), x_dir=(0, 0, 1), z_dir=(*map(float, way), 0))
    return plane * b.Pos(0, 0, (start + end) / 2) * b.Cylinder(radius, end - start)


def intake(m: Mechanism) -> b.Part:
    s, half_turn = m.spec, b.Rot(0, 180, 0)
    wall, thick = s["intake.wall"], s["intake.flange"]
    front, rear = s["intake.front"], s["intake.rear"]
    long, middle = front - rear, (front + rear) / 2
    half, low, high = s["intake.half_width"], s["intake.bottom"], s["intake.top"]
    side = [(half - s["intake.taper"], low), (half, high - s["intake.shoulder"]), (half - s["intake.shoulder"], high)]
    shape = prism(side + [(-x, y) for x, y in reversed(side)], long, middle)
    hollow = b.Pos(0, 0, middle) * b.extrude(b.offset(_section(shape, middle), -wall), long / 2 - wall, both=True)
    airs, adds = [hollow], []
    x, y = map(float, port_center(m))
    turn = math.radians(180 - m.bank)
    face = lambda z: b.Plane(origin=(x, y, z), x_dir=(0, 0, 1), z_dir=(math.cos(turn), math.sin(turn), 0))  # noqa: E731
    lower, upper = s["intake.flange_below"], s["intake.flange_above"]
    keep = face(0) * b.Pos(0, 0, LONG / 2) * b.Box(2 * LONG, 2 * LONG, LONG)
    for way, z in port_spots(m):
        place = b.Rot(0, 0, 0) if way > 0 else half_turn
        z = way * z
        adds.append(place * (_intake_runner(m, z, wall) & keep))
        airs.append(place * _intake_runner(m, z))
        tip = s["fuel_rail.injector_long"]
        adds.append(place * _along_injector(m, z, s["intake.boss"] / 2, tip, tip + s["intake.boss_long"]))
        airs.append(place * _along_injector(m, z, s["fuel_rail.injector_body"] / 2, 0, tip))
    for place, z in ((b.Rot(0, 0, 0), middle), (half_turn, -middle)):
        rail = b.Pos(0, (upper - lower) / 2, thick / 2) * b.Box(long, lower + upper, thick)
        adds.append(place * (face(z) * rail))
    # A ridge along the top, where the runners from both sides open into the plenum.
    ridge, crest = s["intake.ridge"] / 2, s["intake.runner_y"] + s["intake.runner_tall"] / 2 + wall
    outline = b.Pos(0, (high + crest) / 2 - ridge / 2, rear) * b.RectangleRounded(2 * ridge, crest - high + ridge, s["intake.shoulder"] / 2)
    adds.append(b.extrude(outline, long))
    airs.append(box(wall - ridge, ridge - wall, high - 1, crest - wall, long - 2 * wall, middle))
    neck = s["intake.neck"] / 2
    height, out = s["intake.throttle_y"], s["intake.neck_front"]
    adds += [rod_z(neck, out - front + wall, 0, height, (out + front - wall) / 2)]
    adds.append(throttle_flange(m, out - thick, out))
    airs.append(rod_z(s["intake.throttle"] / 2, out - front + 2, 0, height, (out + front) / 2))
    airs += bolt_holes(m, "throttle", throttle_spots(m), throttle_seat(m), -1)
    # The ports sit low, so the runners' outsides are cut back to pass over the ledge the small head bolts sit on.
    edge, over = s["head.deck_inboard"], s["head.ledge"] + s["intake.ledge_gap"]
    ledge = castings.on_deck(m, box(-edge - s["intake.ledge_gap"], -s["head.intake_face"], over - 1, over, 2 * LONG))
    airs += [block.on_bank(m, side, ledge) for side in block.SIDES]
    return shape + adds - airs


def throttle_spots(m: Mechanism) -> list[tuple[float, float]]:
    """Two bolts above and one below, seen from the front."""
    s = m.spec
    r, y = s["throttle.bolt_circle"] / 2, s["intake.throttle_y"]
    return [(r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in (30, 150, 270)]


def throttle_flange(m: Mechanism, start: float, end: float) -> b.Part:
    """The three-bolt flange both the manifold and the throttle body have, between two places along the crank."""
    s = m.spec
    rounds = [b.Pos(*spot) * b.Edge.make_circle(s["throttle.ear"] / 2) for spot in throttle_spots(m)]
    # Wider than the neck. Were they the same, the two round faces would coincide and the join would lose an ear.
    rounds.append(b.Pos(0, s["intake.throttle_y"]) * b.Edge.make_circle(s["intake.neck"] / 2 + s["throttle.lip"]))
    return b.Pos(0, 0, start) * b.extrude(b.make_hull(rounds), end - start, dir=(0, 0, 1))


def throttle_seat(m: Mechanism) -> float:
    return m.spec["intake.neck_front"] + m.spec["throttle.flange"]


def _section(shape: b.Part, z: float):
    found = b.section(shape, section_by=b.Plane((0, 0, z), z_dir=(0, 0, 1)))
    return b.Pos(0, 0, -z) * found


def fuel_rail(m: Mechanism) -> b.Part:
    """The driver side's, with its four injectors."""
    s = m.spec
    spots = [z for way, z in port_spots(m) if way > 0]
    front, rear = spots[0] + s["fuel_rail.past"], spots[-1] - s["fuel_rail.past"]
    outline = b.Pos(s["fuel_rail.x"], s["fuel_rail.y"], rear) * b.RectangleRounded(s["fuel_rail.wide"], s["fuel_rail.tall"], s["fuel_rail.corner"])
    shape = b.extrude(outline, front - rear)
    for z in spots:
        shape += [
            _along_injector(m, z, s["fuel_rail.injector"] / 2, 0, s["fuel_rail.injector_long"]),
            _along_injector(m, z, s["fuel_rail.injector_body"] / 2, s["fuel_rail.tall"], s["fuel_rail.tall"] + s["fuel_rail.injector_body_long"]),
        ]
    return shape


MAKERS = {"intake": intake, "fuel_rail": fuel_rail, "cover_lettering": lettering} | {
    f"cover_{side}": partial(cover, far=side == "passenger") for side in ("driver", "passenger")
}
