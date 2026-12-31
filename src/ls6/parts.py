"""Every shape, in inches, each in its own pose frame (see kinematics.py). Copies share one shape.

Every size comes from the data file. Surfaces that touch another part (lobe, roller, ball ends,
sockets, tip pad, stem tip, spring ends) are exact. The rest is plausible shape, marked
estimated in the data, and kept clear of its neighbors by `ls6-check`.
"""

from __future__ import annotations

import math
from functools import partial
from typing import NamedTuple

import build123d as b
import numpy as np

from .kinematics import VALVES, Mechanism

LOBE_POINTS = 360


def rod_z(radius: float, length: float, x=0.0, y=0.0, z=0.0) -> b.Part:
    """Cylinder along the crank axis, centered on (x, y, z)."""
    return b.Pos(x, y, z) * b.Cylinder(radius, length)


def rod_y(radius: float, y0: float, y1: float) -> b.Part:
    """Cylinder along +Y from y0 to y1."""
    return b.Pos(0, (y0 + y1) / 2, 0) * b.Rot(90, 0, 0) * b.Cylinder(radius, y1 - y0)


def box(x0, x1, y0, y1, depth, z=0.0) -> b.Part:
    return b.Pos((x0 + x1) / 2, (y0 + y1) / 2, z) * b.Box(x1 - x0, y1 - y0, depth)


class Arc(NamedTuple):
    """True circular arc, angles in degrees."""

    center: tuple[float, float]
    radius: float
    start: float
    end: float

    def at(self, share: float) -> b.Vector:
        a = math.radians(self.start + share * (self.end - self.start))
        x, y = self.center
        return b.Vector(x + self.radius * math.cos(a), y + self.radius * math.sin(a), 0)


def prism(pieces, depth: float, z=0.0) -> b.Part:
    """Outline of points and arcs, joined by straight lines, extruded along the crank axis."""
    edges, ends = [], []
    for piece in pieces:
        if isinstance(piece, Arc):
            edges.append(b.Edge.make_three_point_arc(piece.at(0), piece.at(0.5), piece.at(1)))
            ends.append((piece.at(0), piece.at(1)))
        else:
            ends.append((b.Vector(*map(float, piece), 0),) * 2)
    for (_, here), (there, _) in zip(ends, ends[1:] + ends[:1]):
        if (there - here).length > 1e-7:
            edges.append(b.Edge.make_line(here, there))
    face = b.Face(b.Wire.combine(edges)[0])
    return b.Pos(0, 0, z - depth / 2) * b.extrude(face, depth, dir=(0, 0, 1))


def ball_y(radius: float) -> b.Part:
    """Sphere with its poles on Y. A pole on a socket's edge makes an invalid solid."""
    return b.Rot(90, 0, 0) * b.Sphere(radius)


def turned(points) -> b.Part:
    """(radius, height) polygon revolved about +Y."""
    face = b.Face(b.Wire.make_polygon([b.Vector(x, y, 0) for x, y in points], close=True))
    return b.revolve(face, b.Axis.Y)


def throw(m: Mechanism) -> b.Part:
    """One crank throw, out to the middle of the main journal on each side.

    Rod journal toward +Y, z = 0 at its middle. Throws placed end to end share their journals.
    """
    s = m.spec
    r, half = m.crank_radius, s["crank.rod_journal_width"] / 2
    journal, main_w, cheek = s["crank.rod_journal"] / 2, s["crank.main_journal_width"], s["crank.cheek"]
    end = s["block.bore_spacing"] / 2 - main_w / 2  # outer face of each web
    pin = rod_z(journal, 2 * half + 2 * cheek, y=r)
    for side in (-1, 1):
        pin += rod_z(s["crank.web_at_pin"], cheek, y=r, z=side * (half + cheek / 2))
    corners = [e for e in pin.edges().filter_by(b.GeomType.CIRCLE)
               if abs(e.radius - journal) < 1e-6 and abs(abs(e.center().Z) - half) < 1e-6]
    shape = b.fillet(corners, s["crank.fillet"])
    # Web: a tangent hull around both journals, plus a counterweight sector opposite the throw.
    small, big = s["crank.web_at_pin"], s["crank.web_at_main"]
    lean = math.degrees(math.asin((big - small) / r))
    outline = [Arc((0, r), small, lean, 180 - lean), Arc((0, 0), big, 180 - lean, 360 + lean)]
    spread, weight = s["crank.counterweight_half_angle"], s["crank.counterweight_radius"]
    sector = [(0, 0), Arc((0, 0), weight, -90 - spread, -90 + spread)]
    web = end - half - cheek
    for side in (-1, 1):
        z = side * (half + cheek + web / 2)
        shape += prism(outline, web, z) + prism(sector, web, z)
        shape += rod_z(s["crank.main_journal"] / 2, main_w / 2, z=side * (end + main_w / 4))
        shape -= b.Pos(journal / 2 + 0.05, r, side * m.bore_z) * b.Rot(0, 90, 0) * b.Cylinder(s["crank.oil_hole"] / 2, journal + 0.1)
    return shape - rod_z(s["crank.main_drilling"] / 2, 2 * s["block.bore_spacing"])


