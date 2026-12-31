"""The oil system: pump, pickup tube, windage tray, pan and filter.

The pump sits around the crank sprocket, which turns its inner gear. Eight teeth inside nine carry
oil round in the gaps between them. The inner gear's outline is the path the outer ring's round
teeth sweep as both turn, so every tooth of one is always against the other. The distance between
their centers comes from the volume the pump is listed to move, measured on the gaps themselves.

Unless a shape says otherwise it is in the engine frame along the crank, z = 0 at the first throw.
Depths of the pan count down from the block's oil pan rail, and its lengths forward from the block's
rear face, as the drawing they come from does.
"""

from __future__ import annotations

import math
from functools import partial

import build123d as b
import numpy as np
from scipy.optimize import brentq

from . import timing
from .ends import block_rear, small_bolt
from .glb import MM
from .kinematics import Mechanism
from .solids import Arc, box, hex_y, prism, rod_y, rod_z, turned

LONG = 40  # further than any cut needs to reach
SIDES = (1, -1)  # driver, passenger


# -------------------------------------------------------------------- pump gears


def way(degrees) -> np.ndarray:
    a = np.radians(degrees)
    return np.stack([np.cos(a), np.sin(a)], axis=-1)


class Rotors:
    """The outlines of both gears. Angles are in degrees, counterclockwise from +X."""

    def __init__(self, spec, offset: float | None = None):
        s = spec
        self.inner, self.outer = round(s["oil_pump.inner_teeth"]), round(s["oil_pump.outer_teeth"])
        if self.outer != self.inner + 1:
            raise ValueError("the outer ring must have one tooth more than the inner gear")
        self.offset = s["oil_pump.offset"] if offset is None else offset
        self.lobe, self.thick = s["oil_pump.lobe"], s["oil_pump.gear"] / MM
        self.circle = s["oil_pump.root"] + self.offset + self.lobe  # the centers of the outer ring's teeth
        self.root = self.circle + 2 * self.offset - self.lobe  # between them, where the inner gear's tips just reach
        self.step = 360 / self.outer
        # Half the angle each outer tooth takes up, seen from the ring's center and from its own.
        r, c = self.root, self.circle
        self.half = math.degrees(math.acos((c * c + r * r - self.lobe**2) / (2 * c * r)))
        x, y = r * way(self.half) - [c, 0]
        self.reach = math.degrees(math.atan2(y, x))

    def gear(self, at, inside: float = 0) -> np.ndarray:
        """Points on the inner gear, in its own frame, or this far inside its outline."""
        a, k = np.radians(at), self.outer
        c, e = self.circle, self.offset
        middle = c * way(at) - e * way(k * np.asarray(at))
        along = np.stack([-c * np.sin(a) + e * k * np.sin(k * a), c * np.cos(a) - e * k * np.cos(k * a)], axis=-1)
        along /= np.linalg.norm(along, axis=-1, keepdims=True)
        return middle - (self.lobe + inside) * np.stack([along[..., 1], -along[..., 0]], axis=-1)

    def gap(self, toward: float, tooth: int) -> float:
        """Area between the gears from one outer tooth to the next, with the ring's center `toward` this way from the gear's."""
        first = (toward - 180) / self.outer + tooth * self.step
        center, n = self.offset * way(toward), 400
        gear = self.gear(np.linspace(first, first + self.step, n))
        sides = []
        for at, touch, turn in ((first + self.step, gear[-1], -1), (first, gear[0], 1)):
            middle = center + self.circle * way(at)
            ends = [touch - middle, center + self.root * way(at + turn * self.half) - middle]
            start, end = (math.degrees(math.atan2(y, x)) for x, y in ends)
            sides.append(middle + self.lobe * way(start + np.linspace(0, (end - start + 180) % 360 - 180, n)))
        root = center + self.root * way(np.linspace(first + self.step - self.half, first + self.half, n))
        x, y = np.vstack([gear, sides[0], root, sides[1][::-1]]).T
        return abs(float(np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)))) / 2

    def volume(self) -> float:
        """Moved in one turn of the crank. Each gap opens and closes once while the crank turns outer / inner times."""
        # One tooth's turn covers every position. A gap is widest at the start of it and tightest halfway.
        areas = [self.gap(at, k) for at in np.linspace(0, 360 / self.inner, 9) for k in range(self.outer)]
        return self.inner * (max(areas) - min(areas)) * self.thick