def crank_end(m: Mechanism) -> b.Part:
    """The outer half of the first or last main journal. z = 0 at its middle."""
    s = m.spec
    half = s["crank.main_journal_width"] / 2
    return rod_z(s["crank.main_journal"] / 2, half) - rod_z(s["crank.main_drilling"] / 2, 2 * half)


def rod(m: Mechanism) -> b.Part:
    """Origin at the big end center, wrist pin at +Y. The web side of the journal is +Z."""
    s = m.spec
    length, width = s["rod.length"], s["rod.width"]
    big, small = s["rod.big_end"] / 2, s["rod.small_end"] / 2
    bolt_x, head, tall = s["rod.bolt_center"], s["rod.bolt_head"] / 2, s["rod.shoulder"]
    wide, narrow, flange = s["rod.beam_wide"] / 2, s["rod.beam_narrow"] / 2, s["rod.beam_flange"]
    shape = rod_z(big, width) + rod_z(small, width, y=length)
    shape += box(-bolt_x - head, bolt_x + head, -tall, tall, width)
    # I-beam: a tapered bar with a pocket in each face.
    inset = s["rod.pocket_start"] * flange
    y0, y1 = big + inset, length - small - inset
    at = lambda y: wide + (narrow - wide) * y / length  # noqa: E731
    shape += prism([(-wide, 0), (wide, 0), (narrow, length), (-narrow, length)], s["rod.beam_depth"])
    pocket = (s["rod.beam_depth"] - s["rod.beam_web"]) / 2
    a, c = at(y0) - flange, at(y1) - flange
    for side in (-1, 1):
        z = side * (s["rod.beam_web"] / 2 + pocket)
        shape -= prism([(-a, y0), (a, y0), (c, y1), (-c, y1)], 2 * pocket, z)
    # Bearing bore, with a chamfer that clears the journal fillet.
    bore, bevel = (s["crank.rod_journal"] + s["rod.bearing_clearance"]) / 2, s["rod.bore_chamfer"]
    shape -= rod_z(bore, 2 * width)
    shape -= b.Pos(0, 0, width / 2 - bevel / 2) * b.Cone(bore, bore + bevel, bevel)
    shape -= rod_z(s["pin.diameter"] / 2, 2 * width, y=length)  # pressed onto the pin
    for x in (-bolt_x, bolt_x):
        shape += b.Pos(x, 0, 0) * rod_y(s["rod.bolt"] / 2, -tall, tall + s["rod.bolt_end"] * s["rod.bolt"])
        shape += b.Pos(x, 0, 0) * _hex(s["rod.bolt_head"], -tall - s["rod.bolt_head_height"], -tall)
    return shape


def _hex(corners: float, y0: float, y1: float) -> b.Part:
    """Hexagon bolt head along +Y, sized across its corners."""
    flat = b.extrude(b.RegularPolygon(corners / 2, 6), y1 - y0)
    return b.Pos(0, y1, 0) * b.Rot(90, 0, 0) * flat


def pin(m: Mechanism) -> b.Part:
    s = m.spec
    r, inner, half, c = s["pin.diameter"] / 2, s["pin.bore"] / 2, s["pin.length"] / 2, s["pin.chamfer"]
    tube = turned([(inner, -half), (r - c, -half), (r, c - half), (r, half - c), (r - c, half), (inner, half)])
    return b.Rot(90, 0, 0) * tube


def ring_grooves(m: Mechanism) -> list[tuple[float, float]]:
    """(top, height) of each ring, measured in the piston frame."""
    s = m.spec
    y, out = s["piston.compression_height"], []
    for land, ring in (("top_land", "compression_ring"), ("second_land", "compression_ring"), ("third_land", "oil_ring")):
        y -= s[f"piston.{land}"]
        out.append((y, s[f"piston.{ring}"]))
        y -= s[f"piston.{ring}"]
    return out


def piston(m: Mechanism) -> b.Part:
    """Origin at the wrist pin center, crown at +Y."""
    s = m.spec
    r, top, bottom = s["piston.diameter"] / 2, s["piston.compression_height"], -s["piston.skirt_below_pin"]
    under, belt = top - s["piston.crown"], top - s["piston.ring_belt"]
    inner, outer, boss = s["piston.boss_inner"] / 2, s["piston.boss_outer"] / 2, s["piston.boss_radius"]
    panel = s["piston.panel"]
    shape = rod_y(r, belt, top) - rod_y(r - s["piston.wall"], belt - 1, under)
    # Skirt panels on the thrust sides, trimmed flat at the ends of the pin bosses.
    shape += (rod_y(r, bottom, belt) - rod_y(r - panel, bottom - 1, belt + 1)) & box(-r, r, bottom, belt, 2 * outer)
    round_ = rod_y(r - panel / 2, bottom, under)
    for side in (-1, 1):
        mid = side * (inner + outer) / 2
        shape += rod_z(boss, outer - inner, z=mid)
        shape += box(-boss, boss, 0, under, outer - inner, mid) & round_
        shape += box(-r, r, 0, belt, panel, side * (outer - panel / 2)) & round_
    shape -= rod_z((s["pin.diameter"] + s["pin.clearance"]) / 2, 3 * r)
    slack, depth = s["piston.ring_side_clearance"], s["piston.ring_depth"]
    for y, height in ring_grooves(m):
        shape -= rod_y(r + 1, y - height - slack, y + slack) - rod_y(r - depth, y - 1, y + 1)
    return shape


def rings(m: Mechanism) -> b.Part:
    """The three piston rings, loose in their grooves. Same frame as the piston, which they move with."""
    s = m.spec
    inside = s["piston.diameter"] / 2 - s["piston.ring_depth"] + s["piston.ring_side_clearance"]
    shape = b.Part()
    for y, height in ring_grooves(m):
        shape += rod_y(s["piston.ring_diameter"] / 2, y - height, y) - rod_y(inside, y - 1, y + 1)
    return shape


def lobe(m: Mechanism, valve: str) -> b.Part:
    """Nose at +Y, z = 0 at its middle. Bored out where it sits on the core.

    Its outline is a polygon of exact points on the profile. Between points it sits at most
    0.0001 in inside the true curve. A spline outline meshes to 15 times the size.
    """
    s = m.spec
    pts = m.lobes[valve].contour(s["cam.base_radius"], m.roller_radius, LOBE_POINTS)
    face = b.Face(b.Wire.make_polygon([b.Vector(x, y, 0) for x, y in pts], close=True))
    width = s["cam.lobe_width"]
    solid = b.Pos(0, 0, -width / 2) * b.extrude(face, width, dir=(0, 0, 1))
    return solid - rod_z(s["cam.core"] / 2, 2 * width)


def cam_core(m: Mechanism) -> b.Part:
    """The shaft and its journals, one over each main bearing. z = 0 at the first throw's middle."""
    s = m.spec
    step, width = s["block.bore_spacing"], s["cam.journal_width"]
    rows = round(s["block.cylinders"]) // 2
    length, middle = rows * step + width, -(rows - 1) * step / 2
    shape = rod_z(s["cam.core"] / 2, length, z=middle)
    for k in range(rows + 1):
        shape += rod_z(s["cam.journal"] / 2, width, z=step / 2 - k * step)
    return shape - rod_z(s["cam.drilling"] / 2, 2 * length, z=middle)


def lifter(m: Mechanism) -> b.Part:
    """Origin at the lower pushrod ball center."""
    s = m.spec
    axle = -(s["lifter.seat_height"] - m.roller_radius)
    r, rim, side = s["lifter.body"] / 2, s["lifter.rim"], s["lifter.roller_side_gap"]
    body = rod_y(r, axle - s["lifter.skirt"], rim)
    flat, low = s["lifter.flat"] / 2, rim - s["lifter.flat_length"]
    for x in (-1, 1):
        body -= box(min(x * flat, x), max(x * flat, x), low, 1, 2)
    slot = axle + m.roller_radius + side
    band, height = (low + slot) / 2, s["lifter.oil_band_height"] / 2
    body -= rod_y(1, band - height, band + height) - rod_y(r - s["lifter.oil_band_depth"], band - 1, band + 1)
    body -= box(-1, 1, axle - 1, slot, s["lifter.roller_width"] + 2 * side)
    body -= rod_y(s["lifter.rim_bore"] / 2, 0, 1) + ball_y(s["pushrod.ball"] / 2 + s["pushrod.film"])
    pin = rod_z(s["lifter.axle"] / 2, 2 * r, y=axle) & rod_y(r, axle - 1, axle + 1)
    return body + pin + rod_z(m.roller_radius, s["lifter.roller_width"], y=axle)