def solve_offset(spec) -> float:
    """How far apart the gears' centers must be to move the listed volume."""
    want = spec["oil_pump.volume"]
    return brentq(lambda e: Rotors(spec, e).volume() - want, want / 9, want / 6, xtol=1e-6)


def pump_faces(m: Mechanism) -> dict[str, float]:
    """Along the crank: the back of the pump, the front of its back plate, the end of the space for the gears, and its front."""
    s = m.spec
    back = timing.front(m) + s["oil_pump.forward"]
    plate = back + s["oil_pump.plate"]
    pocket = plate + s["oil_pump.gear"] / MM + 2 * s["oil_pump.side_gap"]
    return {"back": back, "plate": plate, "pocket": pocket, "front": pocket + s["oil_pump.front_wall"]}


def pump_inner(m: Mechanism) -> b.Part:
    """Turns with the crank, straight up in line with the first throw."""
    s, at, rotors = m.spec, pump_faces(m), Rotors(m.spec)
    count = 24 * rotors.inner
    points = rotors.gear(np.arange(count) * 360 / count, s["oil_pump.tooth_gap"])
    face = b.Face(b.Wire([b.Edge.make_spline([b.Vector(*map(float, p), 0) for p in points], periodic=True)]))
    z = (at["plate"] + at["pocket"]) / 2
    shape = b.Pos(0, 0, z - rotors.thick / 2) * b.extrude(face, rotors.thick, dir=(0, 0, 1))
    return shape - rod_z(s["sprocket.crank_hub"] / 2 + s["oil_pump.bore_gap"], LONG)


def pump_ring(m: Mechanism) -> b.Part:
    """About its own center, with the middle of a tooth at +X."""
    s, at, rotors = m.spec, pump_faces(m), Rotors(m.spec)
    outline = []
    for k in range(rotors.outer):
        here = k * rotors.step
        outline.append(Arc(tuple(map(float, rotors.circle * way(here))), rotors.lobe, here - rotors.reach, here + rotors.reach - 360))
        outline.append(Arc((0, 0), rotors.root, here + rotors.half, here + rotors.step - rotors.half))
    z = (at["plate"] + at["pocket"]) / 2
    return rod_z(s["oil_pump.ring"] / 2, rotors.thick, z=z) - prism(outline, 2 * rotors.thick, z)


# --------------------------------------------------------------------- pump body


def joined(one, r_one: float, two, r_two: float, start: float, end: float) -> b.Part:
    """Two round ends and the straight sides between them, from one place along the crank to another."""
    rounds = [b.Pos(*map(float, spot)) * b.Edge.make_circle(r) for spot, r in ((one, r_one), (two, r_two))]
    return b.Pos(0, 0, start) * b.extrude(b.make_hull(rounds), end - start, dir=(0, 0, 1))


def pump_bolt_spots(m: Mechanism) -> list[tuple[float, float]]:
    s = m.spec
    return [(side * s[f"oil_pump.leg_{k}_x"], s[f"oil_pump.leg_{k}_y"]) for k in ("low", "high") for side in SIDES]


def pump_bolt_seat(m: Mechanism) -> float:
    return timing.front(m) + m.spec["oil_pump.bolt_seat"]


def pump_bolt_holes(m: Mechanism, gap: float) -> list[b.Part]:
    """Through the pump's legs and into the block."""
    s = m.spec
    long = s["oil_pump.bolt_length"] / MM + s["block.hole_end"]
    return [rod_z(s["oil_pump.bolt_size"] / MM / 2 + gap, 2 * long, x, y, pump_bolt_seat(m)) for x, y in pump_bolt_spots(m)]