def pushrod(m: Mechanism) -> b.Part:
    """Origin at the lower ball center, upper ball at +Y."""
    s = m.spec
    ball, length, neck = s["pushrod.ball"] / 2, s["pushrod.center_distance"], s["pushrod.neck_length"]
    shape = rod_y(s["pushrod.tube"] / 2, neck, length - neck) + rod_y(s["pushrod.neck"] / 2, 0, length)
    shape += ball_y(ball) + b.Pos(0, length, 0) * ball_y(ball)
    return shape - rod_y(s["pushrod.oil_hole"] / 2, -1, length + 1)


def rocker(m: Mechanism) -> b.Part:
    """Origin at the pivot, valve closed.

    Drawn with the valve arm along +X, then turned into place. Seen from the rocker, the valve
    stem, bolt and retainer all swing about 10 degrees either side of +Y through the lift.
    """
    s = m.spec
    pad = m.pad - m.pivot
    arm_angle = math.degrees(math.atan2(pad[1], pad[0]))
    arm, r = float(np.hypot(*pad)), s["rocker.pad_radius"]
    ball = m.upper_ball(0.0)[0] - m.pivot
    a = math.radians(-arm_angle)
    ball = (ball[0] * math.cos(a) - ball[1] * math.sin(a), ball[0] * math.sin(a) + ball[1] * math.cos(a))
    hub, cup, nose = s["rocker.hub"] / 2, s["rocker.cup"] / 2, s["rocker.nose_height"]
    # The socket opens along the middle of the pushrod's swing.
    swing = float(m.rocker_turn(s["rocker.design_lift"] / s["rocker.ratio"])[0])
    mouth = -arm_angle - swing / 2
    inner = Arc(ball, cup, mouth, mouth).at(0)
    half, rear = s["rocker.pad_half_angle"], -s["rocker.belly_rear"] * hub
    side = [
        Arc((arm, 0), r, -90 - half, -90 + half),  # tip pad
        (arm + s["rocker.nose_top"] * r, nose - r), (0, s["rocker.top_edge"] * hub),
        Arc(ball, cup, mouth + 90, mouth + 180),
        (inner.X, inner.Y), (rear, rear),
        (s["rocker.belly_front_across"] * hub, -s["rocker.belly_front_down"] * hub),
    ]
    slot, thick = s["rocker.slot_half_length"], s["rocker.hub_width"]
    top = [
        (-2, s["rocker.cup_width"] / 2), (ball[0] + cup, s["rocker.cup_width"] / 2), (-slot, thick / 2),
        (slot, thick / 2), (arm - r, s["rocker.nose_width"] / 2), (3, s["rocker.nose_width"] / 2),
    ]
    plan = b.Rot(90, 0, 0) * prism(top + [(x, -w) for x, w in reversed(top)], 4)
    shape = (prism(side, thick) + rod_z(hub, thick)) & plan
    shape -= box(-slot, slot, -1, 1, s["rocker.slot"])
    shape -= rod_z((s["rocker.trunnion"] + s["rocker.trunnion_clearance"]) / 2, 2)
    shape -= b.Pos(*ball, 0) * b.Rot(0, 0, mouth) * ball_y(s["pushrod.ball"] / 2 + s["pushrod.film"])
    return b.Rot(0, 0, arm_angle) * shape


def trunnion(m: Mechanism) -> b.Part:
    """Fixed shaft and bolt the rocker turns on. Origin at the pivot, bolt head at +Y."""
    s = m.spec
    seat, slot = s["rocker.bolt_seat"], s["rocker.slot"]
    shape = rod_z(s["rocker.trunnion"] / 2, s["rocker.trunnion_length"]) - box(-1, 1, seat, 1, slot)
    shape += rod_y(s["rocker.bolt"] / 2, -s["rocker.bolt_reach"], seat)
    return shape + _hex(s["rocker.bolt_head"], seat, seat + s["rocker.bolt_head_height"])


def valve(m: Mechanism, which: str) -> b.Part:
    """Origin at the center of the valve face, stem along +Y."""
    s = m.spec
    r, stem, length = s[f"valve.{which}_diameter"] / 2, s["valve.stem"] / 2, s[f"valve.{which}_length"]
    margin, seat, bevel = s["valve.margin"], s["valve.seat_width"], s["valve.tip_chamfer"]
    start, end = np.array([r - seat, margin + seat]), np.array([stem, s["valve.tulip"] * r])
    # Tulip: leaves the seat nearly flat and meets the stem straight.
    wide, tall = start[0] - stem, end[1] - start[1]
    p1 = start + [-s["valve.tulip_across"] * wide, s["valve.tulip_rise"] * tall]
    p2 = np.array([stem, start[1] + s["valve.tulip_neck"] * tall])
    t = np.linspace(0, 1, 25)[:, None]
    tulip = (1 - t) ** 3 * start + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t**2 * p2 + t**3 * end
    groove, deep, half = length - s["valve.groove_below_tip"], s["valve.groove_depth"], s["valve.groove_height"] / 2
    return turned(
        [(0, 0), (r, 0), (r, margin)] + [tuple(map(float, p)) for p in tulip]
        + [(stem, groove - half), (stem - deep, groove - half), (stem - deep, groove + half), (stem, groove + half)]
        + [(stem, length - bevel), (stem - bevel, length), (0, length)]
    )


def retainer(m: Mechanism) -> b.Part:
    """Retainer and its split locks. Origin at the valve's stem tip, stem along +Y."""
    s = m.spec
    film, under = s["spring.lock_film"], -s["spring.tip_to_retainer"]
    hub, wide, lock = s["spring.retainer_hub"] / 2, s["spring.retainer_diameter"] / 2, s["spring.lock_outside"] / 2
    step, flange = under - s["spring.retainer_step"], under + s["spring.retainer_thickness"]
    top = flange + s["spring.retainer_hub_height"]
    hole = s["valve.stem"] / 2 + film
    groove, half = -s["valve.groove_below_tip"], s["valve.groove_height"] / 2 - film
    bead = s["valve.stem"] / 2 - s["valve.groove_depth"] + film
    high = top + s["spring.lock_height"]
    shape = turned([
        (hole, step), (hub, step), (hub, under), (wide, under), (wide, flange), (hub, flange), (hub, top),
        (lock, top), (lock, high), (hole, high), (hole, groove + half), (bead, groove + half),
        (bead, groove - half), (hole, groove - half),
    ])
    return shape - box(-lock, lock, top, high + 1, s["spring.lock_split"])


class Spring:
    """Beehive spring with closed, ground ends. Origin at the seat, axis along +Y.

    The wire height is dead_pitch * turn + extra * blend(turn). Compressing only changes
    `extra`, so every point moves in a straight line and one morph target is exact.
    """

    SAMPLES = 10  # path points per turn

    def __init__(self, m: Mechanism):
        s = m.spec
        self.wire = s["spring.wire"]
        self.height = s["spring.installed_height"]
        self.coils = s["spring.coils"]
        self.ground = s["spring.ground"]
        self.base = (s["spring.base_diameter"] - self.wire) / 2
        self.top = (s["spring.top_diameter"] - self.wire) / 2
        self.dead_pitch = s["spring.closed_pitch"] * self.wire
        self.closed, self.opening = s["spring.closed_turns"], s["spring.blend_turns"]
        self.taper = s["spring.taper_start"]
        self.reach = float(self._blend(self.coils))

    def _blend(self, turn):
        """Integral of a smooth 0 to 1 to 0 window: zero over the closed turns at each end."""
        t = np.linspace(0, self.coils, 2001)
        up = np.clip((t - self.closed) / self.opening, 0, 1)
        down = np.clip((self.coils - self.closed - t) / self.opening, 0, 1)
        window = (up * up * (3 - 2 * up)) * (down * down * (3 - 2 * down))
        total = np.r_[0, np.cumsum((window[1:] + window[:-1]) / 2 * np.diff(t))]
        return np.interp(turn, t, total)

    def extra(self, lift: float) -> float:
        free = self.height - lift + 2 * self.ground - self.wire
        return (free - self.dead_pitch * self.coils) / self.reach

    def coil_gap(self, lift: float) -> float:
        """Clear space between active coils."""
        return self.dead_pitch + self.extra(lift) - self.wire

    def center(self, turn, lift: float = 0.0):
        return self.wire / 2 - self.ground + self.dead_pitch * turn + self.extra(lift) * self._blend(turn)

    def radius(self, turn):
        # Constant up to the taper, then narrowing toward the retainer.
        u = np.clip((np.asarray(turn) / self.coils - self.taper) / (1 - self.taper), 0, 1)
        return self.base + (self.top - self.base) * u * u * (3 - 2 * u)

    def solid(self) -> b.Part:
        t = np.linspace(0, self.coils, round(self.coils * self.SAMPLES) + 1)
        a, r, y = 2 * np.pi * t, self.radius(t), self.center(t)
        path = b.Spline(*[(float(p), float(q), float(w)) for p, q, w in zip(r * np.cos(a), y, r * np.sin(a))])
        wire = b.sweep(b.Plane(origin=path @ 0, z_dir=path % 0) * b.Circle(self.wire / 2), path=path)
        return wire & rod_y(2 * self.base, 0, self.height)

    def morph(self, points: np.ndarray, lift: float) -> np.ndarray:
        """Move of each surface point (inches) from closed to `lift`."""
        frac = (np.arctan2(points[:, 2], points[:, 0]) / (2 * np.pi)) % 1.0
        turns = np.clip(frac[:, None] + np.arange(-1, int(self.coils) + 2), 0, self.coils)
        off = np.hypot(
            points[:, 1:2] - self.center(turns),
            np.hypot(points[:, 0], points[:, 2])[:, None] - self.radius(turns),
        )
        turn = turns[np.arange(len(points)), off.argmin(axis=1)]
        move = np.zeros_like(points)
        move[:, 1] = self.center(turn, lift) - self.center(turn)
        return move