def pump_housing(m: Mechanism) -> b.Part:
    s, at, face, seat = m.spec, pump_faces(m), timing.front(m), pump_bolt_seat(m)
    center, r = tuple(map(float, m.pump_center)), s["oil_pump.body"] / 2
    shape = rod_z(r, at["front"] - at["plate"], *center, (at["front"] + at["plate"]) / 2)
    leg, web = s["oil_pump.leg"] / 2, s["oil_pump.leg_web"]
    add = [rod_z(leg, seat - face, x, y, (seat + face) / 2) for x, y in pump_bolt_spots(m)]
    add += [joined(spot, leg, (0, 0), web, at["back"], seat) for spot in pump_bolt_spots(m)]
    inlet, deep = inlet_spot(m), s["oil_pump.inlet_depth"]
    add.append(joined(inlet, s["oil_pump.inlet_boss"] / 2, (0, 0), web, at["back"], at["back"] + deep + s["oil_pump.plate"]))
    start, end = -s["oil_pump.relief_passenger"], s["oil_pump.relief_driver"]
    relief = b.Rot(0, 90, 0) * rod_z(s["oil_pump.relief"] / 2, end - start, z=(start + end) / 2)
    add.append(b.Pos(0, -s["oil_pump.relief_down"], (at["plate"] + at["front"]) / 2) * relief)
    cuts = [
        rod_z(r, at["plate"] - at["back"], *center, (at["plate"] + at["back"]) / 2),  # where the back plate goes
        rod_z(s["oil_pump.ring"] / 2 + s["oil_pump.ring_gap"], at["pocket"] - at["plate"], *center, (at["pocket"] + at["plate"]) / 2),
        rod_z(s["balancer.hub"] / 2 + s["oil_pump.shaft_gap"], LONG),
        rod_z(s["pickup.tube"] / 2 + s["pickup.fit"], 2 * deep, *inlet, at["back"]),
    ]
    return shape + add - cuts - pump_bolt_holes(m, s["main_cap.hole_gap"])


def pump_plate(m: Mechanism) -> b.Part:
    s, at = m.spec, pump_faces(m)
    thick = at["plate"] - at["back"]
    shape = rod_z(s["oil_pump.body"] / 2, thick, *map(float, m.pump_center), at["back"] + thick / 2)
    return shape - rod_z(s["sprocket.crank_hub"] / 2 + s["oil_pump.shaft_gap"], LONG)


# ------------------------------------------------------------------- pickup tube


def inlet_spot(m: Mechanism) -> tuple[float, float]:
    """Where the pickup tube enters the back of the pump, low on the passenger side."""
    return -m.spec["oil_pump.inlet_x"], -m.spec["oil_pump.inlet_y"]


def pickup(m: Mechanism) -> b.Part:
    """Back from the pump, down past the front main cap, along under the windage tray and down into the sump."""
    s, at, (x, y) = m.spec, pump_faces(m), inlet_spot(m)
    r, tall = s["pickup.tube"] / 2, s["pickup.screen_height"]
    drop, back = at["back"] - s["pickup.behind_pump"], block_rear(m) + s["pickup.forward"]
    low, foot = -s["pickup.run"], rail(m) - s["pickup.depth"]
    start = at["back"] + s["oil_pump.inlet_depth"] - s["oil_pump.plate"]
    path = b.FilletPolyline((x, y, start), (x, y, drop), (x, low, drop), (x, low, back), (x, foot + tall, back), radius=s["pickup.bend"])
    tube = b.sweep(b.Plane(origin=(x, y, start), z_dir=(0, 0, -1)) * b.Circle(r), path=path)
    wide, lip = s["pickup.screen"] / 2, s["pickup.screen_lip"]
    return tube + b.Pos(x, foot, back) * turned([(0, 0), (wide, 0), (wide, lip), (r, tall), (0, tall)])


# ------------------------------------------------------------------ windage tray