def spring(m: Mechanism) -> b.Part:
    return Spring(m).solid()


def bore(m: Mechanism) -> b.Face:
    """Reference surface only: the wall of the cylinder, open at both ends."""
    s = m.spec
    deck = s["block.deck_height"]
    wall = rod_y(s["block.bore"] / 2, deck - s["block.bore_length"], deck)
    return wall.faces().filter_by(b.GeomType.CYLINDER)[0]


def deck(m: Mechanism) -> b.Face:
    """One cylinder's share of the deck, reaching halfway to its neighbors along the crank."""
    s = m.spec
    across = s["block.bore"] + 2 * s["block.deck_border"]
    plate = b.Rectangle(across, s["block.bore_spacing"]) - b.Circle(s["block.bore"] / 2)
    return (b.Pos(0, s["block.deck_height"], 0) * b.Rot(90, 0, 0) * plate).faces()[0]


def block(m: Mechanism) -> b.Part:
    """One bank's bores and deck as one solid, used only by the intersection check.

    A bar as wide as the bore spacing, under a wider deck plate. Same frame as the bank's first bore.
    """
    s = m.spec
    deck, r, step = s["block.deck_height"], s["block.bore"] / 2, s["block.bore_spacing"]
    half, bottom = r + s["block.deck_border"], deck - s["block.bore_length"]
    rows = round(s["block.cylinders"]) // 2
    long, middle = (rows - 1) * step + 2 * half, -(rows - 1) * step / 2
    shape = box(-step / 2, step / 2, bottom, deck, long, middle)
    shape += box(-half, half, deck - s["block.deck_plate"], deck, long, middle)
    for k in range(rows):
        shape -= b.Pos(0, 0, -k * step) * rod_y(r, bottom - 1, deck + 1)
    return shape


MAKERS = {
    "throw": throw, "crank_end": crank_end, "rod": rod, "pin": pin, "piston": piston, "rings": rings,
    "cam_core": cam_core, "lifter": lifter, "pushrod": pushrod, "rocker": rocker, "trunnion": trunnion,
    "retainer": retainer, "spring": spring, "bore": bore, "deck": deck, "block": block,
} | {f"lobe_{v}": partial(lobe, valve=v) for v in VALVES} | {f"valve_{v}": partial(valve, which=v) for v in VALVES}


def make(m: Mechanism, shape: str) -> b.Shape:
    return MAKERS[shape](m)


def make_and_list(m: Mechanism, shape: str) -> tuple[b.Shape, set[str]]:
    """The shape, and every dimension its code read to make it."""
    spec, seen = m.spec, set()

    class Recorder:
        def __getitem__(self, key):
            seen.add(key)
            return spec[key]

        def __getattr__(self, attribute):
            return getattr(spec, attribute)

    m.spec = Recorder()
    try:
        return make(m, shape), seen
    finally:
        m.spec = spec