def sheet(points, thick: float) -> list[tuple[float, float]]:
    """An outline this thick below a line drawn from left to right."""
    p = np.asarray(points, dtype=float)
    along = np.diff(p, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    down = np.stack([along[:, 1], -along[:, 0]], axis=1)
    before, after = np.vstack([down[:1], down]), np.vstack([down, down[-1:]])
    both = before + after
    under = p + thick * 2 * both / (both**2).sum(axis=1, keepdims=True)
    return [tuple(map(float, q)) for q in [*p, *under[::-1]]]


def tray_seat(m: Mechanism) -> float:
    """How far below the crank the tray rests, on the heads of the outer main cap bolts."""
    return m.spec["main_cap.seat"] + m.spec["head_bolt.flange_thickness"] + m.spec["main_cap.outer_hex_height"]


def tray(m: Mechanism) -> b.Part:
    """A trough under the crank. Its flat edges sit on the main cap bolts, whose stud tips pass through."""
    s, seat = m.spec, -tray_seat(m)
    spots = [m.spec["block.bore_spacing"] * (1 / 2 - k) for k in range(round(s["block.cylinders"]) // 2 + 1)]
    t = "windage_tray."
    half = [(s[t + "bottom_x"], -s[t + "bottom"]), (s[t + "knee_x"], -s[t + "knee"]), (s[t + "pad_inside"], seat),
            (s[t + "pad_outside"], seat), (s[t + "pad_outside"] + s[t + "lip"], seat + s[t + "lip"])]
    front, rear = spots[0] + s[t + "past_main"], spots[-1] - s[t + "past_main"]
    shape = prism(sheet([(-x, y) for x, y in half[::-1]] + half, s[t + "thickness"]), front - rear, (front + rear) / 2)
    hole = s["main_cap.stud_size"] / MM / 2 + s["main_cap.hole_gap"]
    return shape - [b.Pos(side * s["main_cap.outer"], 0, z) * rod_y(hole, seat - 1, seat + 1) for z in spots for side in SIDES]


def tray_nut(m: Mechanism) -> b.Part:
    """Origin where it meets the tray, pointing away from it."""
    s = m.spec
    tall = s["windage_tray.nut_height"]
    shape = rod_y(s["windage_tray.nut_flange"] / 2, 0, s["head_bolt.flange_thickness"]) + hex_y(s["windage_tray.nut"], 0, tall)
    return shape - rod_y(s["main_cap.stud_size"] / MM / 2 + s["head.thread_gap"], -1, 1)


# --------------------------------------------------------------------------- pan


def rail(m: Mechanism) -> float:
    """The height of the block's oil pan rail."""
    return -m.spec["block.skirt_depth"]


def _tub(m: Mechanism, wall: float) -> b.Part:
    """The body of the pan and its two wings, or the space inside walls this thick, open at the top."""
    s, rear = m.spec, block_rear(m)
    p = lambda name: s[f"oil_pan.{name}"]  # noqa: E731
    top = 1 if wall else 0
    side = [(wall, top), (wall, wall - p("rear_depth")), (p("deep_rear"), wall - p("depth")), (p("deep_front"), wall - p("depth")),
            (p("sump_length") - wall, wall - p("sump_front_depth")), (p("sump_length") - wall, wall - p("shallow_depth")),
            (p("shallow_length"), wall - p("shallow_depth")), (p("body_length") - wall, wall - p("front_depth")), (p("body_length") - wall, top)]
    half = p("half_width") - wall
    shape = b.Pos(0, rail(m), rear) * b.Rot(0, -90, 0) * prism(side, 2 * half)
    for which, turn in (("driver", 1), ("passenger", -1)):
        start, end = p(f"{which}_wing_rear") + wall, p(f"{which}_wing_front") - wall
        inside, out = p("half_width") - 2 * p("wall"), p("wing_width") - wall
        wing = [(inside, -p("wing_top") - wall), (out, -p("wing_top") - p("wing_slope") - wall), (out, wall - p("wing_bottom")), (inside, wall - p("wing_bottom"))]
        wing = wing if turn > 0 else [(-x, y) for x, y in wing[::-1]]
        shape += b.Pos(0, rail(m), rear + (start + end) / 2) * prism(wing, end - start)
    return shape


def pan_bolts(m: Mechanism) -> list[tuple[str, tuple[float, float, float], str]]:
    """Every pan bolt: shape, the point under its head, and the main bearing it is nearest with its number."""
    s, rear, y = m.spec, block_rear(m), rail(m) - m.spec["oil_pan.rail"]
    step, last = s["block.bore_spacing"], round(s["block.cylinders"]) // 2 + 1
    spots = [("oil_pan_bolt", side * s["oil_pan.bolt_row"], -k * step, k + 1) for k in range(last - 1) for side in SIDES]
    lip = rear + (s["oil_pan.length"] + s["oil_pan.body_length"]) / 2
    spots += [("oil_pan_bolt", side * s["oil_pan.front_bolt"], lip, 1) for side in SIDES]
    spots += [("oil_pan_bolt_rear", side * s["oil_pan.rear_bolt"], rear + s["oil_pan.rear_bolt_forward"], last) for side in SIDES]
    return [(shape, (x, y, z), f"{at}.{i}") for i, (shape, x, z, at) in enumerate(spots, 1)]


def pan_bolt_size(m: Mechanism, shape: str) -> tuple[float, float]:
    """Diameter and length, in inches."""
    which = "rear_" if shape.endswith("rear") else ""
    return m.spec[f"oil_pan.{which}bolt_size"] / MM, m.spec[f"oil_pan.{which}bolt_length"] / MM


def pan_bolt_holes(m: Mechanism, near: str = "") -> list[b.Part]:
    """What the bolts need above the pan. `near` picks the ones at one main bearing by its number, or the sides by default."""
    s, out = m.spec, []
    for shape, (x, y, z), where in pan_bolts(m):
        side = abs(x) == s["oil_pan.bolt_row"]
        if side if not near else (not side and where.startswith(near)):
            size, long = pan_bolt_size(m, shape)
            out.append(b.Pos(x, y, z) * rod_y(size / 2 + s["head.thread_gap"], 0, long + s["block.hole_end"]))
    return out


def filter_spot(m: Mechanism) -> tuple[float, float, float]:
    """The middle of the filter's top."""
    s = m.spec
    return s["oil_filter.out"], rail(m) - s["oil_filter.seat"], block_rear(m) + s["oil_filter.forward"]


def pan(m: Mechanism) -> b.Part:
    s, rear, top = m.spec, block_rear(m), rail(m)
    thick, wall, half, long = s["oil_pan.rail"], s["oil_pan.wall"], s["oil_pan.half_width"], s["oil_pan.length"]
    tub = _tub(m, 0)
    flange = box(-s["oil_pan.rail_half_width"], s["oil_pan.rail_half_width"], top - thick, top, long, rear + long / 2)
    x, seat, z = filter_spot(m)
    r = s["oil_filter.outside"] / 2 + s["oil_pan.filter_pad"]
    arm = b.Pos(x, 0, z) * rod_y(r, seat, seat + s["oil_pan.filter_arm"]) + box(half - wall, x, seat, seat + s["oil_pan.filter_arm"], 2 * r, z)
    ribs = []
    for k in range(2, round(s["block.cylinders"]) // 2):  # beside the sump, between bolts
        for side in SIDES:
            edge = sorted((side * (half - wall), side * (half + s["oil_pan.rib_out"])))
            ribs.append(box(*edge, top - s["oil_pan.rib_depth"], top, s["oil_pan.rib"], (1 / 2 - k) * s["block.bore_spacing"]))
    shape = tub + flange + arm + ribs - _tub(m, wall)
    # A ledge for the rear cover, and a shaft up to each of its bolts from below.
    shape += box(-half, half, top - thick, top, s["oil_pan.rear_ledge"], rear + s["oil_pan.rear_ledge"] / 2)
    cuts, well = [], s["oil_pan.bolt_well"] / 2
    for name, (x, y, z), _ in pan_bolts(m):
        size, _ = pan_bolt_size(m, name)
        cuts.append(b.Pos(x, y, z) * rod_y(size / 2 + s["main_cap.hole_gap"], -1, 1))
        if name.endswith("rear"):
            shape += (b.Pos(x, y, z) * rod_y(well + wall, -s["oil_pan.depth"], 0)) & tub
            cuts.append(b.Pos(x, y, z) * rod_y(well, -s["oil_pan.depth"], 0))
    drain = b.Pos(-half, top - s["oil_pan.drain_depth"], rear + s["oil_pan.deep_front"]) * b.Rot(0, 0, 90)
    boss = s["oil_pan.drain_boss"]
    return shape - cuts + drain * (rod_y(s["oil_pan.drain"] / 2, 0, boss) + hex_y(s["oil_pan.drain_hex"], boss, 3 * boss))


def oil_filter(m: Mechanism) -> b.Part:
    """Origin at the middle of its top, which seals against the pan."""
    s = m.spec
    r, tall, rim, corner = s["oil_filter.outside"] / 2, s["oil_filter.height"], s["oil_filter.rim"], s["oil_filter.corner"]
    return turned([(0, 0), (r - rim, 0), (r, -rim), (r, corner - tall), (r - corner, -tall), (0, -tall)])


MAKERS = {
    "pump_housing": pump_housing, "pump_plate": pump_plate, "pump_inner": pump_inner, "pump_ring": pump_ring,
    "pump_bolt": partial(small_bolt, group="oil_pump"), "pickup": pickup, "tray": tray, "tray_nut": tray_nut,
    "oil_pan": pan, "oil_pan_bolt": partial(small_bolt, group="oil_pan"),
    "oil_pan_bolt_rear": partial(small_bolt, group="oil_pan", which="rear_"), "oil_filter": oil_filter,
}
